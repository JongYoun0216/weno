"""회의 전사본을 실제 Claude로 정리해 보고, 정리본이 틀을 지키고 읽기 쉬운지 숫자로 본다.

    uv run python -m scripts.check_summary samples/회의_15분_예시.txt samples/회의_결정없음_예시.txt

지시문(app/prompts.py)을 고친 뒤에 돌려 보는 용도다. 파일마다 Claude를 한 번씩 부르므로 토큰이 든다.
기록으로 저장하지 않고, 정리본은 data/check 폴더에 파일로만 남긴다.
"""
from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

from app import config, llm, schedule, summary_check, transcript


def _bullets(markdown: str) -> list[str]:
    return [line.strip()[2:] for line in markdown.split("\n") if line.strip().startswith("- ")]


def _measure(markdown: str, raw_chars: int) -> dict:
    bullets = _bullets(markdown)
    lines = [line.strip() for line in markdown.split("\n") if len(line.strip()) > 15 and not line.startswith(("#", "|"))]
    decisions = re.search(r"## 2\. 결정사항\n(.*?)(?=\n## |\Z)", markdown, re.S)
    outside = markdown.replace(decisions.group(1), "") if decisions else markdown
    items = schedule.candidates(markdown)
    return {
        "틀에서 벗어난 점": summary_check.problems(markdown) or "없음",
        "분량": f"{len(markdown):,}자 (전사본 {raw_chars:,}자의 {len(markdown) / raw_chars:.0%})",
        "불릿": f"{len(bullets)}개, 평균 {sum(map(len, bullets)) / max(len(bullets), 1):.0f}자, 가장 긴 것 {max(map(len, bullets), default=0)}자",
        "90자 넘는 불릿": sum(len(b) > 90 for b in bullets),
        "'~습니다'로 끝나는 줄": sum(bool(re.search(r"습니다\.?$", line)) for line in lines),
        "결정사항 밖의 굵은 글씨": outside.count("**") // 2,
        "글자까지 똑같이 되풀이된 줄": len(lines) - len(set(lines)),
        "달력 후보": f"일정 {sum(i['kind'] == 'event' for i in items)}건, 액션 아이템 마감 {sum(i['kind'] == 'action' for i in items)}건",
    }


async def _one(path: Path) -> tuple[Path, dict, dict, str]:
    raw = path.read_text(encoding="utf-8")
    session = {"id": "check", "kind": "meeting", "memo": "", "transcript": transcript.build(raw, path.name), "references": []}
    summary: dict = {}
    async for kind, payload in llm.stream_summary(session):
        if kind == "summary":
            summary = payload
    return path, _measure(summary["markdown"], len(raw)), summary, summary["markdown"]


async def main(paths: list[str]) -> int:
    if not paths:
        print(__doc__)
        return 1
    out = config.DATA_DIR / "check"
    out.mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(_one(Path(p)) for p in paths))
    failed = 0
    for path, measures, summary, markdown in results:
        (out / f"{path.stem}.md").write_text(markdown, encoding="utf-8", newline="\n")
        usage = summary["usage"]
        print(f"\n=== {path.name} ===")
        for name, value in measures.items():
            print(f"  {name}: {value}")
        print(f"  토큰: 입력 {usage['input_tokens']:,}, 출력 {usage['output_tokens']:,} ({summary['model']})")
        if summary.get("warning"):
            print(f"  경고: {summary['warning']}")
            failed += 1
    print(f"\n정리본은 {out} 폴더에 저장했습니다.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
