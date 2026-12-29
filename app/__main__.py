"""`python -m app` 으로 앱을 켜고 브라우저를 연다."""
from __future__ import annotations

import socket
import threading
import webbrowser

import uvicorn

HOST = "127.0.0.1"
PORT = 8642


def free_port(start: int) -> int:
    """다른 프로그램이 쓰고 있으면 그다음 번호를 쓴다."""
    for port in range(start, start + 20):
        with socket.socket() as sock:
            try:
                sock.bind((HOST, port))
            except OSError:
                continue
            return port
    raise SystemExit(f"{start}번부터 20개 포트가 모두 사용 중입니다.")


if __name__ == "__main__":
    port = free_port(PORT)
    url = f"http://{HOST}:{port}"
    print(f"WENO: {url}  (끄려면 이 창에서 Ctrl+C)")
    threading.Timer(1.5, webbrowser.open, args=[url]).start()
    # 이 PC에서만 접속할 수 있게 127.0.0.1에만 연다.
    uvicorn.run("app.main:app", host=HOST, port=port)
