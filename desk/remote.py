"""Pull VA keys from 21snaps and send logs and the desk copy back."""

from __future__ import annotations

import threading
import time

from desk.config import load_config, save_config
from desk.net import ApiError, call, error_message, parse_json

DEFAULT_BASE = "https://21snaps.laravel.cloud"
_lock = threading.Lock()
_state: dict = {}
_usage: dict = {}
_error = "Paste the login key in Connections."
_seen: set[str] = set()
_watch_started = False


def _json_body(raw: str):
    data = parse_json(raw)
    if isinstance(data, dict):
        return data
    text = raw or ""
    start = text.find("{")
    if start < 0:
        return None
    return parse_json(text[start:])


def base_url() -> str:
    return str(load_config().get("kiss_base") or DEFAULT_BASE).strip().rstrip("/") or DEFAULT_BASE


def _login() -> str:
    return str(load_config().get("kiss_login_key") or "").strip()


def _headers() -> dict:
    return {"Authorization": f"Bearer {_login()}", "Accept": "application/json"}


def refresh() -> dict:
    global _state, _error, _usage
    login = _login()
    if not login:
        with _lock:
            _state = {}
            _usage = {}
            _error = "Paste the login key in Connections."
        return public()
    try:
        status, raw = call(f"{base_url()}/api/kiss/state", headers=_headers(), timeout=12)
    except ApiError as exc:
        with _lock:
            _state = {}
            _usage = {}
            _error = str(exc)
        return public()
    data = _json_body(raw)
    if status >= 400 or not isinstance(data, dict):
        message = ""
        if isinstance(data, dict):
            message = str(data.get("error") or "")
        with _lock:
            _state = {}
            _usage = {}
            _error = message or error_message(status, raw) or "21snaps did not accept the login key."
        return public()
    va = str(data.get("va") or "").strip()
    if va:
        save_config({"va_name": va})
    with _lock:
        _state = data
        _error = ""
    refresh_usage()
    return public()


def public() -> dict:
    with _lock:
        state = dict(_state)
        error = _error
    def slot(name: str) -> dict:
        item = state.get(name) if isinstance(state.get(name), dict) else {}
        return item

    anyip = slot("anyip")
    diddy = slot("diddy")
    mail = slot("anymessage")
    rotation = slot("rotation")
    with _lock:
        usage = dict(_usage)
    return {
        "va_name": str(state.get("va") or "").strip(),
        "kiss_error": error,
        "kiss_login_set": bool(_login()),
        "anyip_set": bool(anyip.get("on") and anyip.get("key")),
        "diddy_set": bool(diddy.get("on") and diddy.get("key")),
        "anymessage_set": bool(mail.get("on") and mail.get("key")),
        "rotation_hash_set": bool(rotation.get("on") and rotation.get("hash")),
        "anyip_on": bool(anyip.get("on")),
        "anyip_account_id": str(anyip.get("account_id") or "").strip(),
        "diddy_on": bool(diddy.get("on")),
        "anymessage_on": bool(mail.get("on")),
        "rotation_on": bool(rotation.get("on")),
        "data_ok": bool(usage.get("ok")),
        "data_limited": bool(usage.get("limited")),
        "data_left_bytes": usage.get("left_bytes"),
        "data_used_bytes": usage.get("consumption_bytes"),
        "data_quota_bytes": usage.get("quota_bytes"),
        "data_detail": str(usage.get("detail") or ""),
    }


def secret(kind: str) -> str:
    refresh_if_stale()
    with _lock:
        state = dict(_state)
        error = _error
    if error and not state:
        raise ApiError(error, 400)
    item = state.get(kind) if isinstance(state.get(kind), dict) else {}
    field = "hash" if kind == "rotation" else "key"
    value = str(item.get(field) or "").strip()
    if not item.get("on") or not value:
        labels = {
            "anyip": "AnyIP is switched off for this VA.",
            "diddy": "DiddySMS is switched off for this VA.",
            "anymessage": "AnyMessage is switched off for this VA.",
            "rotation": "Change-IP is switched off for this VA.",
        }
        raise ApiError(labels.get(kind, "This key is switched off."), 400)
    return value


_last_refresh = 0.0
_last_usage = 0.0


def refresh_usage() -> None:
    global _usage, _last_usage
    if not _login():
        return
    if time.time() - _last_usage < 15:
        return
    _last_usage = time.time()
    try:
        status, raw = call(f"{base_url()}/api/kiss/usage", headers=_headers(), timeout=20)
    except ApiError:
        return
    data = _json_body(raw)
    usage = data.get("usage") if isinstance(data, dict) else None
    if status >= 400 or not isinstance(usage, dict):
        return
    with _lock:
        _usage = usage


def refresh_if_stale() -> None:
    global _last_refresh
    if time.time() - _last_refresh < 2:
        return
    refresh()
    _last_refresh = time.time()


def log(kind: str, action: str, detail: dict | None = None) -> None:
    if not _login():
        return
    try:
        call(
            f"{base_url()}/api/kiss/log",
            method="POST",
            headers=_headers(),
            body={"kind": kind, "action": action, "detail": detail or {}},
            timeout=12,
        )
    except ApiError:
        return


def log_once(token: str, kind: str, action: str, detail: dict | None = None) -> None:
    if not token or token in _seen:
        return
    _seen.add(token)
    log(kind, action, detail)


def sync_desk(snapshot: dict) -> None:
    if not _login():
        return
    try:
        call(
            f"{base_url()}/api/kiss/desk",
            method="POST",
            headers=_headers(),
            body={"snapshot": snapshot},
            timeout=15,
        )
    except ApiError:
        return


def start_watch() -> None:
    global _watch_started
    if _watch_started:
        return
    _watch_started = True

    def loop() -> None:
        while True:
            try:
                refresh()
            except Exception:
                pass
            time.sleep(2)

    threading.Thread(target=loop, name="kiss-watch", daemon=True).start()
