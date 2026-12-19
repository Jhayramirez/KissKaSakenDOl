"""Alive / not marks for Snapchat desktop profiles. Stored only on this machine."""

from __future__ import annotations

import json
import threading

from desk.config import DATA
from desk.linken import snapchat_sessions, start_session
from desk.net import ApiError

PATH = DATA / "profile_marks.json"
_lock = threading.Lock()


def _read() -> dict:
    if not PATH.exists():
        return {}
    try:
        stored = json.loads(PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(stored, dict):
        return {}
    marks = stored.get("marks")
    if not isinstance(marks, dict):
        return {}
    clean = {}
    for key, value in marks.items():
        if value in {"alive", "no", "reserve"}:
            clean[str(key)] = value
    return clean


def _write(marks: dict) -> None:
    DATA.mkdir(exist_ok=True)
    PATH.write_text(json.dumps({"marks": marks}, indent=2) + "\n")


def listing(port) -> dict:
    board = snapchat_sessions(port)
    with _lock:
        marks = _read()
    profiles = []
    for profile in board["profiles"]:
        row = dict(profile)
        row["mark"] = marks.get(profile["uuid"]) or ""
        profiles.append(row)
    alive = sum(1 for row in profiles if row["mark"] == "alive")
    no = sum(1 for row in profiles if row["mark"] == "no")
    reserve = sum(1 for row in profiles if row["mark"] == "reserve")
    return {
        "desktop": board["desktop"],
        "profiles": profiles,
        "counts": {
            "total": len(profiles),
            "alive": alive,
            "no": no,
            "reserve": reserve,
            "open": sum(1 for row in profiles if row["status"] not in {"", "stopped"}),
        },
    }


def mark(uuid: str, value: str) -> dict:
    uuid = str(uuid or "").strip()
    if not uuid:
        raise ApiError("Choose a profile.", 400)
    value = str(value or "").strip().lower()
    if value not in {"alive", "no", "reserve", ""}:
        raise ApiError("Mark a profile alive, no, or reserve.", 400)
    with _lock:
        marks = _read()
        if value:
            marks[uuid] = value
        else:
            marks.pop(uuid, None)
        _write(marks)
    return {"uuid": uuid, "mark": value}


def open_profile(port, uuid: str) -> dict:
    return start_session(port, uuid)
