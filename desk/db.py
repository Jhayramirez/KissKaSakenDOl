"""Desks and sessions. Everything for one piece of work lives in data/db.json."""

from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime

from desk.accounts import formal_date
from desk.config import DATA, load_config, load_last
from desk.net import ApiError

PATH = DATA / "db.json"
_lock = threading.Lock()


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(when: datetime | None = None) -> str:
    return (when or _now()).isoformat(timespec="seconds")


def _today() -> str:
    now = _now()
    return f"{now.year:04d}-{now.month:02d}-{now.day:02d}"


def _parse_date(value: str) -> str:
    text = (value or "").strip() or _today()
    try:
        when = datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise ApiError("Use a date like 2026-11-24.", 400) from exc
    return when.strftime("%Y-%m-%d")


def when_of(date_text: str) -> datetime:
    day = datetime.strptime(_parse_date(date_text), "%Y-%m-%d")
    return day.replace(tzinfo=_now().tzinfo)


def _blank() -> dict:
    return {"active_desk_id": "", "active_session_id": "", "desks": []}


def _read() -> dict:
    DATA.mkdir(exist_ok=True)
    if not PATH.exists():
        return _blank()
    try:
        stored = json.loads(PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return _blank()
    if not isinstance(stored, dict) or not isinstance(stored.get("desks"), list):
        return _blank()
    stored.setdefault("active_desk_id", "")
    stored.setdefault("active_session_id", "")
    return stored


def _write(store: dict) -> None:
    DATA.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(store, indent=2) + "\n")


def _desk(store: dict, desk_id: str) -> dict | None:
    return next((item for item in store["desks"] if item.get("id") == desk_id), None)


def _session(desk: dict, session_id: str) -> dict | None:
    return next((item for item in desk.get("sessions") or [] if item.get("id") == session_id), None)


def _active(store: dict) -> tuple[dict | None, dict | None]:
    desk = _desk(store, store.get("active_desk_id") or "")
    if not desk:
        return None, None
    return desk, _session(desk, store.get("active_session_id") or "")


def require_active() -> tuple[dict, dict]:
    with _lock:
        store = _read()
        desk, session = _active(store)
    if not desk:
        raise ApiError("Create a desk for the date first.", 400)
    if not session:
        raise ApiError("Create a session in this desk first.", 400)
    return desk, session


def active_proxy() -> dict | None:
    _desk_row, session = require_pair()
    if not session:
        return None
    proxy = session.get("proxy")
    return proxy if isinstance(proxy, dict) else None


def require_pair() -> tuple[dict | None, dict | None]:
    with _lock:
        return _active(_read())


def _phone(order: dict | None) -> str:
    if not isinstance(order, dict):
        return ""
    digits = "".join(ch for ch in str(order.get("phone_number") or "") if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    if len(digits) == 10:
        return f"+1{digits}"
    raw = str(order.get("phone_number") or "")
    return "".join(ch for ch in raw if ch.isdigit() or ch == "+")


def _cell(value) -> str:
    return str(value or "").replace("\t", " ").replace("\n", " ").replace("\r", " ")


def sheet_row(desk: dict, session: dict) -> str:
    return "\t".join(
        [
            _cell(formal_date(when_of(desk["date"]))),
            _cell(session.get("username")),
            _cell(session.get("password")),
            _cell(_phone(session.get("sms"))),
            _cell(session.get("mail").get("email") if isinstance(session.get("mail"), dict) else ""),
            _cell(session.get("connection")),
        ]
    )


def _users(store: dict, va_name: str) -> list:
    wanted = (va_name or "").strip().casefold()
    found = []
    seen = set()
    for desk in reversed(store["desks"]):
        for session in reversed(desk.get("sessions") or []):
            if wanted and str(session.get("va_name") or "").strip().casefold() != wanted:
                continue
            username = str(session.get("username") or "").strip()
            if not username or username.casefold() in seen:
                continue
            seen.add(username.casefold())
            found.append({"username": username, "password": session.get("password") or ""})
    return found


def _clock(value: str) -> str:
    try:
        when = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return ""
    return when.strftime("%H:%M")


def _summary(desk: dict, session: dict, index: int) -> dict:
    return {
        "id": session["id"],
        "index": index,
        "time": _clock(str(session.get("created_at") or "")),
        "username": str(session.get("username") or "").strip(),
        "password": session.get("password") or "",
        "req": str(session.get("req") or "").strip(),
        "sms": _phone(session.get("sms")),
        "connection": session.get("connection") or "",
        "opened": bool(session.get("opened_at")),
    }


def snapshot() -> dict:
    with _lock:
        store = _read()
    desks = []
    for desk in store.get("desks") or []:
        sessions = []
        for session in desk.get("sessions") or []:
            proxy = session.get("proxy") if isinstance(session.get("proxy"), dict) else {}
            mail = session.get("mail") if isinstance(session.get("mail"), dict) else {}
            sessions.append(
                {
                    "username": session.get("username") or "",
                    "password": session.get("password") or "",
                    "req": session.get("req") or "",
                    "sms": _phone(session.get("sms")),
                    "mail": mail.get("email") or "",
                    "connection": session.get("connection") or "",
                    "proxy_line": proxy.get("line") or "",
                    "opened": bool(session.get("opened_at")),
                }
            )
        desks.append({"date": desk.get("date") or "", "sessions": sessions})
    return {"desks": desks}


def public() -> dict:
    with _lock:
        store = _read()
    va_name = str(load_config().get("va_name") or "")
    desks = []
    for desk in reversed(store["desks"]):
        sessions = desk.get("sessions") or []
        desks.append(
            {
                "id": desk["id"],
                "date": desk["date"],
                "label": formal_date(when_of(desk["date"])),
                "sessions": [_summary(desk, session, index) for index, session in enumerate(sessions, start=1)],
            }
        )
    desk, session = _active(store)
    current = None
    if desk and session:
        current = {
            "id": session["id"],
            "desk_id": desk["id"],
            "date": desk["date"],
            "date_label": formal_date(when_of(desk["date"])),
            "username": session.get("username") or "",
            "password": session.get("password") or "",
            "req": session.get("req") or "",
            "connection": session.get("connection") or "",
            "proxy": session.get("proxy"),
            "geo": session.get("geo"),
            "sms": session.get("sms"),
            "mail": session.get("mail"),
            "linken": session.get("linken"),
            "opened_at": session.get("opened_at") or "",
            "sheet": sheet_row(desk, session) if session.get("opened_at") else "",
        }
    return {
        "active_desk_id": store.get("active_desk_id") or "",
        "active_session_id": store.get("active_session_id") or "",
        "desks": desks,
        "session": current,
        "users": _users(store, va_name),
    }


def create_desk(date_value: str) -> dict:
    day = _parse_date(date_value)
    with _lock:
        store = _read()
        existing = next((item for item in store["desks"] if item.get("date") == day), None)
        if existing:
            store["active_desk_id"] = existing["id"]
            store["active_session_id"] = ""
            if existing.get("sessions"):
                store["active_session_id"] = existing["sessions"][-1]["id"]
            _write(store)
            created = False
        else:
            desk = {"id": secrets.token_hex(4), "date": day, "created_at": _iso(), "sessions": []}
            store["desks"].append(desk)
            store["active_desk_id"] = desk["id"]
            store["active_session_id"] = ""
            _write(store)
            created = True
    view = public()
    view["created"] = created
    return view


def select_desk(desk_id: str) -> dict:
    with _lock:
        store = _read()
        desk = _desk(store, desk_id)
        if not desk:
            raise ApiError("That desk is not on this Mac.", 404)
        store["active_desk_id"] = desk["id"]
        sessions = desk.get("sessions") or []
        store["active_session_id"] = sessions[-1]["id"] if sessions else ""
        _write(store)
    return public()


def create_session() -> dict:
    with _lock:
        store = _read()
        desk, _session_row = _active(store)
        if not desk:
            raise ApiError("Create a desk for the date first.", 400)
        session = {
            "id": secrets.token_hex(4),
            "created_at": _iso(),
            "opened_at": "",
            "va_name": str(load_config().get("va_name") or "").strip(),
            "username": "",
            "password": "",
            "req": "",
            "connection": "",
            "proxy": None,
            "geo": None,
            "sms": None,
            "mail": None,
            "linken": None,
        }
        desk.setdefault("sessions", []).append(session)
        store["active_desk_id"] = desk["id"]
        store["active_session_id"] = session["id"]
        _write(store)
    return public()


def _needs_proxy(session: dict | None) -> bool:
    proxy = session.get("proxy") if session else None
    return not isinstance(proxy, dict) or not proxy.get("username")


def _saved_proxy() -> dict | None:
    proxy = load_last()
    if isinstance(proxy, dict) and proxy.get("username"):
        return proxy
    return None


def autofill_proxy() -> None:
    """Put the generated ISP proxy on the active session when it has none."""
    proxy = _saved_proxy()
    if not proxy:
        return
    with _lock:
        store = _read()
        _desk_row, session = _active(store)
        if not session or not _needs_proxy(session):
            return
        session["proxy"] = proxy
        _write(store)


def select_session(session_id: str) -> dict:
    with _lock:
        store = _read()
        chosen = None
        for desk in store["desks"]:
            found = _session(desk, session_id)
            if found:
                store["active_desk_id"] = desk["id"]
                store["active_session_id"] = session_id
                chosen = found
                break
        else:
            raise ApiError("That session is not on this Mac.", 404)
        if chosen and _needs_proxy(chosen):
            proxy = _saved_proxy()
            if proxy:
                chosen["proxy"] = proxy
        _write(store)
    return public()


def delete_session(session_id: str) -> dict:
    session_id = (session_id or "").strip()
    with _lock:
        store = _read()
        for desk in store["desks"]:
            sessions = desk.get("sessions") or []
            match = next((index for index, item in enumerate(sessions) if item.get("id") == session_id), None)
            if match is None:
                continue
            sessions.pop(match)
            desk["sessions"] = sessions
            if store.get("active_session_id") == session_id:
                store["active_desk_id"] = desk["id"]
                if match < len(sessions):
                    store["active_session_id"] = sessions[match]["id"]
                elif sessions:
                    store["active_session_id"] = sessions[-1]["id"]
                else:
                    store["active_session_id"] = ""
            _write(store)
            break
        else:
            raise ApiError("That session is not on this Mac.", 404)
    return public()


def _mutate(updater) -> dict:
    with _lock:
        store = _read()
        desk, session = _active(store)
        if not desk or not session:
            raise ApiError("Create a session in this desk first.", 400)
        updater(desk, session)
        _write(store)
    return public()


def patch_session(fields: dict) -> dict:
    def update(_desk, session: dict) -> None:
        for key in ("username", "password", "connection", "req"):
            if key in fields:
                session[key] = str(fields.get(key) or "")
        session["va_name"] = str(load_config().get("va_name") or "").strip()

    return _mutate(update)


def save_proxy(proxy: dict) -> dict:
    def update(_desk, session: dict) -> None:
        session["proxy"] = proxy

    return _mutate(update)


def save_geo(geo: dict) -> dict:
    def update(_desk, session: dict) -> None:
        session["geo"] = geo

    return _mutate(update)


def save_sms(order: dict) -> dict:
    order_id = str((order or {}).get("id") or "")
    with _lock:
        store = _read()
        target = None
        for desk in store["desks"]:
            for session in desk.get("sessions") or []:
                current = session.get("sms") if isinstance(session.get("sms"), dict) else {}
                if order_id and str(current.get("id") or "") == order_id:
                    target = session
                    break
            if target:
                break
        if target is None:
            _desk_row, session = _active(store)
            current = session.get("sms") if session and isinstance(session.get("sms"), dict) else {}
            if session is not None and (not current.get("id") or str(current.get("id")) == order_id):
                target = session
        if target is not None:
            target["sms"] = order
            _write(store)
    return public()


def save_mail(mail: dict) -> dict:
    order_id = str((mail or {}).get("id") or "")
    with _lock:
        store = _read()
        target = None
        for desk in store["desks"]:
            for session in desk.get("sessions") or []:
                current = session.get("mail") if isinstance(session.get("mail"), dict) else {}
                if order_id and str(current.get("id") or "") == order_id:
                    target = session
                    break
            if target:
                break
        if target is None:
            _desk_row, session = _active(store)
            current = session.get("mail") if session and isinstance(session.get("mail"), dict) else {}
            if session is not None and (not current.get("id") or str(current.get("id")) == order_id):
                target = session
        if target is not None:
            current = target.get("mail") if isinstance(target.get("mail"), dict) else {}
            merged = dict(current)
            merged.update(mail or {})
            if current.get("email") and not str(merged.get("email") or "").strip():
                merged["email"] = current["email"]
            fresh = _confirm_link(merged.get("link"))
            saved = "" if merged.get("status") == "canceled" else _confirm_link(current.get("link"))
            merged["link"] = fresh or saved
            if merged["link"] and merged.get("status") == "waiting":
                merged["status"] = "received"
            target["mail"] = merged
            _write(store)
    return public()


def _confirm_link(url: str) -> str:
    text = str(url or "").strip()
    low = text.casefold()
    if "/accounts/confirm_email" not in low or "notmyaccount" in low:
        return ""
    path = low.split("?", 1)[0].split("#", 1)[0]
    if path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".css")):
        return ""
    if "sc-cdn.net" in low:
        return ""
    return text


def find_mail(order_id: str) -> dict | None:
    order_id = str(order_id or "")
    if not order_id:
        return None
    with _lock:
        store = _read()
    for desk in store["desks"]:
        for session in desk.get("sessions") or []:
            mail = session.get("mail")
            if isinstance(mail, dict) and str(mail.get("id") or "") == order_id:
                return dict(mail)
    return None


def mark_opened(profile: dict, opened: dict) -> dict:
    def update(desk: dict, session: dict) -> None:
        session["username"] = profile["username"]
        session["password"] = profile["password"]
        session["req"] = profile.get("req") or ""
        session["connection"] = ":".join(
            [
                profile["connection"]["host"],
                str(profile["connection"]["port"]),
                profile["connection"]["login"],
                profile["connection"]["password"],
            ]
        )
        session["va_name"] = profile["va_name"]
        session["opened_at"] = _iso()
        session["linken"] = {
            "name": opened.get("name") or profile["name"],
            "uuid": opened.get("uuid") or "",
            "debug_port": opened.get("debug_port"),
            "description": profile["description"],
        }

    return _mutate(update)
