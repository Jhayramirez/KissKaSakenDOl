"""AnyIP mobile profiles, ISP lists, and change-IP calls."""

from __future__ import annotations

import secrets
import shutil
import subprocess
from urllib.parse import quote

import segno

from desk.net import ApiError, call, error_message, parse_json
from desk import remote

BASE = "https://dashboard.anyip.io"
HOST = "portal.anyip.io"
PORT = 1080
COUNTRY = "US"
ASN = 21928
ISP_NAME = "T-MOBILE USA, INC."
MOBILE_MARKERS = (
    "mobile",
    "wireless",
    "cellular",
    "t-mobile",
    "verizon",
    "at&t",
    "boost",
    "sprint",
    "cricket",
    "metropcs",
)


def _headers(api_key: str) -> dict:
    return {"api-key": api_key}


def _require_key() -> str:
    return remote.secret("anyip")


def _checked(url: str, *, method: str = "GET", body: dict | None = None, timeout: float = 30):
    status, raw = call(url, method=method, headers=_headers(_require_key()), body=body, timeout=timeout)
    if status >= 400:
        raise ApiError(error_message(status, raw), status)
    data = parse_json(raw)
    if data is None:
        raise ApiError("AnyIP returned a response that was not JSON.", 502)
    return data


def check_key(api_key: str | None = None) -> dict:
    key = (api_key or _require_key()).strip()
    status, raw = call(f"{BASE}/api/users/me", headers={"api-key": key}, timeout=20)
    if status >= 400:
        raise ApiError(error_message(status, raw), status)
    data = parse_json(raw)
    team = data.get("default_team") if isinstance(data, dict) else None
    name = team.get("name") if isinstance(team, dict) else "AnyIP"
    return {"ok": True, "detail": f"AnyIP answered. Team: {name}."}


def countries() -> list[dict]:
    status, raw = call(f"{BASE}/api/data/country", timeout=20)
    if status >= 400:
        raise ApiError(error_message(status, raw), status)
    data = parse_json(raw)
    if not isinstance(data, list):
        raise ApiError("Country list was not available.", 502)
    return [{"code": item.get("value"), "name": item.get("name")} for item in data if item.get("value")]


def isps(country: str) -> list[dict]:
    code = (country or "US").strip().upper()
    if len(code) != 2:
        raise ApiError("Country must be a 2-letter code.", 400)
    status, raw = call(f"{BASE}/api/data/asn/{code}", timeout=20)
    if status >= 400:
        raise ApiError(error_message(status, raw), status)
    data = parse_json(raw)
    if not isinstance(data, list):
        raise ApiError("ISP list was not available.", 502)
    rows = []
    for item in data:
        name = str(item.get("name") or "").strip()
        asn = item.get("value")
        if not name or asn is None:
            continue
        lowered = name.lower()
        rows.append({"name": name, "asn": int(asn), "mobile": any(word in lowered for word in MOBILE_MARKERS)})
    rows.sort(key=lambda row: (not row["mobile"], row["name"].lower()))
    return rows


def _team_and_account() -> tuple[str, dict]:
    me = _checked(f"{BASE}/api/users/me")
    team = me.get("default_team") if isinstance(me, dict) else None
    team_id = team.get("id") if isinstance(team, dict) else None
    if not team_id:
        raise ApiError("AnyIP did not return a team.", 502)
    remote.refresh_if_stale()
    wanted = str(remote.public().get("anyip_account_id") or "").strip()
    if not wanted:
        raise ApiError("This VA has no AnyIP proxy user yet.", 400)
    listing = _checked(f"{BASE}/api/v1/teams/{team_id}/proxy_accounts?itemsPerPage=100")
    accounts = listing.get("data") if isinstance(listing, dict) else None
    if not isinstance(accounts, list) or not accounts:
        raise ApiError("No proxy user on this AnyIP account.", 404)
    account = next((item for item in accounts if str(item.get("id") or "") == wanted), None)
    if not isinstance(account, dict):
        raise ApiError("The AnyIP proxy user for this VA was not found.", 404)
    if not account.get("username") or not account.get("password") or not account.get("id"):
        raise ApiError("The proxy user is missing a username or password.", 502)
    return team_id, account


def rotation_url(account_id: str, session_name: str) -> str | None:
    try:
        token = remote.secret("rotation")
    except ApiError:
        return None
    if not token:
        return None
    return f"{BASE}/api/proxy_accounts/{account_id}/invalidate/{token}/session/{session_name}"


def _shadowrocket(username: str, password: str, label: str) -> str:
    # HTTP is a normal URL. Percent-encode the credentials so commas in the
    # AnyIP username do not break Shadowrocket's parser.
    return f"http://{quote(username, safe='')}:{quote(password, safe='')}@{HOST}:{PORT}#{quote(label)}"


def _qr_svg(text: str) -> str:
    qr = segno.make(text, error="m")
    return qr.svg_inline(scale=4, dark="#141612", light="#f6f3ea", omitsize=True)


def build_proxy_view(record: dict) -> dict:
    username = record["username"]
    password = record["password"]
    label = record.get("profile_name") or record.get("label") or "proxy"
    rocket = _shadowrocket(username, password, label)
    line = f"{HOST}:{PORT}:{username}:{password}"
    return {
        "profile_id": record.get("profile_id"),
        "profile_name": record.get("profile_name"),
        "proxy_account_id": record.get("proxy_account_id"),
        "label": label,
        "session_name": record["session_name"],
        "country": record.get("country"),
        "asn": record.get("asn"),
        "isp_name": record.get("isp_name"),
        "host": HOST,
        "port": PORT,
        "username": username,
        "password": password,
        "line": line,
        "shadowrocket": rocket,
        "qr_svg": _qr_svg(rocket),
        "rotation_url": record.get("rotation_url"),
        "rotation_ready": bool(record.get("rotation_url")),
    }


def _record(account: dict, session_name: str, profile_id: str | None, profile_name: str) -> dict:
    username = (
        f"user_{account['username']},type_mobile,country_{COUNTRY},"
        f"asn_{ASN},sesstime_10080,session_{session_name}"
    )
    return {
        "profile_id": profile_id,
        "profile_name": profile_name,
        "label": f"{COUNTRY} {ISP_NAME}",
        "session_name": session_name,
        "country": COUNTRY,
        "asn": ASN,
        "isp_name": ISP_NAME,
        "proxy_account_id": account["id"],
        "username": username,
        "password": account["password"],
        "rotation_url": rotation_url(account["id"], session_name),
    }


def generate(va_name: str = "", username: str = "", req: str = "") -> dict:
    team_id, account = _team_and_account()
    session_name = secrets.token_hex(4)
    va = (va_name or "").strip() or "tmobile"
    profile_name = f"{va}-{session_name}"
    notes = "\n".join(
        part
        for part in (
            f"VA: {va}" if va else "",
            f"Username: {username.strip()}" if username.strip() else "",
            f"REQ: {req.strip()}" if req.strip() else "",
        )
        if part
    )
    body = {
        "name": profile_name,
        "notes": notes[:1000],
        "proxy_type": "mobile",
        "auth_method": "usernamePassword",
        "proxy_protocol": "http",
        "proxy_account_id": account["id"],
        "location": {"country_code": COUNTRY, "asn": ASN},
        "session": {"type": "sticky", "duration": 10080},
    }
    created = _checked(f"{BASE}/api/v1/teams/{team_id}/proxy_profiles", method="POST", body=body, timeout=45)
    profile_id = created.get("id") if isinstance(created, dict) else None
    return build_proxy_view(_record(account, session_name, profile_id, profile_name))


def new_session(record: dict) -> dict:
    if not record.get("username") or not record.get("password"):
        raise ApiError("Generate a proxy first.", 400)
    team_id, account = _team_and_account()
    current_id = str(record.get("proxy_account_id") or "")
    if current_id and current_id != str(account.get("id") or ""):
        listing = _checked(f"{BASE}/api/v1/teams/{team_id}/proxy_accounts?itemsPerPage=100")
        accounts = listing.get("data") if isinstance(listing, dict) else []
        kept = next((item for item in accounts if str(item.get("id") or "") == current_id), None)
        if isinstance(kept, dict) and kept.get("username") and kept.get("password"):
            account = kept
    session_name = secrets.token_hex(4)
    updated = _record(account, session_name, record.get("profile_id"), record.get("profile_name") or f"tmobile-{session_name}")
    return build_proxy_view(updated)


def check_exit(record: dict) -> dict:
    username = record.get("username")
    password = record.get("password")
    if not username or not password:
        raise ApiError("Generate a proxy first.", 400)
    curl = shutil.which("curl")
    if not curl:
        raise ApiError("curl is needed to check the exit IP.", 500)
    proxy = f"http://{quote(username, safe=',')}:{quote(password, safe='')}@{HOST}:{PORT}"
    try:
        completed = subprocess.run(
            [
                curl,
                "-sS",
                "--max-time",
                "45",
                "-x",
                proxy,
                "http://ip-api.com/json?fields=status,message,query,country,regionName,city,timezone,isp",
            ],
            capture_output=True,
            text=True,
            timeout=50,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ApiError("The proxy check timed out.", 504) from exc
    data = parse_json(completed.stdout or "")
    if not isinstance(data, dict) or data.get("status") != "success":
        detail = ""
        if isinstance(data, dict):
            detail = data.get("message") or ""
        if not detail:
            detail = (completed.stderr or completed.stdout or "Proxy check failed.").strip()
        raise ApiError(detail[:400], 502)
    return {
        "ip": data.get("query") or "",
        "country": data.get("country") or "",
        "region": data.get("regionName") or "",
        "city": data.get("city") or "",
        "timezone": data.get("timezone") or "",
        "isp": data.get("isp") or "",
    }


def rotate(rotation_url: str) -> dict:
    if not rotation_url or "invalidate/" not in rotation_url:
        raise ApiError("Save the change-IP hash in Connections first.", 400)
    status, raw = call(rotation_url, timeout=30)
    text = (raw or "").strip()
    return {"status": status, "body": text[:4000] or f"HTTP {status}"}


def normalize_hash(value: str) -> str:
    text = (value or "").strip()
    if "invalidate/" in text:
        text = text.split("invalidate/", 1)[1].split("/", 1)[0].strip()
    return text
