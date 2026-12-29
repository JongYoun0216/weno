"""Timely 연결 확인. 앱 화면의 "연결 확인" 버튼과 같은 일을 터미널에서 한다.

    uv run python -m scripts.check_connection

모델 목록을 받고 아주 짧은 호출을 두 번 보낸다(크레딧이 조금 든다).
"""
from __future__ import annotations

import asyncio
import sys

from app import config, llm


async def main() -> int:
    if not config.api_key():
        print(f"연동 키가 없습니다. {config.ENV_PATH} 파일에 키를 넣어 주세요.")
        return 1
    print(f"주소: {config.base_url()}")
    try:
        report = await llm.check_connection()
    except llm.LLMError as exc:
        print(f"실패: {exc}")
        return 1
    print(f"쓸 수 있는 Claude 모델({len(report['models'])}개): {', '.join(report['models']) or '목록 없음'}")
    if report["model_changed"]:
        print(f"{report['wanted_model']}은 목록에 없어 {report['model']}로 바꿨습니다.")
    else:
        print(f"사용할 모델: {report['model']}")
    print(f"시험 호출 답: {report['reply']!r}")
    usage = report["usage"]
    print(f"시험 호출 토큰: 입력 {usage.get('input_tokens')}, 출력 {usage.get('output_tokens')}")
    caps = report["caps"]
    print(f"정리 깊이(effort) 지정: {'됨' if caps['effort'] else '안 됨'}")
    print(f"정해진 틀로 답 받기: {'됨' if caps['format'] else '안 됨(대신 글로 지시해서 받습니다)'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
