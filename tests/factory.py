"""테스트와 시연에 쓰는 예시 파일을 만든다. 내용은 모두 지어낸 것이다.

    uv run python -m tests.factory   # samples 폴더에 예시 전사본과 양식을 만든다
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

SAMPLE_TRANSCRIPT = """캡스톤 3차 회의
2026.12.22 화 오후 4:00 ・ 12분 40초
참석자 1, 참석자 2, 참석자 3

참석자 1 00:00
자 그러면 캡스톤 3차 회의 시작하겠습니다. 오늘은 데모 일정이랑 역할 분담 두 가지 정하면 됩니다.

참석자 2 00:14
네 먼저 데모 일정부터 말씀드리면 교수님이 1월 둘째 주 금요일에 중간 시연을 하자고 하셨어요.

참석자 2 00:27
그래서 1월 9일까지는 로그인이랑 업로드 화면이 돌아가야 합니다.

참석자 3 00:41
백엔드는 패스트 API로 가기로 한 거 맞죠? 지난번에 장고 얘기도 나왔었는데.

참석자 1 00:52
네 패스트 API로 확정하겠습니다. 장고는 러닝 커브 때문에 빼기로 했어요.

참석자 3 03:10
그러면 저는 이번 주 안에 디비 스키마 초안 올리겠습니다. 포스트그레스 기준으로요.

참석자 2 03:25
프론트는 제가 리액트로 로그인 화면이랑 업로드 화면 맡을게요. 다음 주 수요일까지 하겠습니다.

참석자 1 06:02
배포는 어디에 할지는 아직 못 정했는데 다음 회의 때 다시 얘기하죠. 학교 서버를 쓸 수 있는지 제가 조교님한테 물어보겠습니다.

참석자 3 09:48
다음 회의는 12월 29일 같은 시간에 하는 걸로 하죠.

참석자 1 12:30
네 그럼 오늘 회의는 여기까지 하겠습니다. 수고하셨습니다.
"""


def make_meeting_template(path: Path) -> Path:
    """표와 본문 자리가 섞인 회의록 양식."""
    doc = Document()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("회 의 록")
    run.bold = True
    run.font.size = Pt(20)
    doc.add_paragraph()

    table = doc.add_table(rows=5, cols=4)
    table.style = "Table Grid"
    labels = {
        (0, 0): "회의명",
        (0, 2): "작성자",
        (1, 0): "일시",
        (1, 2): "장소",
        (2, 0): "참석자",
        (3, 0): "안건",
        (4, 0): "결정 사항",
    }
    for (r, c), text in labels.items():
        cell = table.cell(r, c)
        cell.paragraphs[0].add_run(text).bold = True
    # 넓은 칸은 병합한다
    for r in (2, 3, 4):
        table.cell(r, 1).merge(table.cell(r, 3))
    # 빈 칸의 글자 모양은 문단 기호에만 들어 있다. 채운 뒤에도 유지되는지 보려고 크기를 준다.
    for r, c in ((0, 1), (1, 1), (3, 1)):
        mark = table.cell(r, c).paragraphs[0].paragraph_format.element.get_or_add_pPr()
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        rpr = OxmlElement("w:rPr")
        size = OxmlElement("w:sz")
        size.set(qn("w:val"), "24")
        rpr.append(size)
        mark.append(rpr)

    doc.add_paragraph()
    doc.add_paragraph().add_run("1. 논의 내용").bold = True
    hint = doc.add_paragraph().add_run("※ 안건별로 논의한 내용을 적습니다.")
    hint.italic = True
    doc.add_paragraph()
    doc.add_paragraph().add_run("2. 할 일").bold = True
    todo = doc.add_table(rows=3, cols=3)
    todo.style = "Table Grid"
    for c, text in enumerate(("할 일", "담당", "기한")):
        todo.cell(0, c).paragraphs[0].add_run(text).bold = True
    doc.add_paragraph()
    doc.add_paragraph("위와 같이 회의 내용을 보고합니다.")
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


if __name__ == "__main__":
    samples = Path(__file__).resolve().parent.parent / "samples"
    samples.mkdir(exist_ok=True)
    (samples / "회의_전사본_예시.txt").write_text(SAMPLE_TRANSCRIPT, encoding="utf-8")
    make_meeting_template(samples / "회의록_양식_예시.docx")
    print("samples 폴더에 예시 파일을 만들었습니다.")
