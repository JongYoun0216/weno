"""정리본(마크다운)을 화면용 HTML과 Word 문서로 바꾼다."""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from markdown_it import MarkdownIt
from markdown_it.token import Token

# html을 꺼 두면 정리본에 섞인 태그가 화면에서 실행되지 않고 글자로 보인다.
_md = MarkdownIt("commonmark", {"html": False}).enable("table")

FONT = "맑은 고딕"
_HEADING_SIZES = {1: 18, 2: 14, 3: 12, 4: 11}


_ISO_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def to_html(markdown: str) -> str:
    html = _md.render(markdown or "")
    # 좁은 표 칸에서 2027-01-03 같은 날짜가 붙임표 자리에서 두 줄로 갈라지지 않게,
    # 화면에 보일 때만 줄바꿈되지 않는 붙임표로 바꾼다. 정리본 원문과 Word 파일은 그대로다.
    return _ISO_DATE.sub("\\1\u2011\\2\u2011\\3", html)


def parse(markdown: str) -> list[Token]:
    """마크다운을 조각(제목, 문단, 표…) 목록으로 푼다."""
    return _md.parse(markdown or "")


def _set_font(style, size: float | None = None, bold: bool | None = None) -> None:
    style.font.name = FONT
    fonts = style.element.rPr.rFonts
    fonts.set(qn("w:eastAsia"), FONT)
    # 테마 글꼴 지정이 남아 있으면 위에서 정한 글꼴보다 먼저 적용된다.
    for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{attr}"), None)
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold


def _new_document() -> Document:
    doc = Document()
    _set_font(doc.styles["Normal"], 10.5)
    for level, size in _HEADING_SIZES.items():
        style = doc.styles[f"Heading {level}"]
        _set_font(style, size, True)
        style.font.color.rgb = RGBColor(0x1F, 0x1F, 0x1F)
    for name in ("List Bullet", "List Bullet 2", "List Bullet 3", "Quote"):
        _set_font(doc.styles[name])
    return doc


def _inline(paragraph, children: list[Token] | None, bold: bool = False) -> None:
    strong = 1 if bold else 0
    emphasis = 0
    for child in children or []:
        kind = child.type
        if kind == "strong_open":
            strong += 1
        elif kind == "strong_close":
            strong -= 1
        elif kind == "em_open":
            emphasis += 1
        elif kind == "em_close":
            emphasis -= 1
        elif kind == "hardbreak":
            paragraph.add_run().add_break(WD_BREAK.LINE)
        elif kind == "softbreak":
            paragraph.add_run(" ")
        elif kind in ("text", "code_inline"):
            run = paragraph.add_run(child.content)
            run.bold = True if strong else None
            run.italic = True if emphasis else None
            if kind == "code_inline":
                run.font.name = "Consolas"


def _shade(cell, color: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shading)


def _table(doc: Document, tokens: list[Token], start: int) -> int:
    """table_open에서 시작해 표를 만들고 table_close 다음 위치를 돌려준다."""
    rows: list[list[Token]] = []
    header_rows = 0
    index = start + 1
    in_head = False
    while tokens[index].type != "table_close":
        kind = tokens[index].type
        if kind == "thead_open":
            in_head = True
        elif kind == "thead_close":
            in_head = False
        elif kind == "tr_open":
            rows.append([])
            if in_head:
                header_rows += 1
        elif kind in ("th_open", "td_open"):
            rows[-1].append(tokens[index + 1])
        index += 1

    if rows:
        columns = max(len(row) for row in rows)
        table = doc.add_table(rows=len(rows), cols=columns)
        table.style = "Table Grid"
        for r, row in enumerate(rows):
            for c, inline in enumerate(row):
                cell = table.cell(r, c)
                _inline(cell.paragraphs[0], inline.children, bold=r < header_rows)
                if r < header_rows:
                    _shade(cell, "EDEDED")
        doc.add_paragraph()
    return index + 1


def to_docx(markdown: str, path: Path) -> None:
    doc = _new_document()
    tokens = _md.parse(markdown or "")
    lists: list[dict] = []  # 겹친 목록. {"ordered": bool, "count": int}
    quote_depth = 0
    index = 0
    while index < len(tokens):
        token = tokens[index]
        kind = token.type
        if kind == "heading_open":
            level = min(int(token.tag[1]), 4)
            _inline(doc.add_heading(level=level), tokens[index + 1].children)
            index += 3
            continue
        if kind == "paragraph_open":
            inline = tokens[index + 1]
            first_in_item = tokens[index - 1].type == "list_item_open"
            if lists and lists[-1]["ordered"]:
                # Word 자동 번호는 문서 안의 다른 목록과 번호가 이어져 버려서 번호를 글자로 적는다.
                paragraph = doc.add_paragraph()
                paragraph.paragraph_format.left_indent = Cm(0.6 * len(lists))
                if first_in_item:
                    lists[-1]["count"] += 1
                    paragraph.add_run(f"{lists[-1]['count']}. ")
            elif lists:
                depth = min(len(lists), 3)
                paragraph = doc.add_paragraph(style="List Bullet" if depth == 1 else f"List Bullet {depth}")
            elif quote_depth:
                paragraph = doc.add_paragraph(style="Quote")
            else:
                paragraph = doc.add_paragraph()
            _inline(paragraph, inline.children)
            index += 3
            continue
        if kind == "bullet_list_open":
            lists.append({"ordered": False, "count": 0})
        elif kind == "ordered_list_open":
            lists.append({"ordered": True, "count": 0})
        elif kind in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
        elif kind == "blockquote_open":
            quote_depth += 1
        elif kind == "blockquote_close":
            quote_depth -= 1
        elif kind in ("fence", "code_block"):
            paragraph = doc.add_paragraph()
            lines = token.content.rstrip("\n").split("\n")
            for number, line in enumerate(lines):
                run = paragraph.add_run(line)
                run.font.name = "Consolas"
                if number < len(lines) - 1:
                    run.add_break(WD_BREAK.LINE)
        elif kind == "table_open":
            index = _table(doc, tokens, index)
            continue
        index += 1
    doc.save(str(path))
