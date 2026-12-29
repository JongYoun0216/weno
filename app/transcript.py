"""클로바노트 전사본을 읽고 Claude에 보내기 좋은 형태로 다듬는다.

클로바노트 내보내기 파일은 보통 아래처럼 생겼다.

    참석자 1 00:05
    안녕하세요. 오늘 회의 시작하겠습니다.

    참석자 2 00:12
    네, 먼저 지난주 진행 상황부터...

시간이나 참석자를 빼고 내보낸 파일, 직접 붙여 넣은 글도 받아야 하므로
머리줄을 찾지 못하면 글 전체를 한 덩어리로 다룬다.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

_TIME = r"(?:\d{1,2}:)?\d{1,2}:\d{2}"
# "참석자 1 00:05" 처럼 이름 뒤에 시간이 붙은 줄
_SPEAKER_TIME = re.compile(rf"^(?P<speaker>\S.{{0,38}}?)\s+(?P<time>{_TIME})$")
# 시간을 빼고 내보냈을 때의 "참석자 1"
_SPEAKER_ONLY = re.compile(r"^(?P<speaker>(?:참석자|화자|발화자|Speaker)\s*\d+)$", re.IGNORECASE)
# 참석자를 빼고 내보냈을 때의 "00:05"
_TIME_ONLY = re.compile(rf"^(?P<time>{_TIME})$")
# "[00:05] 참석자 1: 안녕하세요" 처럼 한 줄에 다 들어 있는 형식
_INLINE = re.compile(
    rf"^\[?(?P<time>{_TIME})\]?\s+(?P<speaker>[^:：]{{1,38}}?)\s*[:：]\s*(?P<text>\S.*)$"
)


@dataclass
class Utterance:
    speaker: str | None
    start: int | None  # 녹음 시작부터 흐른 초
    text: str


def _seconds(stamp: str) -> int:
    total = 0
    for part in stamp.split(":"):
        total = total * 60 + int(part)
    return total


def _stamp(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def read_text_file(path: Path) -> str:
    """txt, md, docx 파일에서 글을 꺼낸다."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        from docx import Document

        doc = Document(str(path))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                lines.append("\t".join(cell.text for cell in row.cells))
        return "\n".join(lines)
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse(raw: str) -> tuple[list[Utterance], str]:
    """(발화 목록, 머리말)을 돌려준다. 머리말은 첫 발화 앞에 있던 제목·날짜 같은 줄."""
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    utterances: list[Utterance] = []
    preamble: list[str] = []
    current: Utterance | None = None
    prev_blank = True

    for line in lines:
        stripped = line.strip()
        if not stripped:
            prev_blank = True
            continue

        header: Utterance | None = None
        inline = _INLINE.match(stripped)
        if inline:
            header = Utterance(inline["speaker"].strip(), _seconds(inline["time"]), inline["text"])
        elif prev_blank:
            # 머리줄은 빈 줄 다음에 온다. 이 조건이 없으면 "회의는 내일 10:30" 같은
            # 본문 줄을 머리줄로 잘못 읽는다.
            if m := _SPEAKER_TIME.match(stripped):
                header = Utterance(m["speaker"].strip(), _seconds(m["time"]), "")
            elif m := _TIME_ONLY.match(stripped):
                header = Utterance(None, _seconds(m["time"]), "")
            elif m := _SPEAKER_ONLY.match(stripped):
                header = Utterance(m["speaker"].strip(), None, "")
        prev_blank = False

        if header is not None:
            current = header
            utterances.append(current)
        elif current is None:
            preamble.append(stripped)
        else:
            current.text = f"{current.text} {stripped}".strip()

    utterances = [u for u in utterances if u.text]
    if len(utterances) < 2:
        # 머리줄이 없는 글. 통째로 한 덩어리로 둔다.
        body = "\n".join(line.strip() for line in lines if line.strip())
        return ([Utterance(None, None, body)] if body else []), ""
    return utterances, "\n".join(preamble)


def compact(utterances: list[Utterance], marker_every: int = 180) -> str:
    """같은 사람이 이어서 한 말을 합치고, 시간 표시는 몇 분에 한 번만 남긴다.

    발화마다 붙은 시간 표시를 그대로 보내면 내용과 상관없는 토큰이 많이 든다.
    """
    merged: list[Utterance] = []
    for utt in utterances:
        if merged and merged[-1].speaker == utt.speaker and utt.speaker is not None:
            merged[-1].text = f"{merged[-1].text} {utt.text}"
        else:
            merged.append(Utterance(utt.speaker, utt.start, utt.text))

    out: list[str] = []
    last_marker: int | None = None
    for utt in merged:
        prefix = ""
        if utt.start is not None and (last_marker is None or utt.start - last_marker >= marker_every):
            prefix = f"[{_stamp(utt.start)}] "
            last_marker = utt.start
        speaker = f"{utt.speaker}: " if utt.speaker else ""
        out.append(f"{prefix}{speaker}{utt.text}")
    return "\n".join(out)


def build(raw: str, source_name: str = "") -> dict:
    """세션에 저장할 전사본 묶음을 만든다."""
    utterances, preamble = parse(raw)
    speakers: list[str] = []
    for utt in utterances:
        if utt.speaker and utt.speaker not in speakers:
            speakers.append(utt.speaker)
    starts = [u.start for u in utterances if u.start is not None]
    compacted = compact(utterances)
    return {
        "source_name": source_name,
        "raw": raw,
        "preamble": preamble,
        "utterances": [asdict(u) for u in utterances],
        "compact": compacted,
        "stats": {
            "raw_chars": len(raw),
            "compact_chars": len(compacted),
            "utterances": len(utterances),
            "speakers": speakers,
            "duration_sec": max(starts) if starts else None,
        },
    }
