"""달력 일정을 data/calendar.json 한 파일에 저장한다."""
from __future__ import annotations

import datetime
import json
import re
import secrets
from typing import Any

from . import config, store

_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ID = re.compile(r"^[0-9a-f]{12}$")


class Invalid(Exception):
    """화면에 그대로 보여 줄 수 있는 입력 오류."""


class NotFound(Exception):
    pass


def _path():
    return config.DATA_DIR / "calendar.json"


def load() -> list[dict[str, Any]]:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))["events"]
    except (OSError, ValueError, KeyError):
        return []


def _save(events: list[dict[str, Any]]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _path().with_suffix(".tmp")
    tmp.write_text(json.dumps({"events": events}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_path())


def _clean(data: dict[str, Any]) -> dict[str, str]:
    title = str(data.get("title") or "").strip()
    if not title:
        raise Invalid("일정 이름을 적어 주세요.")
    date = str(data.get("date") or "").strip()
    try:
        if len(date) != 10:
            raise ValueError
        datetime.date.fromisoformat(date)
    except ValueError:
        raise Invalid("날짜를 골라 주세요.") from None
    time = str(data.get("time") or "").strip()
    if time and not _TIME.match(time):
        raise Invalid("시간은 16:00처럼 적어 주세요.")
    return {"title": title[:200], "date": date, "time": time, "note": str(data.get("note") or "").strip()[:2000]}


def _sorted(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # 시간이 없는 일정은 그날의 맨 앞에 둔다.
    return sorted(events, key=lambda e: (e["date"], e["time"], e["created_at"]))


def list_events() -> list[dict[str, Any]]:
    return _sorted(load())


def add(data: dict[str, Any], source: dict[str, str] | None = None) -> dict[str, Any]:
    """`source`는 이 일정이 나온 정리 기록: {session_id, session_title, source_key}."""
    event = {"id": secrets.token_hex(6), **_clean(data), **(source or {}), "created_at": store.now()}
    events = load()
    events.append(event)
    _save(events)
    return event


def update(event_id: str, data: dict[str, Any]) -> dict[str, Any]:
    events = load()
    for event in events:
        if event["id"] == event_id:
            event.update(_clean(data))
            event["updated_at"] = store.now()
            _save(events)
            return event
    raise NotFound(event_id)


def delete(event_id: str) -> None:
    events = load()
    kept = [event for event in events if event["id"] != event_id]
    if len(kept) == len(events) or not _ID.match(event_id):
        raise NotFound(event_id)
    _save(kept)
