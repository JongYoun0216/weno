"""회의 정리본이 정해진 틀을 따르는지 본다. Claude를 부르지 않는다.

사용자가 정한 틀은 다섯 항목(회의 요약, 결정사항, 액션 아이템, 주요 논의 사항, 다음 회의 안건)이고
그 뒤에 일정과 바로잡은 용어가 붙을 수 있다. 정리본마다 모양이 달라지면 기록으로 쓰기 어려우므로,
제목 표기는 여기서 바로잡고 항목이 빠진 경우에는 화면에 알린다.
"""
from __future__ import annotations

import re

REQUIRED = ["1. 회의 요약", "2. 결정사항", "3. 액션 아이템", "4. 주요 논의 사항", "5. 다음 회의 안건"]
OPTIONAL = ["일정", "바로잡은 용어"]
_CANONICAL = {re.sub(r"^\d+\.\s*|\s", "", name): name for name in REQUIRED + OPTIONAL}
_HEADING = re.compile(r"^##\s+(.*?)\s*$")
_NONE = "언급 없음"


def _key(title: str) -> str:
    return re.sub(r"^\d+[.)]\s*|[\s·:]", "", title)


def normalize(markdown: str) -> str:
    """"## 결정 사항"처럼 번호나 띄어쓰기만 다른 제목을 정해진 표기로 고친다. 내용은 건드리지 않는다."""
    lines = []
    for line in markdown.split("\n"):
        match = _HEADING.match(line)
        canonical = _CANONICAL.get(_key(match[1])) if match else None
        lines.append(f"## {canonical}" if canonical else line)
    return "\n".join(lines)


def _sections(markdown: str) -> list[tuple[str, str]]:
    """(제목, 본문) 목록. 둘째 단계 제목(##)으로 나눈다."""
    found: list[tuple[str, list[str]]] = []
    for line in markdown.split("\n"):
        match = _HEADING.match(line)
        if match:
            found.append((match[1], []))
        elif found:
            found[-1][1].append(line)
    return [(title, "\n".join(body).strip()) for title, body in found]


def problems(markdown: str) -> list[str]:
    """틀에서 벗어난 점을 사람이 읽을 말로 돌려준다. 없으면 빈 목록."""
    found: list[str] = []
    if not markdown.lstrip().startswith("# "):
        found.append("맨 위에 회의 제목이 없습니다")
    sections = _sections(markdown)
    titles = [title for title, _ in sections]
    bodies = dict(sections)
    for name in REQUIRED:
        if name not in titles:
            found.append(f"'{name}' 항목이 없습니다")
        elif not bodies[name]:
            found.append(f"'{name}' 항목이 비어 있습니다")
    present = [title for title in titles if title in REQUIRED]
    if present != [name for name in REQUIRED if name in present]:
        found.append("항목의 순서가 정해진 틀과 다릅니다")
    extra = [title for title in titles if title not in REQUIRED + OPTIONAL]
    if extra:
        found.append(f"틀에 없는 항목이 있습니다: {', '.join(extra)}")
    actions = bodies.get("3. 액션 아이템", "")
    if actions and _NONE not in actions and not re.search(r"\|\s*액션 아이템\s*\|\s*담당자\s*\|\s*마감일\s*\|", actions):
        found.append("액션 아이템이 '액션 아이템 | 담당자 | 마감일' 표로 적혀 있지 않습니다")
    return found
