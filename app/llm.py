"""Timely를 거쳐 Claude를 부른다."""
from __future__ import annotations

import json
import re
from typing import Any, AsyncIterator, Callable

import anthropic
from anthropic import AsyncAnthropic

from . import config, prompts, summary_check

MAX_TOKENS = 32000


class LLMError(Exception):
    """화면에 그대로 보여 줄 수 있는 오류."""


def _client() -> AsyncAnthropic:
    key = config.api_key()
    if not key:
        raise LLMError(f"연동 키가 없습니다. {config.ENV_PATH} 파일의 TIMELY_API_KEY= 뒤에 키를 넣어 주세요.")
    # 키와 주소를 직접 넘기면 SDK가 PC에 있는 다른 Anthropic 인증 정보를 읽지 않는다.
    return AsyncAnthropic(api_key=key, base_url=config.base_url())


def explain(exc: Exception) -> str:
    if isinstance(exc, LLMError):
        return str(exc)
    if isinstance(exc, anthropic.AuthenticationError):
        return "연동 키가 거절됐습니다(401). .env 파일의 키를 다시 확인해 주세요."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "접근이 거부됐습니다(403). 이 모델이 스페이스에서 꺼져 있거나, 허용되지 않은 IP에서 호출했을 수 있습니다."
    if isinstance(exc, anthropic.NotFoundError):
        return "모델이나 주소를 찾지 못했습니다(404). 설정에서 연결 확인을 다시 하고 모델을 골라 주세요."
    if isinstance(exc, anthropic.RateLimitError):
        return "호출 한도를 넘었습니다(429). 잠시 뒤 다시 시도해 주세요."
    if isinstance(exc, anthropic.APIStatusError):
        if exc.status_code == 402:
            return "크레딧이 부족합니다(402). 타임리 AI에서 남은 크레딧을 확인해 주세요."
        if exc.status_code >= 500:
            return f"Timely 서버 오류입니다({exc.status_code}). 잠시 뒤 다시 시도해 주세요."
        return f"요청이 거절됐습니다({exc.status_code}): {exc.message}"
    if isinstance(exc, anthropic.APIConnectionError):
        return "Timely 서버에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요."
    return f"예상하지 못한 오류입니다: {exc}"


def _usage(message: Any) -> dict[str, int]:
    usage = message.usage
    return {
        "input_tokens": usage.input_tokens or 0,
        "output_tokens": usage.output_tokens or 0,
        "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0,
        "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
    }


def _text(message: Any) -> str:
    return "".join(block.text for block in message.content if block.type == "text")


async def _run(
    messages_for: Callable[[bool], list[dict]],
    schema: dict | None = None,
    max_tokens: int = MAX_TOKENS,
) -> AsyncIterator[tuple[str, Any]]:
    """요청을 스트리밍으로 보낸다. ("delta", 글 조각)을 내다가 ("message", (응답, 틀 사용 여부))로 끝난다.

    Timely가 어떤 요청 항목을 받아 주는지는 문서에 다 나와 있지 않다. 400으로 거절되면
    답의 틀(format)을 빼고, 그래도 안 되면 effort와 thinking까지 뺀 요청으로 다시 보낸다.
    성공한 형태는 설정에 적어 두어 다음부터는 바로 그 형태로 보낸다.
    """
    settings = config.load_settings()
    caps = settings["caps"]
    want_format = schema is not None and caps["format"]

    variants = [(caps["effort"], want_format)]
    if want_format:
        variants.append((caps["effort"], False))
    if caps["effort"]:
        variants.append((False, False))
    variants = list(dict.fromkeys(variants))

    for index, (use_effort, use_format) in enumerate(variants):
        params: dict[str, Any] = {
            "model": settings["model"],
            "max_tokens": max_tokens,
            "system": prompts.SYSTEM,
            "messages": messages_for(use_format),
        }
        output_config: dict[str, Any] = {}
        if use_effort:
            params["thinking"] = {"type": "adaptive"}
            output_config["effort"] = settings["effort"]
        if use_format:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        if output_config:
            params["output_config"] = output_config

        started = False
        try:
            async with _client() as client, client.messages.stream(**params) as stream:
                async for text in stream.text_stream:
                    started = True
                    yield "delta", text
                message = await stream.get_final_message()
        except anthropic.BadRequestError as exc:
            if started or index == len(variants) - 1:
                raise LLMError(explain(exc)) from exc
            continue
        except anthropic.APIError as exc:
            raise LLMError(explain(exc)) from exc

        learned = {}
        if caps["effort"] and not use_effort:
            learned["effort"] = False
        if want_format and not use_format:
            learned["format"] = False
        if learned:
            config.save_settings({"caps": learned})
        yield "message", (message, use_format)
        return


def _stop_problem(message: Any) -> str | None:
    reason = message.stop_reason
    if reason == "max_tokens":
        return "답이 길이 제한에 걸려 중간에 끊겼습니다. 크레딧이 얼마 남지 않았을 때도 이렇게 끊깁니다."
    if reason == "refusal":
        return "Claude가 이 내용을 다루기를 거절했습니다."
    if reason == "schema_enforcement_failed":
        return "Claude의 답이 정해진 틀에 맞지 않았습니다. 다시 시도해 주세요."
    return None


async def stream_summary(session: dict) -> AsyncIterator[tuple[str, Any]]:
    """("delta", 글 조각)을 내다가 ("summary", 정리본 묶음)으로 끝난다."""
    async for kind, payload in _run(lambda _use_format: prompts.summary_messages(session)):
        if kind == "delta":
            yield kind, payload
            continue
        message, _ = payload
        problem = _stop_problem(message)
        markdown = _text(message).strip()
        if not markdown:
            raise LLMError(problem or "Claude가 빈 답을 보냈습니다. 다시 시도해 주세요.")
        if session.get("kind") == "meeting":
            # 회의 정리본은 매번 같은 틀이어야 한다. 제목 표기는 바로잡고, 항목이 빠졌으면 알린다.
            markdown = summary_check.normalize(markdown)
            issues = summary_check.problems(markdown)
            if issues:
                note = f"정리본이 정해진 틀과 다릅니다({'; '.join(issues)}). '다시 정리'를 누르면 새로 만듭니다."
                problem = f"{problem} {note}" if problem else note
        yield "summary", {
            "markdown": markdown,
            "model": message.model,
            "usage": _usage(message),
            "warning": problem,
        }


def _parse_json(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


async def fill_template(
    session: dict, template_text: str, is_slot: Callable[[str], bool], with_transcript: bool
) -> dict:
    """정리본을 양식의 자리마다 나눠 담는다."""

    def messages_for(use_format: bool) -> list[dict]:
        return prompts.fill_messages(session, template_text, with_transcript, json_fallback=not use_format)

    message = None
    async for kind, payload in _run(messages_for, schema=prompts.FILL_SCHEMA):
        if kind == "message":
            message, _ = payload
    problem = _stop_problem(message)
    if problem:
        raise LLMError(problem)
    try:
        data = _parse_json(_text(message))
    except ValueError as exc:
        raise LLMError("Claude의 답을 읽지 못했습니다. 다시 시도해 주세요.") from exc

    items, notes = [], [str(note) for note in data.get("notes", []) if str(note).strip()]
    seen: set[str] = set()
    for fill in data.get("fills", []):
        fid = str(fill.get("id", "")).strip().strip("[]")
        text = str(fill.get("text", ""))
        if not is_slot(fid):
            notes.append(f"양식에 없는 자리 {fid}는 건너뛰었습니다.")
        elif fid not in seen and text.strip():
            seen.add(fid)
            items.append({"id": fid, "text": text})
    return {"items": items, "notes": notes, "model": message.model, "usage": _usage(message)}


async def check_connection() -> dict:
    """모델 목록을 받고, 짧은 호출로 실제로 답이 오는지와 요청 항목이 통하는지 본다."""
    try:
        async with _client() as client:
            models = [model.id async for model in client.models.list()]
    except anthropic.APIError as exc:
        raise LLMError(explain(exc)) from exc

    settings = config.load_settings()
    model = settings["model"]
    if models and model not in models:
        model = next((m for m in config.PREFERRED_MODELS if m in models), models[0])
    # 모델마다 받아 주는 항목이 다를 수 있으니 처음부터 다시 확인한다.
    config.save_settings({"model": model, "models": models, "caps": {"effort": True, "format": True}})

    def hello(_use_format: bool) -> list[dict]:
        return [{"role": "user", "content": "연결 확인입니다. \"확인\"이라고만 답해 주세요."}]

    def ok_json(use_format: bool) -> list[dict]:
        hint = "" if use_format else ' {"ok": true} 모양의 JSON으로만 답합니다.'
        return [{"role": "user", "content": f"ok 값을 true로 답해 주세요.{hint}"}]

    schema = {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}},
        "required": ["ok"],
        "additionalProperties": False,
    }
    reply, usage = "", {}
    async for kind, payload in _run(hello, max_tokens=2000):
        if kind == "message":
            reply, usage = _text(payload[0]).strip(), _usage(payload[0])
    async for kind, payload in _run(ok_json, schema=schema, max_tokens=2000):
        pass

    return {
        "models": models,
        "model": model,
        "model_changed": model != settings["model"],
        "wanted_model": settings["model"],
        "reply": reply[:80],
        "usage": usage,
        "caps": config.load_settings()["caps"],
    }
