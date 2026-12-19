"""Linken Sphere local API. The app must be open on this machine."""

from __future__ import annotations

import socket

from desk.net import ApiError, call, error_message, parse_json


def _base(port: int) -> str:
    return f"http://127.0.0.1:{int(port)}"


def _port(value) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError("Port must be a number.", 400) from exc
    if not 1 <= port <= 65535:
        raise ApiError("Port must be between 1 and 65535.", 400)
    return port


def check(port_value) -> dict:
    port = _port(port_value)
    sock = socket.socket()
    sock.settimeout(2)
    try:
        sock.connect(("127.0.0.1", port))
    except OSError as exc:
        raise ApiError(
            f"Nothing is listening on {port}. Open Linken Sphere and set this API port.",
            502,
        ) from exc
    finally:
        sock.close()
    status, raw = call(f"{_base(port)}/sessions", timeout=4)
    if status >= 500:
        raise ApiError(error_message(status, raw) or f"Linken Sphere returned {status}.", status)
    return {"ok": True, "detail": f"Linken Sphere answered on port {port}."}


def _post(port: int, path: str, body: dict | None, timeout: float) -> dict | list:
    try:
        status, raw = call(f"{_base(port)}{path}", method="POST", body=body, timeout=timeout)
    except ApiError as exc:
        if "refused" in str(exc).lower() or "timed out" in str(exc).lower():
            raise ApiError(
                f"Nothing is listening on {port}. Open Linken Sphere and set this API port.",
                502,
            ) from exc
        raise
    data = parse_json(raw)
    if status >= 400:
        raise ApiError(error_message(status, raw), status)
    if isinstance(data, (dict, list)):
        return data
    if status < 300:
        return {"ok": True, "body": (raw or "").strip()}
    raise ApiError("Linken Sphere returned a response that was not JSON.", 502)


def _get(port: int, path: str, timeout: float = 20):
    try:
        status, raw = call(f"{_base(port)}{path}", timeout=timeout)
    except ApiError as exc:
        if "refused" in str(exc).lower() or "timed out" in str(exc).lower():
            raise ApiError(
                f"Nothing is listening on {port}. Open Linken Sphere and set this API port.",
                502,
            ) from exc
        raise
    data = parse_json(raw)
    if status >= 400:
        raise ApiError(error_message(status, raw) or f"Linken Sphere returned {status}.", status)
    return data


def snapchat_desktop(port_value) -> dict:
    """Make the desktop named SNAPCHAT the active one and return it."""
    port = _port(port_value)
    desktops = _get(port, "/desktops")
    if not isinstance(desktops, list):
        raise ApiError("Linken Sphere did not return desktops.", 502)
    named = [item for item in desktops if str(item.get("name") or "").strip().lower() == "snapchat"]
    if not named:
        raise ApiError("No desktop named SNAPCHAT is on this Linken account.", 404)
    desktop = named[0]
    for item in named:
        if str(item.get("team_name") or "").strip().lower() == "snapchat":
            desktop = item
            break
    if not desktop.get("is_active"):
        _post(port, "/desktops", {"uuid": desktop["uuid"]}, 20)
        desktop = dict(desktop)
        desktop["is_active"] = True
    return desktop


def snapchat_sessions(port_value) -> dict:
    port = _port(port_value)
    desktop = snapchat_desktop(port)
    sessions = _get(port, "/sessions", 30)
    if not isinstance(sessions, list):
        raise ApiError("Linken Sphere did not return sessions.", 502)
    profiles = []
    for item in sessions:
        if not isinstance(item, dict) or not item.get("uuid"):
            continue
        profiles.append(
            {
                "uuid": item["uuid"],
                "name": str(item.get("name") or "Untitled"),
                "status": str(item.get("status") or "stopped"),
            }
        )
    return {"desktop": desktop.get("name") or "SNAPCHAT", "profiles": profiles}


def start_session(port_value, uuid: str) -> dict:
    port = _port(port_value)
    snapchat_desktop(port)
    uuid = str(uuid or "").strip()
    if not uuid:
        raise ApiError("Choose a profile.", 400)
    try:
        started = _post(port, "/sessions/start", {"uuid": uuid}, 120)
    except ApiError as exc:
        if "already running" in str(exc).lower():
            return {"uuid": uuid, "status": "running"}
        raise
    debug_port = started.get("debug_port") if isinstance(started, dict) else None
    return {"uuid": uuid, "status": "running", "debug_port": debug_port}


def open_session(port_value, profile: dict) -> dict:
    port = _port(port_value)
    name = profile.get("name")
    description = profile.get("description")
    connection = profile.get("connection") or {}
    if not name or not description or not connection.get("host"):
        raise ApiError("Enter the VA name, username, password, and MarsProxy line.", 400)
    created = _post(port, "/sessions/create_quick", {}, 30)
    if isinstance(created, list):
        created = created[0] if created else {}
    if not isinstance(created, dict) or not created.get("uuid"):
        raise ApiError("Linken Sphere did not return a session.", 502)
    uuid = created["uuid"]
    _post(port, "/sessions/set_name", {"uuid": uuid, "name": name}, 30)
    _post(port, "/sessions/set_description", {"uuid": uuid, "description": description}, 30)
    _post(
        port,
        "/sessions/connection",
        {
            "uuid": uuid,
            "type": "http",
            "ip": connection["host"],
            "port": int(connection["port"]),
            "login": connection["login"],
            "password": connection["password"],
        },
        30,
    )
    started = _post(port, "/sessions/start", {"uuid": uuid}, 120)
    debug_port = started.get("debug_port") if isinstance(started, dict) else None
    return {"name": name, "uuid": uuid, "debug_port": debug_port}
