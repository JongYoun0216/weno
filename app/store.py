"""정리 기록(세션)을 PC 폴더에 저장한다. 세션 하나가 폴더 하나."""
from __future__ import annotations

import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config

_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class NotFound(Exception):
    pass


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)


def safe_name(name: str) -> str:
    """올린 파일 이름에서 폴더 경로와 쓸 수 없는 글자를 뺀다."""
    name = _UNSAFE.sub("_", Path(name.replace("\\", "/")).name).strip(" .")
    return name or "파일"


def session_dir(sid: str) -> Path:
    if not _ID.match(sid):
        raise NotFound(sid)
    return config.SESSIONS_DIR / sid


def save(session: dict[str, Any]) -> dict[str, Any]:
    session["updated_at"] = now()
    folder = session_dir(session["id"])
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "session.tmp"
    tmp.write_text(json.dumps(session, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(folder / "session.json")
    return session


def load(sid: str) -> dict[str, Any]:
    try:
        return json.loads((session_dir(sid) / "session.json").read_text(encoding="utf-8"))
    except OSError as exc:
        raise NotFound(sid) from exc


def delete(sid: str) -> None:
    folder = session_dir(sid)
    if not folder.exists():
        raise NotFound(sid)
    shutil.rmtree(folder)


def list_sessions() -> list[dict[str, Any]]:
    """목록 화면용 요약. 최근 것이 먼저."""
    items = []
    if not config.SESSIONS_DIR.exists():
        return items
    for folder in config.SESSIONS_DIR.iterdir():
        try:
            session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        items.append(
            {
                "id": session["id"],
                "title": session["title"],
                "kind": session["kind"],
                "created_at": session["created_at"],
                "updated_at": session.get("updated_at"),
                "has_summary": bool(session.get("summary")),
                "template": (session.get("template") or {}).get("name"),
                "duration_sec": session["transcript"]["stats"].get("duration_sec"),
            }
        )
    items.sort(key=lambda item: item["created_at"], reverse=True)
    return items
