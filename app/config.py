"""경로, 설정 파일, Timely 연결 정보."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
DATA_DIR = Path(os.environ.get("RECSUM_DATA_DIR") or ROOT / "data")
SESSIONS_DIR = DATA_DIR / "sessions"
TEMPLATES_DIR = DATA_DIR / "templates"
SETTINGS_PATH = DATA_DIR / "settings.json"

DEFAULT_BASE_URL = "https://hello.timelyai.io/api/v2/chat/direct/anthropic"

# 설정한 모델을 스페이스에서 쓸 수 없을 때 앞에서부터 차례로 고른다.
PREFERRED_MODELS = [
    "claude-opus-5-6",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-opus-4-8",
    "claude-sonnet-5-6",
    "claude-sonnet-5-5",
    "claude-sonnet-5",
]
EFFORTS = ["low", "medium", "high"]

DEFAULT_SETTINGS: dict[str, Any] = {
    "model": "claude-opus-5-6",
    "effort": "medium",
    # Timely가 받아 주는 요청 항목. 연결 확인이나 실제 호출에서 거절되면 False로 바뀐다.
    "caps": {"effort": True, "format": True},
    "models": [],
}


def _read_env_file() -> dict[str, str]:
    """`.env`를 매번 다시 읽는다. 키를 넣은 뒤 앱을 다시 켜지 않아도 되게 하려는 것."""
    values: dict[str, str] = {}
    try:
        text = ENV_PATH.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("\"'")
    return values


def _env(name: str) -> str:
    return (os.environ.get(name) or _read_env_file().get(name) or "").strip()


def api_key() -> str:
    return _env("TIMELY_API_KEY")


def base_url() -> str:
    return _env("TIMELY_BASE_URL") or DEFAULT_BASE_URL


def load_settings() -> dict[str, Any]:
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    try:
        saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    for key, value in saved.items():
        if key == "caps" and isinstance(value, dict):
            settings["caps"].update(value)
        elif key in settings:
            settings[key] = value
    return settings


def save_settings(patch: dict[str, Any]) -> dict[str, Any]:
    settings = load_settings()
    for key, value in patch.items():
        if key == "caps" and isinstance(value, dict):
            settings["caps"].update(value)
        elif key in DEFAULT_SETTINGS:
            settings[key] = value
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(SETTINGS_PATH)
    return settings


def public_settings() -> dict[str, Any]:
    """화면에 보여 줄 설정. 키 값은 내보내지 않는다."""
    settings = load_settings()
    key = api_key()
    return {
        "model": settings["model"],
        "effort": settings["effort"],
        "models": settings["models"],
        "caps": settings["caps"],
        "efforts": EFFORTS,
        "has_key": bool(key),
        "key_hint": f"…{key[-4:]}" if len(key) >= 12 else "",
        "env_path": str(ENV_PATH),
        "base_url": base_url(),
    }
