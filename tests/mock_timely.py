"""Timely(Anthropic Messages 형식) 흉내 서버. 키 없이 앱의 흐름을 시험할 때 쓴다.

실제 Claude가 아니라 미리 적어 둔 글을 돌려준다.

    uv run python -m tests.mock_timely          # 8799 포트에서 실행
"""
from __future__ import annotations

import asyncio
import json
import re

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()

MODELS = ["claude-fable-5-2", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-haiku-4-5"]

# 테스트에서 바꿔 가며 쓰는 상태
state = {
    "reject_format": False,  # output_config.format이 오면 400
    "reject_effort": False,  # effort나 thinking이 오면 400
    "status": None,  # 숫자를 넣으면 모든 호출이 그 상태 코드로 실패
    "delay": 0.0,  # 글 조각 사이 간격(초). 화면 시연용
    "meeting": None,  # 글을 넣으면 회의 정리 요청에 그 글을 돌려준다
    "requests": [],  # 받은 요청 기록
}

MEETING = """# 캡스톤 3차 회의

> 모의 서버가 돌려준 예시 글입니다. 실제 Claude가 만든 정리본이 아닙니다.

## 1. 회의 요약
- 일시: 2026년 12월 22일(화) 오후 4시
- 참석자: 참석자 1, 참석자 2, 참석자 3

중간 시연 일정에 맞춰 **백엔드 틀을 확정**하고 역할을 나눴다.

## 2. 결정사항
- 백엔드는 FastAPI로 간다. Django는 익히는 데 시간이 걸려 제외했다.
- 다음 회의는 12월 29일 같은 시간에 한다.

## 3. 액션 아이템
| 액션 아이템 | 담당자 | 마감일 |
|---|---|---|
| DB 스키마 초안 올리기(PostgreSQL 기준) | 참석자 3 | 이번 주 |
| 로그인·업로드 화면 만들기(React) | 참석자 2 | 다음 주 수요일 |
| 학교 서버 사용 가능 여부 문의 | 참석자 1 | 미정 |

## 4. 주요 논의 사항
### 중간 시연 일정
교수님이 1월 둘째 주 금요일에 중간 시연을 하자고 했다. 1월 9일까지 로그인과 업로드 화면이 동작해야 한다.

### 백엔드 틀
FastAPI와 Django를 두고 이야기했고 FastAPI로 정했다.

## 5. 다음 회의 안건
- 배포 위치

## 일정
| 일정 | 날짜 | 시간 | 비고 |
|---|---|---|---|
| 다음 회의 | 2026-12-29 | 16:00 | 같은 시간 |
| 중간 시연 | | | 1월 둘째 주 금요일. 정확한 날짜 확인 필요 |

## 바로잡은 용어
| 전사본 표기 | 바로잡은 표기 |
|---|---|
| 패스트 API | FastAPI |
| 포스트그레스 | PostgreSQL |
"""

LECTURE = """# 경사 하강법

> 모의 서버가 돌려준 예시 글입니다. 실제 Claude가 만든 정리본이 아닙니다.

## 한눈에 보기
손실을 줄이는 방향으로 가중치를 조금씩 옮기는 방법을 배웠다.

## 주제별 정리
### 학습률
학습률이 크면 발산하고 작으면 느리다.

## 핵심 용어
| 용어 | 뜻 |
|---|---|
| 학습률 | 한 번에 옮기는 크기 |

## 과제와 공지
언급 없음

## 복습 질문
1. 학습률이 너무 크면 어떻게 되는가?
"""


def _last_text(body: dict) -> str:
    content = body["messages"][-1]["content"]
    if isinstance(content, str):
        return content
    return "\n".join(block.get("text", "") for block in content if block.get("type") == "text")


def _reply(body: dict) -> str:
    prompt = _last_text(body)
    if "<양식 구조>" in prompt:
        ids = re.findall(r"\[([A-Z0-9.]+)\] \((?:빈칸|빈 문단)\)", prompt)
        ids += re.findall(r"\[([A-Z0-9.]+)\] ※", prompt)
        fills = [{"id": fid, "text": f"모의 응답 {n}\n- {fid}에 들어갈 내용"} for n, fid in enumerate(ids, 1)]
        return json.dumps({"fills": fills, "notes": ["작성자와 장소는 직접 써 주세요."]}, ensure_ascii=False)
    if "ok 값을" in prompt:
        return '{"ok": true}'
    if "연결 확인" in prompt:
        return "확인"
    return LECTURE if "수업 녹음" in prompt else (state["meeting"] or MEETING)


def _error(status: int, kind: str, message: str) -> JSONResponse:
    return JSONResponse({"type": "error", "error": {"type": kind, "message": message}}, status_code=status)


@app.get("/v1/models")
async def models(request: Request):
    state["requests"].append({"path": "models", "headers": dict(request.headers)})
    data = [
        {"type": "model", "id": mid, "display_name": mid, "created_at": "2026-01-01T00:00:00Z"} for mid in MODELS
    ]
    return {"data": data, "has_more": False, "first_id": MODELS[0], "last_id": MODELS[-1]}


@app.post("/v1/messages")
async def messages(request: Request):
    body = await request.json()
    state["requests"].append({"path": "messages", "headers": dict(request.headers), "body": body})
    if state["status"]:
        return _error(state["status"], "api_error", "모의 오류")
    if body["model"] not in MODELS:
        return _error(404, "not_found_error", f"model: {body['model']}")
    output_config = body.get("output_config") or {}
    if state["reject_format"] and "format" in output_config:
        return _error(400, "invalid_request_error", "output_config.format is not supported")
    if state["reject_effort"] and ("effort" in output_config or "thinking" in body):
        return _error(400, "invalid_request_error", "effort is not supported")

    text = _reply(body)
    usage = {
        "input_tokens": len(json.dumps(body, ensure_ascii=False)) // 2,
        "output_tokens": len(text) // 2,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }
    message = {
        "id": "msg_mock",
        "type": "message",
        "role": "assistant",
        "model": body["model"],
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {**usage, "output_tokens": 1},
    }
    if not body.get("stream"):
        return {**message, "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "usage": usage}

    def event(name: str, data: dict) -> str:
        return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def stream():
        yield event("message_start", {"type": "message_start", "message": message})
        yield event(
            "content_block_start",
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        )
        for start in range(0, len(text), 12):
            if state["delay"]:
                await asyncio.sleep(state["delay"])
            delta = {"type": "text_delta", "text": text[start : start + 12]}
            yield event("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": delta})
        yield event("content_block_stop", {"type": "content_block_stop", "index": 0})
        yield event(
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": usage["output_tokens"]},
            },
        )
        yield event("message_stop", {"type": "message_stop"})

    return StreamingResponse(stream(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn

    state["delay"] = 0.03
    uvicorn.run(app, host="127.0.0.1", port=8799)
