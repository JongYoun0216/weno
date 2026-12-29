"""Word 양식(.docx)에서 글을 쓸 자리를 찾고, 받은 내용을 그 파일의 사본에 직접 써넣는다."""
from __future__ import annotations

from copy import deepcopy
from html import escape
from pathlib import Path
from typing import Any, Iterator

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

# 그림, 도형, 자동 필드가 든 자리는 글을 써넣으면 그것들이 지워지므로 건드리지 않는다.
_KEEP_OUT = [qn("w:drawing"), qn("w:pict"), qn("w:object"), qn("w:fldChar"), qn("w:fldSimple")]
_W14 = "http://schemas.microsoft.com/office/word/2010/wordml"


def _blocks(parent: Any, element: Any) -> Iterator[Paragraph | Table]:
    """문단과 표를 문서에 놓인 순서대로 돌려준다."""
    for child in element.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)
        elif child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                yield from _blocks(parent, content)


def _locked(element: Any) -> bool:
    return any(next(element.iter(tag), None) is not None for tag in _KEEP_OUT)


def _short(text: str, limit: int = 40) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _walk(
    parent: Any, element: Any, prefix: str, tables_only: bool = False, tables: dict | None = None
) -> Iterator[tuple[dict, Any]]:
    """(자리 정보, python-docx 객체)를 차례로 낸다. 번호는 읽을 때와 쓸 때 똑같이 매겨진다.

    `tables`를 주면 표 번호별 Table 객체를 거기에 담는다.
    """
    paragraph_no = table_no = 0
    prev_empty = False
    last_text = ""
    for block in _blocks(parent, element):
        if isinstance(block, Paragraph):
            if tables_only:
                continue
            text = block.text.strip()
            if _locked(block._p):
                prev_empty = False
                continue
            if not text and prev_empty:
                continue  # 빈 문단이 이어지면 첫 줄만 자리로 삼는다
            prev_empty = not text
            paragraph_no += 1
            item = {
                "id": f"{prefix}P{paragraph_no}",
                "kind": "paragraph",
                "text": text,
                "context": "" if text else _short(last_text),
            }
            if text:
                last_text = text
            yield item, block
            continue

        table_no += 1
        table_id = f"{prefix}T{table_no}"
        if tables is not None:
            tables[table_id] = block
        seen: set[Any] = set()
        above: dict[int, str] = {}
        row_count = len(block.rows)
        for r, row in enumerate(block.rows, start=1):
            left = ""
            current: dict[int, str] = {}
            for c, cell in enumerate(row.cells, start=1):
                text = "\n".join(p.text for p in cell.paragraphs).strip()
                current[c] = text
                if cell._tc in seen:
                    continue  # 병합된 칸은 한 번만
                seen.add(cell._tc)
                cell_id = f"{table_id}.R{r}.C{c}"
                if not any(_locked(p._p) for p in cell.paragraphs):
                    yield {
                        "id": cell_id,
                        "kind": "cell",
                        "table": table_id,
                        "row": r,
                        "col": c,
                        "rows": row_count,
                        "text": text,
                        "context": _short(left or above.get(c, "")),
                    }, cell
                if text:
                    left = text
                if cell.tables:
                    yield from _walk(cell, cell._tc, f"{cell_id}.", tables_only=True, tables=tables)
            # 빈 칸 아래의 칸도 위쪽에서 가장 가까운 제목을 찾을 수 있게, 글이 있는 칸만 기억한다.
            above.update({c: text for c, text in current.items() if text})
        prev_empty = False


def build_map(path: Path) -> list[dict]:
    doc = Document(str(path))
    return [item for item, _ in _walk(doc, doc.element.body, "")]


def _lines(text: str) -> list[str]:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1]):
            cleaned.append(line)
    while cleaned and not cleaned[-1]:
        cleaned.pop()
    return cleaned or [""]


def _set_text(paragraph: Paragraph, text: str) -> None:
    """문단의 글을 바꾸되 글자 모양은 원래 것을 따른다."""
    runs = paragraph.runs
    if runs:
        replacing = bool(paragraph.text.strip())
        runs[0].text = text
        for run in runs[1:]:
            run._r.getparent().remove(run._r)
        if replacing and runs[0]._r.rPr is not None:
            # 안내 문구는 흔히 기울임꼴이나 색 글자로 적혀 있다. 글꼴과 크기는 따르되
            # 그런 꾸밈까지 본문에 물려받지는 않는다.
            properties = runs[0]._r.rPr
            for name in ("i", "iCs", "color", "highlight"):
                for node in properties.findall(qn(f"w:{name}")):
                    properties.remove(node)
        return
    run = paragraph.add_run(text)
    # 빈 칸은 글자 모양이 문단 기호에만 저장돼 있다. 그것을 새 글에 옮긴다.
    properties = paragraph._p.pPr
    mark = properties.find(qn("w:rPr")) if properties is not None else None
    if mark is not None:
        copied = deepcopy(mark)
        for name in ("ins", "del", "moveFrom", "moveTo", "rPrChange"):
            for node in copied.findall(qn(f"w:{name}")):
                copied.remove(node)
        run._r.insert(0, copied)


def _write(first: Paragraph, text: str) -> list[Any]:
    """문단에 글을 쓴다. 여러 줄이면 같은 모양의 문단을 이어 붙인다. 글을 쓴 문단들을 돌려준다."""
    lines = _lines(text)
    _set_text(first, lines[0])
    written = [first._p]
    for line in lines[1:]:
        clone = deepcopy(first._p)
        for attr in ("paraId", "textId"):
            clone.attrib.pop(f"{{{_W14}}}{attr}", None)
        written[-1].addnext(clone)
        _set_text(Paragraph(clone, first._parent), line)
        written.append(clone)
    return written


def _append_rows(table: Table, count: int) -> None:
    """마지막 행을 복사해 빈 행을 덧붙인다. 칸 너비와 테두리는 그대로 따라온다."""
    anchor = table._tbl.tr_lst[-1]
    for _ in range(count):
        clone = deepcopy(anchor)
        for cell in clone.iter(qn("w:tc")):
            paragraphs = cell.findall(qn("w:p"))
            for extra in paragraphs[1:]:
                cell.remove(extra)
            for child in list(paragraphs[0]):
                if child.tag != qn("w:pPr"):
                    paragraphs[0].remove(child)
            for attr in ("paraId", "textId"):
                paragraphs[0].attrib.pop(f"{{{_W14}}}{attr}", None)
        anchor.addnext(clone)
        anchor = clone


def _fill(src: Path, fills: dict[str, str], extra_rows: dict[str, int] | None) -> tuple[Any, list[str], set[Any]]:
    """양식을 열어 글을 써넣는다. (문서, 못 찾은 자리 번호, 글을 쓴 문단과 칸)을 돌려준다."""
    doc = Document(str(src))
    if extra_rows:
        tables: dict[str, Table] = {}
        for _ in _walk(doc, doc.element.body, "", tables=tables):
            pass
        for table_id, count in extra_rows.items():
            if table_id in tables:
                _append_rows(tables[table_id], count)
    targets = {item["id"]: obj for item, obj in _walk(doc, doc.element.body, "")}
    missing: list[str] = []
    touched: set[Any] = set()
    for fid, text in fills.items():
        target = targets.get(fid)
        if target is None:
            missing.append(fid)
        elif isinstance(target, _Cell):
            paragraphs = target.paragraphs
            if not target.tables:
                for extra in paragraphs[1:]:
                    extra._p.getparent().remove(extra._p)
            _write(paragraphs[0], text)
            touched.add(target._tc)
        else:
            touched.update(_write(target, text))
    return doc, missing, touched


def apply(src: Path, dst: Path, fills: dict[str, str], extra_rows: dict[str, int] | None = None) -> list[str]:
    """`src`를 읽어 글을 써넣은 사본을 `dst`에 쓴다. 원본은 건드리지 않는다. 못 찾은 자리 번호를 돌려준다.

    `extra_rows`는 표 번호별로 덧붙일 행 수.
    """
    doc, missing, _ = _fill(src, fills, extra_rows)
    doc.save(str(dst))
    return missing


def preview(src: Path, fills: dict[str, str], extra_rows: dict[str, int] | None = None) -> str:
    """글을 써넣은 문서가 어떻게 읽히는지 화면에 보여 줄 HTML. 써넣은 곳에는 `w` 표시를 단다.

    글과 표의 짜임만 옮긴다. 글꼴과 여백까지 똑같지는 않다.
    """
    doc, _, touched = _fill(src, fills, extra_rows)
    return _blocks_html(doc, doc.element.body, touched)


def _paragraph_html(paragraph: Paragraph, touched: set[Any]) -> str:
    parts = []
    for run in paragraph.runs:
        text = escape(run.text).replace("\n", "<br>")
        if not text:
            continue
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        parts.append(text)
    body = "".join(parts) or escape(paragraph.text)
    classes = []
    if paragraph._p in touched:
        classes.append("w")
    if paragraph.alignment == WD_ALIGN_PARAGRAPH.CENTER:
        classes.append("center")
    sizes = [run.font.size.pt for run in paragraph.runs if run.font.size]
    if sizes and max(sizes) >= 16:
        classes.append("big")
    if not body.strip():
        classes.append("gap")
    attr = f' class="{" ".join(classes)}"' if classes else ""
    return f"<p{attr}>{body}</p>"


def _table_html(table: Table, touched: set[Any]) -> str:
    rows: list[list[dict]] = []
    placed: dict[Any, dict] = {}  # 병합된 칸은 처음 나온 자리에서 폭과 높이를 늘린다
    for row in table.rows:
        cells: list[dict] = []
        previous = None
        for cell in row.cells:
            entry = placed.get(cell._tc)
            if entry is None:
                entry = {"cell": cell, "colspan": 1, "rowspan": 1, "row": len(rows)}
                placed[cell._tc] = entry
                cells.append(entry)
            elif entry["row"] == len(rows):
                if previous is cell._tc:
                    entry["colspan"] += 1
            elif previous is not cell._tc:
                entry["rowspan"] += 1
            previous = cell._tc
        rows.append(cells)
    out = ["<table>"]
    for cells in rows:
        out.append("<tr>")
        for entry in cells:
            cell = entry["cell"]
            attrs = ' class="w"' if cell._tc in touched else ""
            if entry["colspan"] > 1:
                attrs += f' colspan="{entry["colspan"]}"'
            if entry["rowspan"] > 1:
                attrs += f' rowspan="{entry["rowspan"]}"'
            out.append(f"<td{attrs}>{_blocks_html(cell, cell._tc, touched)}</td>")
        out.append("</tr>")
    out.append("</table>")
    return "".join(out)


def _blocks_html(parent: Any, element: Any, touched: set[Any]) -> str:
    return "".join(
        _paragraph_html(block, touched) if isinstance(block, Paragraph) else _table_html(block, touched)
        for block in _blocks(parent, element)
    )
