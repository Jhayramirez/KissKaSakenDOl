"""Local settings. Secrets stay in data/ and are not committed."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

def _runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


ROOT = _runtime_root()
DATA = ROOT / "data"
CONFIG_PATH = DATA / "config.json"
LAST_PATH = DATA / "last_proxy.json"

VERSION = "1.1.0"

DEFAULTS = {
    "anyip_api_key": "",
    "diddysms_api_key": "",
    "anymessage_api_key": "",
    "linken_port": 40080,
    "rotation_hash": "",
    "va_name": "",
    "kiss_login_key": "",
    "kiss_base": "https://21snaps.laravel.cloud",
}

_lock = threading.Lock()


def _read(path: Path, fallback: dict) -> dict:
    if not path.exists():
        return dict(fallback)
    try:
        stored = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return dict(fallback)
    if not isinstance(stored, dict):
        return dict(fallback)
    return stored


def load_config() -> dict:
    with _lock:
        DATA.mkdir(exist_ok=True)
        merged = dict(DEFAULTS)
        merged.update(_read(CONFIG_PATH, {}))
        if not CONFIG_PATH.exists():
            CONFIG_PATH.write_text(json.dumps(merged, indent=2) + "\n")
        return merged


def save_config(updates: dict) -> dict:
    with _lock:
        DATA.mkdir(exist_ok=True)
        current = dict(DEFAULTS)
        current.update(_read(CONFIG_PATH, {}))
        for key in DEFAULTS:
            if key not in updates:
                continue
            value = updates[key]
            if key == "linken_port":
                current[key] = int(value)
                continue
            if key == "va_name":
                current[key] = str(value or "").strip()
                continue
            if key == "kiss_base":
                text = str(value or "").strip().rstrip("/")
                if text:
                    current[key] = text
                continue
            if isinstance(value, str) and value.strip():
                current[key] = value.strip()
        CONFIG_PATH.write_text(json.dumps(current, indent=2) + "\n")
        return current


def hint(secret: str) -> str:
    secret = secret or ""
    if len(secret) < 4:
        return ""
    return secret[-4:]


def public_view(cfg: dict) -> dict:
    return {
        "anyip_set": bool(cfg.get("anyip_api_key")),
        "diddy_set": bool(cfg.get("diddysms_api_key")),
        "anymessage_set": bool(cfg.get("anymessage_api_key")),
        "anyip_hint": hint(cfg.get("anyip_api_key", "")),
        "diddy_hint": hint(cfg.get("diddysms_api_key", "")),
        "anymessage_hint": hint(cfg.get("anymessage_api_key", "")),
        "linken_port": int(cfg.get("linken_port") or 40080),
        "rotation_hash_set": bool(cfg.get("rotation_hash")),
        "rotation_hint": hint(cfg.get("rotation_hash", "")),
        "va_name": str(cfg.get("va_name") or "").strip(),
        "kiss_login_set": bool(cfg.get("kiss_login_key")),
        "kiss_login_hint": hint(cfg.get("kiss_login_key", "")),
        "kiss_base": str(cfg.get("kiss_base") or "https://21snaps.laravel.cloud"),
        "version": VERSION,
    }


def load_last() -> dict | None:
    with _lock:
        stored = _read(LAST_PATH, {})
        return stored or None


def save_last(payload: dict) -> None:
    with _lock:
        DATA.mkdir(exist_ok=True)
        LAST_PATH.write_text(json.dumps(payload, indent=2) + "\n")
