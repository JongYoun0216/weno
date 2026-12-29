"""WENO(녹음 정리기) 서버. 브라우저 화면과 처리 기능을 한 프로그램에서 낸다."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import calendar_store, config, export_docx, llm, prompts, references, schedule, store, templates, transcript

STATIC = Path(__file__).parent / "static"
KINDS = {"lecture", "meeting"}
TRANSCRIPT_TYPES = {".txt", ".md", ".docx"}

app = FastAPI(title="WENO")

# 정리 중인 세션. 브라우저 창을 닫아도 작업은 끝까지 가서 결과를 저장한다.
# (Timely는 도중에 연결을 끊어도 끝까지 생성하고 요금을 받는다.)
_jobs: dict[str, asyncio.Task] = {}


@app.exception_handler(store.NotFound)
async def _not_found(_request, _exc):
    return JSONResponse({"detail": "기록을 찾지 못했습니다."}, status_code=404)


@app.exception_handler(llm.LLMError)
async def _llm_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=502)


@app.exception_handler(templates.TemplateError)
async def _template_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(calendar_store.Invalid)
async def _event_invalid(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(calendar_store.NotFound)
async def _event_not_found(_request, _exc):
    return JSONResponse({"detail": "일정을 찾지 못했습니다."}, status_code=404)


def _view(session: dict[str, Any]) -> dict[str, Any]:
    """화면에 보낼 세션. 원문 전체와 참고자료 본문은 뺀다."""
    out = {k: v for k, v in session.items() if k not in ("transcript", "references")}
    out["transcript"] = {k: v for k, v in session["transcript"].items() if k != "raw"}
    out["references"] = [{"name": r["name"], "chars": r["chars"]} for r in session.get("references", [])]
    out["busy"] = session["id"] in _jobs
    out["estimated_input"] = prompts.estimate_summary_input(session)
    return out


async def _save_upload(upload: UploadFile, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / store.safe_name(upload.filename or "파일")
    with path.open("wb") as out:
        while chunk := await upload.read(1 << 20):
            out.write(chunk)
    return path


# ---------- 설정 ----------


class SettingsPatch(BaseModel):
    model: str | None = None
    effort: str | None = None


@app.get("/api/settings")
async def get_settings():
    return config.public_settings()


@app.put("/api/settings")
async def put_settings(patch: SettingsPatch):
    current = config.load_settings()
    changes: dict[str, Any] = {}
    if patch.effort is not None:
        if patch.effort not in config.EFFORTS:
            raise HTTPException(400, "정리 깊이 값이 올바르지 않습니다.")
        changes["effort"] = patch.effort
    if patch.model and patch.model != current["model"]:
        changes["model"] = patch.model
        changes["caps"] = {"effort": True, "format": True}  # 모델마다 다를 수 있어 다시 확인한다
    config.save_settings(changes)
    return config.public_settings()


@app.post("/api/check")
async def check():
    report = await llm.check_connection()
    return {"report": report, "settings": config.public_settings()}


# ---------- 기록 ----------


@app.get("/api/sessions")
async def list_sessions():
    return store.list_sessions()


@app.post("/api/sessions")
async def create_session(
    kind: str = Form("lecture"),
    title: str = Form(""),
    memo: str = Form(""),
    transcript_text: str = Form(""),
    transcript_file: UploadFile | None = File(None),
    reference_files: list[UploadFile] = File(default=[]),
):
    if kind not in KINDS:
        raise HTTPException(400, "유형은 수업 또는 회의여야 합니다.")
    sid = store.new_id()
    folder = store.session_dir(sid)
    warnings: list[str] = []
    try:
        source_name = ""
        raw = transcript_text
        if transcript_file is not None and transcript_file.filename:
            suffix = Path(transcript_file.filename).suffix.lower()
            if suffix not in TRANSCRIPT_TYPES:
                raise HTTPException(400, "전사본은 TXT, MD, DOCX 파일만 읽을 수 있습니다. 다른 형식이면 내용을 붙여 넣어 주세요.")
            path = await _save_upload(transcript_file, folder / "source")
            source_name = path.name
            raw = transcript.read_text_file(path)
        if not raw.strip():
            raise HTTPException(400, "전사본이 비어 있습니다. 파일을 올리거나 내용을 붙여 넣어 주세요.")

        refs = []
        for upload in reference_files:
            if not upload.filename:
                continue
            path = await _save_upload(upload, folder / "refs")
            try:
                text = references.extract(path)
            except references.Unsupported as exc:
                raise HTTPException(400, str(exc)) from exc
            if not text.strip():
                warnings.append(f"'{path.name}'에서 글을 읽지 못했습니다. 스캔한 문서라면 글자가 들어 있지 않습니다.")
                continue
            refs.append({"name": path.name, "chars": len(text), "text": text})

        built = transcript.build(raw, source_name)
        if not title.strip():
            first_line = built["preamble"].split("\n")[0].strip() if built["preamble"] else ""
            title = first_line if 0 < len(first_line) <= 60 else (Path(source_name).stem or "새 정리")
        session = {
            "id": sid,
            "title": title.strip(),
            "kind": kind,
            "memo": memo.strip(),
            "created_at": store.now(),
            "transcript": built,
            "references": refs,
            "summary": None,
            "template": None,
            "fills": None,
        }
        store.save(session)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {"session": _view(session), "warnings": warnings}


@app.get("/api/sessions/{sid}")
async def get_session(sid: str):
    return _view(store.load(sid))


class SessionPatch(BaseModel):
    title: str | None = None
    memo: str | None = None
    kind: str | None = None


@app.patch("/api/sessions/{sid}")
async def patch_session(sid: str, patch: SessionPatch):
    session = store.load(sid)
    if patch.title is not None and patch.title.strip():
        session["title"] = patch.title.strip()
    if patch.memo is not None:
        session["memo"] = patch.memo.strip()
    if patch.kind is not None:
        if patch.kind not in KINDS:
            raise HTTPException(400, "유형은 수업 또는 회의여야 합니다.")
        session["kind"] = patch.kind
    return _view(store.save(session))


@app.delete("/api/sessions/{sid}")
async def delete_session(sid: str):
    if sid in _jobs:
        raise HTTPException(409, "정리 중인 기록은 지울 수 없습니다.")
    store.delete(sid)
    return {"ok": True}


# ---------- 정리 ----------


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/sessions/{sid}/summarize")
async def summarize(sid: str):
    session = store.load(sid)
    if sid in _jobs:
        raise HTTPException(409, "이미 정리하고 있습니다.")
    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    async def work() -> None:
        try:
            async for kind, payload in llm.stream_summary(session):
                if kind == "delta":
                    queue.put_nowait(("delta", {"text": payload}))
                    continue
                latest = store.load(sid)
                latest["summary"] = {**payload, "created_at": store.now()}
                latest["fills"] = None  # 정리본이 바뀌었으니 예전 채움 결과는 버린다
                store.save(latest)
                queue.put_nowait(("done", {"summary": latest["summary"]}))
        except llm.LLMError as exc:
            queue.put_nowait(("error", {"message": str(exc)}))
        except Exception as exc:  # 화면이 멈춘 채로 남지 않게 어떤 오류든 알린다
            queue.put_nowait(("error", {"message": f"예상하지 못한 오류입니다: {exc}"}))
        finally:
            _jobs.pop(sid, None)
            queue.put_nowait(None)

    _jobs[sid] = asyncio.create_task(work())

    async def events():
        while (item := await queue.get()) is not None:
            yield _sse(*item)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class SummaryBody(BaseModel):
    markdown: str


@app.put("/api/sessions/{sid}/summary")
async def put_summary(sid: str, body: SummaryBody):
    session = store.load(sid)
    if not session.get("summary"):
        raise HTTPException(400, "아직 정리본이 없습니다.")
    session["summary"]["markdown"] = body.markdown
    session["summary"]["edited_at"] = store.now()
    return _view(store.save(session))


@app.post("/api/render")
async def render(body: SummaryBody):
    return {"html": export_docx.to_html(body.markdown)}


def _out_dir(sid: str) -> Path:
    folder = store.session_dir(sid) / "out"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@app.get("/api/sessions/{sid}/export")
async def export(sid: str, format: str = "docx"):
    session = store.load(sid)
    if not session.get("summary"):
        raise HTTPException(400, "아직 정리본이 없습니다.")
    markdown = session["summary"]["markdown"]
    name = store.safe_name(session["title"])
    folder = _out_dir(sid)
    if format == "md":
        path = folder / f"{name}.md"
        path.write_text(markdown, encoding="utf-8", newline="\n")
    elif format == "docx":
        path = folder / f"{name}.docx"
        export_docx.to_docx(markdown, path)
    else:
        raise HTTPException(400, "저장 형식은 docx, md 중 하나여야 합니다.")
    return FileResponse(path, filename=path.name)


# ---------- 양식 ----------


def _template_path(name: str) -> Path:
    path = config.TEMPLATES_DIR / store.safe_name(name)
    if not path.is_file():
        raise HTTPException(404, "양식 파일을 찾지 못했습니다.")
    return path


@app.get("/api/templates")
async def list_templates():
    if not config.TEMPLATES_DIR.exists():
        return []
    files = [p for p in config.TEMPLATES_DIR.iterdir() if p.suffix.lower() in templates.SUPPORTED]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name} for p in files]


@app.post("/api/templates")
async def upload_template(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix == ".doc":
        raise HTTPException(400, "옛 Word 형식(.doc)은 읽을 수 없습니다. Word에서 .docx로 다시 저장해 주세요.")
    if suffix in (".hwp", ".hwpx"):
        raise HTTPException(400, templates.HWP_REFUSED)
    if suffix not in templates.SUPPORTED:
        raise HTTPException(400, "양식은 Word(.docx) 파일만 쓸 수 있습니다.")
    path = await _save_upload(file, config.TEMPLATES_DIR)
    try:
        items = await asyncio.to_thread(templates.build_map, path)
    except templates.TemplateError:
        path.unlink(missing_ok=True)
        raise
    return {"name": path.name, "slots": len(items)}


@app.delete("/api/templates/{name}")
async def delete_template(name: str):
    _template_path(name).unlink()
    return {"ok": True}


class TemplateChoice(BaseModel):
    name: str


@app.post("/api/sessions/{sid}/template")
async def choose_template(sid: str, choice: TemplateChoice):
    session = store.load(sid)
    source = _template_path(choice.name)
    # 양식을 세션 폴더에 복사해 둔다. 나중에 양식 보관함에서 지워도 이 기록은 그대로 열린다.
    folder = store.session_dir(sid) / "template"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    copied = folder / source.name
    shutil.copy2(source, copied)
    items = await asyncio.to_thread(templates.build_map, copied)
    session["template"] = {"name": source.name, "items": items}
    session["fills"] = None
    return _view(store.save(session))


@app.delete("/api/sessions/{sid}/template")
async def clear_template(sid: str):
    session = store.load(sid)
    session["template"] = None
    session["fills"] = None
    shutil.rmtree(store.session_dir(sid) / "template", ignore_errors=True)
    return _view(store.save(session))


def _slot_checker(items: list[dict]):
    known = {item["id"] for item in items}
    return lambda fid: fid in known or templates.extra_slot(items, fid) is not None


def _extra_items(items: list[dict], fills: list[dict]) -> list[dict]:
    """표에 덧붙이는 행의 칸. 양식에는 없는 자리라 화면에 보여 줄 정보를 따로 만든다."""
    known = {item["id"] for item in items}
    extra = [templates.extra_slot(items, fill["id"]) for fill in fills if fill["id"] not in known]
    return sorted((slot for slot in extra if slot), key=lambda slot: (slot["table"], slot["row"], slot["col"]))


class FillRequest(BaseModel):
    with_transcript: bool = False


@app.post("/api/sessions/{sid}/fill")
async def fill(sid: str, request: FillRequest):
    session = store.load(sid)
    if not session.get("summary"):
        raise HTTPException(400, "먼저 정리본을 만들어 주세요.")
    if not session.get("template"):
        raise HTTPException(400, "먼저 양식을 골라 주세요.")
    items = session["template"]["items"]
    result = await llm.fill_template(
        session,
        templates.render(items),
        _slot_checker(items),
        request.with_transcript,
    )
    latest = store.load(sid)
    latest["fills"] = {**result, "extra_items": _extra_items(items, result["items"]), "created_at": store.now()}
    return _view(store.save(latest))


class FillItem(BaseModel):
    id: str
    text: str


class FillsBody(BaseModel):
    items: list[FillItem]


@app.put("/api/sessions/{sid}/fills")
async def put_fills(sid: str, body: FillsBody):
    session = store.load(sid)
    if not session.get("template"):
        raise HTTPException(400, "먼저 양식을 골라 주세요.")
    items = session["template"]["items"]
    is_slot = _slot_checker(items)
    kept = [{"id": i.id, "text": i.text} for i in body.items if is_slot(i.id) and i.text.strip()]
    fills = session.get("fills") or {"notes": []}
    fills["items"] = kept
    fills["extra_items"] = _extra_items(items, kept)
    session["fills"] = fills
    return _view(store.save(session))


def _fill_job(sid: str) -> tuple[Path, Path, dict[str, str], list[dict]]:
    """(양식 원본, 완성 파일 경로, 써넣을 글, 양식 자리 목록)"""
    session = store.load(sid)
    template = session.get("template")
    fills = session.get("fills")
    if not template or not fills or not fills.get("items"):
        raise HTTPException(400, "써넣을 내용이 없습니다. 먼저 양식 파일 만들기를 눌러 주세요.")
    source = store.session_dir(sid) / "template" / template["name"]
    name = f"{store.safe_name(session['title'])}_{Path(template['name']).stem}{source.suffix}"
    texts = {item["id"]: item["text"] for item in fills["items"]}
    return source, _out_dir(sid) / name, texts, template["items"]


async def _make_filled(sid: str) -> Path:
    """양식 사본에 글을 써넣어 완성 파일을 만든다."""
    source, target, texts, items = _fill_job(sid)
    missing = await asyncio.to_thread(templates.apply, source, target, texts, items)
    if missing:
        raise templates.TemplateError(f"양식에서 찾지 못한 자리가 있습니다: {', '.join(missing)}")
    return target


@app.get("/api/sessions/{sid}/filled")
async def filled(sid: str):
    target = await _make_filled(sid)
    return FileResponse(target, filename=target.name)


@app.get("/api/sessions/{sid}/filled/preview")
async def filled_preview(sid: str):
    source, target, texts, items = _fill_job(sid)
    html = await asyncio.to_thread(templates.preview, source, texts, items)
    return {"html": html, "name": target.name}


class OpenRequest(BaseModel):
    reveal: bool = False  # True면 파일을 여는 대신 탐색기에서 그 파일을 가리킨다


@app.post("/api/sessions/{sid}/filled/open")
async def filled_open(sid: str, request: OpenRequest):
    """완성 파일을 이 PC에서 바로 연다. 앱이 내 PC에서 돌기 때문에 할 수 있는 일이다."""
    target = await _make_filled(sid)
    if sys.platform != "win32":
        raise HTTPException(400, "파일 열기는 Windows에서만 됩니다. 내려받기를 써 주세요.")
    if request.reveal:
        subprocess.Popen(["explorer", f"/select,{target}"])
    else:
        os.startfile(target)  # noqa: S606 - 방금 이 앱이 만든 파일만 연다
    return {"name": target.name, "path": str(target)}


# ---------- 달력 ----------


class EventBody(BaseModel):
    title: str = ""
    date: str = ""
    time: str = ""
    note: str = ""
    session_id: str | None = None  # 이 일정이 나온 정리 기록
    source_key: str | None = None  # 정리본 속 어느 일정이었는지


@app.get("/api/events")
async def list_events():
    return calendar_store.list_events()


@app.post("/api/events")
async def add_event(body: EventBody):
    source = None
    if body.session_id:
        session = store.load(body.session_id)
        source = {"session_id": session["id"], "session_title": session["title"], "source_key": body.source_key or ""}
    return calendar_store.add(body.model_dump(), source)


@app.put("/api/events/{event_id}")
async def update_event(event_id: str, body: EventBody):
    return calendar_store.update(event_id, body.model_dump())


@app.delete("/api/events/{event_id}")
async def delete_event(event_id: str):
    calendar_store.delete(event_id)
    return {"ok": True}


@app.get("/api/sessions/{sid}/schedule")
async def session_schedule(sid: str):
    """정리본에 적힌 일정 후보. 달력에는 사용자가 확인하고 저장한 것만 들어간다."""
    session = store.load(sid)
    if not session.get("summary"):
        return {"items": []}
    saved = {event.get("source_key") for event in calendar_store.load() if event.get("session_id") == sid}
    items = []
    for candidate in schedule.candidates(session["summary"]["markdown"]):
        key = schedule.key(candidate)
        items.append({**candidate, "key": key, "saved": key in saved})
    return {"items": items}


# ---------- 화면 ----------


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


# 화면은 web 폴더의 React 코드를 빌드한 결과물이다(`npm run build`가 app/static에 써 넣는다).
app.mount("/assets", StaticFiles(directory=STATIC / "assets", check_dir=False), name="assets")
