"""Offline VA records. Stored in data/accounts.json on this machine."""

from __future__ import annotations

import json
import threading
from datetime import datetime

from desk.config import DATA
from desk.net import ApiError

PATH = DATA / "accounts.json"
NAME_LIMIT = 50
_lock = threading.Lock()


def parse_connection(text: str) -> dict:
    raw = (text or "").strip()
    parts = raw.split(":")
    if len(parts) < 4:
        raise ApiError("Paste the proxy as host:port:username:password.", 400)
    host, port_text, login = parts[0].strip(), parts[1].strip(), parts[2].strip()
    password = ":".join(parts[3:]).strip()
    if not host or not login or not password:
        raise ApiError("Paste the proxy as host:port:username:password.", 400)
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ApiError("The port in the proxy line must be a number.", 400) from exc
    if not 1 <= port <= 65535:
        raise ApiError("The port must be between 1 and 65535.", 400)
    return {
        "protocol": "HTTP",
        "isp": "MARSPROXY",
        "host": host,
        "port": port,
        "login": login,
        "password": password,
    }


def profile_name(va_name: str, username: str) -> str:
    va = (va_name or "").strip()
    user = (username or "").strip()
    if not va or not user:
        raise ApiError("Enter a VA name and a username.", 400)
    name = f"{va} - {user}"
    if len(name) > NAME_LIMIT:
        raise ApiError("Profile name must be 50 characters or fewer. Shorten the VA name or username.", 400)
    return name


def formal_date(when: datetime) -> str:
    return f"{when.day} {when.strftime('%B %Y')}"


def _digits(value: str) -> str:
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    if len(digits) == 10:
        return f"+1{digits}"
    compact = "".join(ch for ch in value if ch.isdigit() or ch == "+")
    return compact


def phone_used(sms: dict | None) -> str:
    if not isinstance(sms, dict):
        return ""
    return _digits(str(sms.get("phone_number") or ""))


def mail_used(mail: dict | None) -> str:
    if not isinstance(mail, dict):
        return ""
    return str(mail.get("email") or "").strip()


def describe(
    va_name: str,
    username: str,
    password: str,
    connection: dict,
    proxy: dict | None,
    created: datetime,
    sms: dict | None = None,
    mail: dict | None = None,
    req: str = "",
) -> str:
    profile = "Not generated"
    if proxy and proxy.get("profile_name"):
        profile = str(proxy["profile_name"])
    lines = []
    if (req or "").strip():
        lines.extend([f"REQ : {req.strip()}", ""])
    lines.extend([
        "Account",
        f"Username: {username.strip()}",
        f"Password: {password}",
        "",
        "Connection",
        "Protocol: HTTP",
        "ISP: MARSPROXY",
        f"Host: {connection['host']}",
        f"Port: {connection['port']}",
        f"Proxy username: {connection['login']}",
        f"Proxy password: {connection['password']}",
        "",
        "AnyIP",
        f"Profile: {profile}",
        "ISP: T-Mobile USA, INC.",
        "Country: United States",
        "",
        "Number",
        f"Phone: {phone_used(sms) or 'Not set'}",
        "",
        "Mail",
        f"Address: {mail_used(mail) or 'Not set'}",
        "",
        "Record",
        f"Date created: {formal_date(created)}",
        f"VA created: {va_name.strip()}",
    ])
    return "\n".join(lines)


def _load() -> dict:
    DATA.mkdir(exist_ok=True)
    if not PATH.exists():
        return {"people": []}
    try:
        stored = json.loads(PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {"people": []}
    if not isinstance(stored, dict) or not isinstance(stored.get("people"), list):
        return {"people": []}
    return stored


def _write(store: dict) -> None:
    DATA.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(store, indent=2) + "\n")


def people() -> list:
    with _lock:
        return _load()["people"]


def _find(store: dict, va_name: str, username: str) -> tuple[dict, dict | None]:
    va_key = va_name.strip().casefold()
    user_key = username.strip().casefold()
    person = next((item for item in store["people"] if str(item.get("va_name", "")).strip().casefold() == va_key), None)
    if person is None:
        person = {"va_name": va_name.strip(), "users": []}
        store["people"].append(person)
    user = next((item for item in person["users"] if str(item.get("username", "")).strip().casefold() == user_key), None)
    return person, user


def created_at(va_name: str, username: str) -> datetime | None:
    with _lock:
        store = _load()
    va_key = (va_name or "").strip().casefold()
    user_key = (username or "").strip().casefold()
    for person in store["people"]:
        if str(person.get("va_name", "")).strip().casefold() != va_key:
            continue
        for user in person.get("users") or []:
            if str(user.get("username", "")).strip().casefold() == user_key:
                try:
                    return datetime.fromisoformat(user["created_at"])
                except (KeyError, TypeError, ValueError):
                    return None
    return None


def save_user(va_name: str, username: str, password: str) -> datetime:
    va = (va_name or "").strip()
    user_name = (username or "").strip()
    if not va or not user_name or not password:
        raise ApiError("Enter a VA name, username, and password.", 400)
    now = datetime.now().astimezone()
    with _lock:
        store = _load()
        person, user = _find(store, va, user_name)
        person["va_name"] = va
        if user is None:
            user = {
                "username": user_name,
                "password": password,
                "created_at": now.isoformat(timespec="seconds"),
            }
            person["users"].append(user)
        else:
            user["username"] = user_name
            user["password"] = password
        _write(store)
        try:
            return datetime.fromisoformat(user["created_at"])
        except (KeyError, TypeError, ValueError):
            return now


def preview(
    body: dict,
    proxy: dict | None,
    created: datetime | None = None,
    sms: dict | None = None,
    mail: dict | None = None,
) -> dict:
    va_name = str(body.get("va_name") or "").strip()
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    pasted = str(body.get("connection") or "")
    name = profile_name(va_name, username) if va_name and username else ""
    problems = []
    if not username.strip():
        problems.append("Enter a username.")
    if not password:
        problems.append("Enter the password.")
    connection = None
    if not pasted.strip():
        problems.append("Paste the MarsProxy line.")
    else:
        try:
            connection = parse_connection(pasted)
        except ApiError as exc:
            problems.append(str(exc))
    if not va_name:
        problems.append("Save the login key in Connections.")
    description = ""
    req = str(body.get("req") or "").strip()
    if username.strip() and password and connection:
        when = created or created_at(va_name, username) or datetime.now().astimezone()
        description = describe(va_name or "Not set", username, password, connection, proxy, when, sms, mail, req)
    return {
        "name": name,
        "description": description,
        "ready": bool(name and password and connection),
        "missing": " ".join(problems),
    }


def prepare(
    body: dict,
    proxy: dict | None,
    created: datetime | None = None,
    sms: dict | None = None,
    mail: dict | None = None,
) -> dict:
    if not str(body.get("va_name") or "").strip():
        raise ApiError("Save the login key in Connections.", 400)
    viewed = preview(body, proxy, created, sms, mail)
    if not viewed["ready"]:
        raise ApiError("Enter the username, password, and MarsProxy line.", 400)
    va_name = str(body.get("va_name") or "").strip()
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    return {
        "name": viewed["name"],
        "description": viewed["description"],
        "connection": parse_connection(str(body.get("connection") or "")),
        "va_name": va_name,
        "username": username,
        "password": password,
        "req": str(body.get("req") or "").strip(),
    }
