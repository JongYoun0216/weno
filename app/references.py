"""참고자료(강의자료, 용어집)에서 글만 꺼낸다."""
from __future__ import annotations

from pathlib import Path

from . import transcript

SUPPORTED = {".pdf", ".pptx", ".docx", ".txt", ".md"}


class Unsupported(Exception):
    pass


def extract(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[{number}쪽]\n{text}")
        return "\n\n".join(pages)
    if suffix == ".pptx":
        from pptx import Presentation

        slides = []
        for number, slide in enumerate(Presentation(str(path)).slides, start=1):
            texts = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    texts.extend(p.text for p in shape.text_frame.paragraphs if p.text.strip())
                if getattr(shape, "has_table", False) and shape.has_table:
                    for row in shape.table.rows:
                        texts.append(" | ".join(cell.text for cell in row.cells))
            if texts:
                slides.append(f"[슬라이드 {number}]\n" + "\n".join(texts))
        return "\n\n".join(slides)
    if suffix in {".docx", ".txt", ".md"}:
        return transcript.read_text_file(path).strip()
    raise Unsupported(f"{suffix or '확장자 없음'} 형식은 참고자료로 읽을 수 없습니다. PDF, PPTX, DOCX, TXT, MD만 됩니다.")
