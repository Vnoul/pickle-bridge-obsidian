"""설정 파일 위치와 읽기/쓰기 (Windows·macOS·Linux 공통)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_DIR = "pickle-bridge-obsidian"
FILENAME = "config.json"
DEFAULTS = {"folder": "Bridge", "to": "pickle", "assistants": ["pickle", "muse"]}


class ConfigError(Exception):
    """설정이 없거나 깨졌을 때."""


def config_dir() -> Path:
    """OS별 설정 폴더. PBO_HOME 으로 덮어쓸 수 있다."""
    override = os.environ.get("PBO_HOME")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")
    return Path(base) / APP_DIR


def config_path() -> Path:
    return config_dir() / FILENAME


def _raw() -> dict:
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as exc:
        raise ConfigError("설정 파일이 깨졌습니다(%s): %s" % (config_path(), exc)) from exc


def load() -> dict:
    data = {**DEFAULTS, **_raw()}
    if not data.get("vault"):
        raise ConfigError(
            "볼트가 설정되지 않았습니다.\n먼저 실행하세요: pob setup --vault \"<Obsidian 볼트 경로>\""
        )
    return data


def mailbox() -> Path:
    cfg = load()
    return Path(cfg["vault"]).expanduser() / cfg["folder"]


def save(**values) -> Path:
    data = _raw()
    data.update({k: v for k, v in values.items() if v is not None})
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
