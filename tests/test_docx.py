from docx import Document
from docx.shared import Pt

from app import export_docx, template_docx, templates
from tests.factory import make_meeting_template

MARKDOWN = """# 캡스톤 3차 회의

## 회의 개요
데모 일정과 **역할 분담**을 정했다.

## 결정 사항
- 백엔드는 FastAPI로 확정
- 중간 시연은 1월 둘째 주 금요일
  - 로그인과 업로드 화면 필요

## 할 일
| 할 일 | 담당 | 기한 |
|---|---|---|
| DB 스키마 초안 | 참석자 3 | 이번 주 |
| 로그인 화면 | 참석자 2 | 다음 주 수요일 |

1. 첫째
2. 둘째
"""


def test_markdown_becomes_word_document(tmp_path):
    path = tmp_path / "out.docx"
    export_docx.to_docx(MARKDOWN, path)
    doc = Document(str(path))
    headings = [(p.style.name, p.text) for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert headings[0] == ("Heading 1", "캡스톤 3차 회의")
    assert ("Heading 2", "할 일") in headings
    bold = [r.text for p in doc.paragraphs for r in p.runs if r.bold]
    assert "역할 분담" in bold
    bullets = [(p.style.name, p.text) for p in doc.paragraphs if p.style.name.startswith("List Bullet")]
    assert ("List Bullet", "백엔드는 FastAPI로 확정") in bullets
    assert ("List Bullet 2", "로그인과 업로드 화면 필요") in bullets
    table = doc.tables[0]
    assert [c.text for c in table.rows[0].cells] == ["할 일", "담당", "기한"]
    assert table.cell(2, 1).text == "참석자 2"
    assert [p.text for p in doc.paragraphs if p.text[:2] in ("1.", "2.")] == ["1. 첫째", "2. 둘째"]


def test_html_is_escaped():
    html = export_docx.to_html("# 제목\n<script>alert(1)</script>")
    assert "<h1>제목</h1>" in html
    assert "<script>" not in html
    # 화면에서는 날짜가 붙임표 자리에서 갈라지지 않는다
    assert "<td>2027\u201101\u201103</td>" in export_docx.to_html("| 날짜 |\n|---|\n| 2027-01-03 |")


def test_template_slots_are_found(tmp_path):
    path = make_meeting_template(tmp_path / "양식.docx")
    items = templates.build_map(path)
    by_id = {item["id"]: item for item in items}
    assert by_id["P1"]["text"] == "회 의 록"
    assert by_id["T1.R1.C1"]["text"] == "회의명"
    assert by_id["T1.R1.C2"]["text"] == "" and by_id["T1.R1.C2"]["context"] == "회의명"
    # 병합된 칸은 한 번만 나온다
    assert [i["id"] for i in items if i["id"].startswith("T1.R3.")] == ["T1.R3.C1", "T1.R3.C2"]
    assert by_id["T2.R2.C1"]["context"] == "할 일"  # 위 칸의 제목
    assert by_id["T2.R3.C2"]["context"] == "담당"  # 빈 칸을 건너 맨 위 제목을 찾는다

    text = templates.render(items)
    assert "[T1.R1.C1] 회의명 | [T1.R1.C2] (빈칸)" in text
    assert "표 T2 (3행, 다음 행 번호는 R4)" in text
    hint = next(i for i in items if i["text"].startswith("※"))
    assert f"[{hint['id']}] ※ 안건별로" in text


def test_fills_are_written_into_a_copy(tmp_path):
    src = make_meeting_template(tmp_path / "양식.docx")
    before = src.read_bytes()
    items = templates.build_map(src)
    hint = next(i for i in items if i["text"].startswith("※"))
    dst = tmp_path / "채움.docx"
    missing = templates.apply(
        src,
        dst,
        {
            "T1.R1.C2": "캡스톤 3차 회의",
            "T1.R4.C2": "- 데모 일정\n- 역할 분담",
            hint["id"]: "데모 일정을 논의했다.\n\n역할을 나눴다.",
            "T2.R2.C1": "DB 스키마 초안",
            "T2.R2.C2": "참석자 3",
        },
    )
    assert missing == []
    assert src.read_bytes() == before  # 원본은 그대로

    doc = Document(str(dst))
    table = doc.tables[0]
    assert table.cell(0, 1).text == "캡스톤 3차 회의"
    assert table.cell(0, 0).text == "회의명"  # 항목 이름은 그대로
    # 빈 칸에 걸려 있던 글자 크기가 채운 글에도 적용된다
    assert table.cell(0, 1).paragraphs[0].runs[0].font.size == Pt(12)
    # 여러 줄은 문단으로 나뉜다
    assert [p.text for p in table.cell(3, 1).paragraphs] == ["- 데모 일정", "- 역할 분담"]
    texts = [p.text for p in doc.paragraphs]
    start = texts.index("데모 일정을 논의했다.")
    assert texts[start : start + 3] == ["데모 일정을 논의했다.", "", "역할을 나눴다."]
    # 안내 문구가 기울임꼴이어도 채운 글은 기울이지 않는다
    for line in ("데모 일정을 논의했다.", "역할을 나눴다."):
        filled = next(p for p in doc.paragraphs if p.text == line)
        assert filled.runs[0].italic is None
    assert doc.tables[1].cell(1, 1).text == "참석자 3"
    assert "※" not in "\n".join(texts)


def test_unknown_slot_is_reported(tmp_path):
    src = make_meeting_template(tmp_path / "양식.docx")
    missing = template_docx.apply(src, tmp_path / "x.docx", {"T9.R1.C1": "없음"})
    assert missing == ["T9.R1.C1"]


def test_table_grows_when_rows_run_out(tmp_path):
    src = make_meeting_template(tmp_path / "양식.docx")
    items = templates.build_map(src)
    assert templates.extra_slot(items, "T2.R4.C2")["context"] == "담당"
    assert templates.extra_slot(items, "T2.R4.C9") is None  # 없는 열
    assert templates.extra_slot(items, "T2.R3.C1") is None  # 이미 있는 행
    assert templates.extra_slot(items, "P3") is None

    dst = tmp_path / "채움.docx"
    fills = {"T2.R2.C1": "가", "T2.R3.C1": "나", "T2.R4.C1": "다", "T2.R5.C2": "참석자 1"}
    assert templates.apply(src, dst, fills, items) == []
    table = Document(str(dst)).tables[1]
    assert [row.cells[0].text for row in table.rows] == ["할 일", "가", "나", "다", ""]
    assert table.cell(4, 1).text == "참석자 1"
    assert len(Document(str(src)).tables[1].rows) == 3  # 원본은 그대로


def test_preview_shows_the_finished_document(tmp_path):
    src = make_meeting_template(tmp_path / "양식.docx")
    items = templates.build_map(src)
    hint = next(i for i in items if i["text"].startswith("※"))
    fills = {"T1.R1.C2": "캡스톤 <3차> 회의", "T1.R3.C2": "참석자 1", hint["id"]: "첫 줄\n둘째 줄", "T2.R4.C1": "덧붙인 일"}
    html = templates.preview(src, fills, items)
    assert '<p class="center big"><strong>회 의 록</strong></p>' in html
    assert '<td class="w"><p>캡스톤 &lt;3차&gt; 회의</p></td>' in html  # 써넣은 칸에 표시, 글은 이스케이프
    assert '<td><p><strong>회의명</strong></p></td>' in html  # 항목 이름 칸은 표시 없음
    assert '<td class="w" colspan="3"><p>참석자 1</p></td>' in html  # 병합된 칸
    assert '<p class="w">첫 줄</p><p class="w">둘째 줄</p>' in html
    assert "※" not in html
    assert html.count("<tr>") == 5 + 4  # 둘째 표에 행이 하나 늘었다
    assert not (tmp_path / "채움.docx").exists()  # 미리 보기는 파일을 만들지 않는다
