"""정리본의 "일정" 표와 "액션 아이템" 표를 읽어 달력에 넣을 후보를 만든다.

Claude를 따로 부르지 않는다. 정리할 때 날짜가 정해진 약속을 표로 적게 해 두고(prompts.py),
여기서는 그 표를 읽기만 한다. 후보는 사용자가 확인하고 저장을 눌러야 달력에 들어간다.
"""
from __future__ import annotations

import datetime
import re

from . import export_docx

_HEADINGS = {"일정", "일정표", "주요일정"}
_ACTION_HEADINGS = {"액션아이템", "할일"}
_DATE = re.compile(r"(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})")
_CLOCK = re.compile(r"(오전|오후)?\s*(\d{1,2})\s*:\s*(\d{2})")
_KOREAN_CLOCK = re.compile(r"(오전|오후)?\s*(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?(\s*반)?")


def parse_date(text: str) -> str:
    """글에서 날짜를 찾아 2026-12-29 모양으로 돌려준다. 못 찾으면 빈 글."""
    match = _DATE.search(text)
    if not match:
        return ""
    try:
        return datetime.date(int(match[1]), int(match[2]), int(match[3])).isoformat()
    except ValueError:
        return ""


def parse_time(text: str) -> str:
    """글에서 시간을 찾아 16:00 모양으로 돌려준다. 못 찾으면 빈 글."""
    match = _CLOCK.search(text)
    if match:
        half, hour, minute = match[1], int(match[2]), int(match[3])
    else:
        match = _KOREAN_CLOCK.search(text)
        if not match:
            return ""
        half, hour = match[1], int(match[2])
        minute = int(match[3]) if match[3] else (30 if match[4] else 0)
    if half == "오후" and hour < 12:
        hour += 12
    elif half == "오전" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return ""
    return f"{hour:02d}:{minute:02d}"


def _plain(inline) -> str:
    return "".join(c.content for c in inline.children or [] if c.type in ("text", "code_inline")).strip()


def _table_rows(tokens, start: int) -> list[list[str]]:
    rows: list[list[str]] = []
    index = start + 1
    while tokens[index].type != "table_close":
        kind = tokens[index].type
        if kind == "tr_open":
            rows.append([])
        elif kind in ("th_open", "td_open"):
            rows[-1].append(_plain(tokens[index + 1]))
        index += 1
    return rows


def _column(header: list[str], words: tuple[str, ...], fallback: int) -> int:
    for position, name in enumerate(header):
        if any(word in name for word in words):
            return position
    return fallback


def _cell(row: list[str], position: int) -> str:
    return row[position] if position < len(row) else ""


def _events(rows: list[list[str]]) -> list[dict]:
    """"일정" 표의 줄들."""
    header = rows[0]
    title_at = _column(header, ("일정", "내용", "약속"), 0)
    date_at = _column(header, ("날짜", "일자", "일시"), 1)
    time_at = _column(header, ("시간", "시각"), 2)
    note_at = _column(header, ("비고", "메모", "참고"), 3)
    found = []
    for row in rows[1:]:
        title = _cell(row, title_at)
        if not title:
            continue
        raw_date = _cell(row, date_at)
        date = parse_date(raw_date)
        note = _cell(row, note_at)
        if raw_date and not date:
            # 날짜로 읽지 못한 글은 버리지 않고 메모에 남겨 사용자가 보고 고르게 한다.
            note = f"{note} (날짜: {raw_date})".strip()
        time = parse_time(_cell(row, time_at)) or (parse_time(raw_date) if date_at != time_at else "")
        found.append({"kind": "event", "title": title, "date": date, "time": time, "note": note})
    return found


def _actions(rows: list[list[str]]) -> list[dict]:
    """"액션 아이템" 표에서 마감일이 날짜로 적힌 줄들."""
    header = rows[0]
    title_at = _column(header, ("액션", "할 일", "할일", "내용"), 0)
    owner_at = _column(header, ("담당",), 1)
    due_at = _column(header, ("마감", "기한"), 2)
    found = []
    for row in rows[1:]:
        title, date = _cell(row, title_at), parse_date(_cell(row, due_at))
        if not title or not date:
            continue
        owner = _cell(row, owner_at)
        note = f"담당: {owner}" if owner and owner != "미정" else ""
        found.append({"kind": "action", "title": title, "date": date, "time": "", "note": note})
    return found


def candidates(markdown: str) -> list[dict]:
    """정리본에서 달력에 넣을 만한 것을 찾는다.

    "일정" 표의 줄은 `kind`가 "event", "액션 아이템" 표에서 마감일이 날짜로 적힌 줄은 "action"이다.
    정리본에는 같은 내용을 두 번 적지 않게 하고, 액션 아이템의 마감을 달력에 넣을지는
    사용자가 확인 창에서 고르게 하려고 둘을 나눠 읽는다.
    """
    tokens = export_docx.parse(markdown)
    section = ""
    events: list[dict] = []
    actions: list[dict] = []
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            # "6. 일정"처럼 번호가 붙어 있어도 알아본다.
            title = re.sub(r"^\d+[.)]\s*", "", _plain(tokens[index + 1]))
            section = re.sub(r"[\s:·]", "", title)
        elif token.type == "table_open" and section in _HEADINGS | _ACTION_HEADINGS:
            rows = _table_rows(tokens, index)
            if len(rows) < 2:
                continue
            if section in _HEADINGS:
                events = events or _events(rows)
            else:
                actions = actions or _actions(rows)
    return events + actions


def key(candidate: dict) -> str:
    """정리본 속 일정 하나를 가리키는 표시. 사용자가 이름을 고쳐 저장해도 같은 일정임을 알아보는 데 쓴다."""
    prefix = "action|" if candidate.get("kind") == "action" else ""
    return f"{prefix}{candidate['title']}|{candidate['date']}|{candidate['time']}"
