"""모의 Timely 서버에 연결한 앱을 띄운다. 크레딧을 쓰지 않고 화면을 확인할 때 쓴다.

    uv run python -m tests.demo_server     # http://127.0.0.1:8766

기록은 임시 폴더에 쌓이고 실제 기록(data 폴더)과 섞이지 않는다.
"""
from __future__ import annotations

import os
import tempfile
import threading

import uvicorn

os.environ["TIMELY_API_KEY"] = "tgpt_sk_demo_mock_0000"
os.environ["TIMELY_BASE_URL"] = "http://127.0.0.1:8799"
os.environ["RECSUM_DATA_DIR"] = os.path.join(tempfile.gettempdir(), "recsum-demo")

from tests import mock_timely  # noqa: E402

if __name__ == "__main__":
    mock_timely.state["delay"] = 0.03
    threading.Thread(
        target=lambda: uvicorn.run(mock_timely.app, host="127.0.0.1", port=8799, log_level="warning"),
        daemon=True,
    ).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8766)
