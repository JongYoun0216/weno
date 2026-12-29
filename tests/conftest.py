"""테스트는 실제 Timely를 절대 부르지 않는다. 키와 주소를 모의 서버로 돌려 놓고 시작한다."""
from __future__ import annotations

import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import pytest
import uvicorn

_DATA = tempfile.mkdtemp(prefix="recsum-test-")
os.environ["RECSUM_DATA_DIR"] = _DATA
os.environ["TIMELY_API_KEY"] = "tgpt_sk_test_key_0000"
os.environ["TIMELY_BASE_URL"] = "http://127.0.0.1:9"  # mock 픽스처가 진짜 포트로 바꾼다

from app import config  # noqa: E402

# 사용자의 실제 .env를 읽지 않게 한다.
config.ENV_PATH = Path(_DATA) / "no-such.env"


@pytest.fixture(scope="session")
def mock_server():
    from tests import mock_timely

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(mock_timely.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "모의 서버가 뜨지 않았습니다"
    os.environ["TIMELY_BASE_URL"] = f"http://127.0.0.1:{port}"
    yield mock_timely
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def mock(mock_server):
    """테스트마다 모의 서버 상태와 앱 설정을 처음으로 돌린다."""
    mock_server.state.update(reject_format=False, reject_effort=False, status=None, delay=0.0, meeting=None)
    mock_server.state["requests"].clear()
    config.SETTINGS_PATH.unlink(missing_ok=True)
    (config.DATA_DIR / "calendar.json").unlink(missing_ok=True)
    return mock_server


@pytest.fixture
def client(mock):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
