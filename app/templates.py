"""양식 파일 공통 처리. 파일 형식에 따라 그 형식을 다루는 코드로 넘긴다.

양식은 Word(.docx)만 다룬다. 형식별 코드는 "자리 목록"을 만들고 채움 내용을 받아 써넣는
일만 하고, Claude와 주고받는 부분은 형식을 모른다.
"""
from __future__ import annotations

import re
from pathlib import Path

SUPPORTED = {".docx"}
HWP_REFUSED = "한글 파일(.hwp, .hwpx)은 양식으로 쓸 수 없습니다. Word(.docx) 양식을 올려 주세요."
MAX_EXTRA_ROWS = 30
NEW_ROW = re.compile(r"^(?P<table>(?:.+\.)?T\d+)\.R(?P<row>\d+)\.C(?P<col>\d+)$")


class TemplateError(Exception):
    """화면에 그대로 보여 줄 수 있는 오류."""


def _backend(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".docx":
        from . import template_docx

        return template_docx
    if suffix in (".hwp", ".hwpx"):
        raise TemplateError(HWP_REFUSED)
    if suffix == ".doc":
        raise TemplateError("옛 Word 형식(.doc)은 읽을 수 없습니다. Word에서 .docx로 다시 저장해 주세요.")
    raise TemplateError("양식은 Word(.docx) 파일만 쓸 수 있습니다.")


def build_map(path: Path) -> list[dict]:
    try:
        return _backend(path).build_map(path)
    except TemplateError:
        raise
    except Exception as exc:
        raise TemplateError(f"양식 파일을 읽지 못했습니다: {exc}") from exc


def apply(src: Path, dst: Path, fills: dict[str, str], items: list[dict] | None = None) -> list[str]:
    """양식 사본에 글을 써넣어 `dst`에 저장한다. `items`(자리 목록)를 주면 표의 행을 덧붙이는 것도 처리한다."""
    try:
        return _backend(src).apply(src, dst, fills, extra_rows(items or [], fills))
    except TemplateError:
        raise
    except PermissionError as exc:
        raise TemplateError(
            f"'{dst.name}' 파일이 다른 프로그램에서 열려 있어 새로 쓸 수 없습니다. Word에서 그 파일을 닫고 다시 눌러 주세요."
        ) from exc
    except Exception as exc:
        raise TemplateError(f"양식에 내용을 써넣지 못했습니다: {exc}") from exc


def preview(src: Path, fills: dict[str, str], items: list[dict] | None = None) -> str:
    """글을 써넣은 문서의 미리 보기 HTML."""
    try:
        return _backend(src).preview(src, fills, extra_rows(items or [], fills))
    except TemplateError:
        raise
    except Exception as exc:
        raise TemplateError(f"미리 보기를 만들지 못했습니다: {exc}") from exc


def extra_slot(items: list[dict], fid: str) -> dict | None:
    """표의 마지막 행 뒤에 덧붙일 행의 칸이면 그 자리 정보를 만든다. 아니면 None.

    할 일 목록처럼 행이 모자란 표는 마지막 행을 복사해 늘릴 수 있다.
    """
    match = NEW_ROW.match(fid)
    if not match:
        return None
    cells = [i for i in items if i["kind"] == "cell" and i["table"] == match["table"]]
    if not cells:
        return None
    rows, row, col = cells[0]["rows"], int(match["row"]), int(match["col"])
    if not rows < row <= rows + MAX_EXTRA_ROWS:
        return None
    if not any(i["row"] == rows and i["col"] == col for i in cells):
        return None  # 마지막 행에 없는 열
    header = next((i["text"] for i in cells if i["row"] == 1 and i["col"] == col), "")
    return {
        "id": fid,
        "kind": "cell",
        "table": match["table"],
        "row": row,
        "col": col,
        "rows": rows,
        "text": "",
        "context": " ".join(header.split())[:40],
        "added": True,
    }


def extra_rows(items: list[dict], fill_ids) -> dict[str, int]:
    """표마다 몇 행을 덧붙여야 하는지."""
    needed: dict[str, int] = {}
    for fid in fill_ids:
        slot = extra_slot(items, fid)
        if slot:
            needed[slot["table"]] = max(needed.get(slot["table"], 0), slot["row"] - slot["rows"])
    return needed


def render(items: list[dict]) -> str:
    """자리 목록을 Claude가 읽을 글로 푼다."""
    lines: list[str] = []
    table = None
    row = None
    row_cells: list[str] = []

    def flush() -> None:
        nonlocal row_cells
        if row_cells:
            lines.append("| " + " | ".join(row_cells) + " |")
            row_cells = []

    for item in items:
        text = " / ".join(part.strip() for part in item["text"].split("\n") if part.strip())
        if item["kind"] == "paragraph":
            flush()
            table = row = None
            lines.append(f"[{item['id']}] {text or '(빈 문단)'}")
            continue
        if item["table"] != table:
            flush()
            table, row = item["table"], None
            lines.append(f"표 {table} ({item['rows']}행, 다음 행 번호는 R{item['rows'] + 1})")
        if item["row"] != row:
            flush()
            row = item["row"]
        row_cells.append(f"[{item['id']}] {text or '(빈칸)'}")
    flush()
    return "\n".join(lines)
