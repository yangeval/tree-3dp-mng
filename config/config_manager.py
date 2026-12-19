from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def get_app_dir() -> Path:
    """Return directory containing the executable (frozen) or project root (source)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_settings_path() -> Path:
    app_dir = get_app_dir()
    if getattr(sys, "frozen", False):
        return app_dir / "settings.json"
    return app_dir / "config" / "settings.json"


def get_logs_dir() -> Path:
    logs_dir = get_app_dir() / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir


def default_settings() -> dict[str, Any]:
    return {
        "printers": [
            {
                "id": f"A1-0{i}",
                "name": f"Bambu A1 #{i}",
                "ip": f"192.168.0.{100 + i}",
                "serial": "",
                "access_code": "",
            }
            for i in range(1, 6)
        ],
        "refresh_interval": 10,
        "bambu_studio_path": "",
        "mock_mode": False,
    }


def load_settings() -> dict[str, Any]:
    path = get_settings_path()
    if not path.exists():
        data = default_settings()
        save_settings(data)
        return data

    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return default_settings()

    if not isinstance(data, dict):
        return default_settings()

    defaults = default_settings()
    for key, val in defaults.items():
        data.setdefault(key, val)
    return data


def save_settings(data: dict[str, Any]) -> Path:
    path = get_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path
