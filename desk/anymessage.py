"""AnyMessage iCloud inbox for a Snapchat link."""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import unquote, urlencode

from desk import remote
from desk.net import ApiError, call, parse_json

BASE = "https://api.anymessage.shop"
SITE = "snapchat.com"
DOMAIN = "icloud.com"
_LINK = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_ANCHOR = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.IGNORECASE | re.DOTALL)
_HREF = re.compile(r"""href\s*=\s*(['"])(.*?)\1""", re.IGNORECASE | re.DOTALL)
_CONFIRM_URL = re.compile(
    r"https?://accounts\.snapchat\.com/accounts/confirm_email(?:\?[^\s\"'<>\\]*)?",
    re.IGNORECASE,
)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_ALT = re.compile(r"""alt\s*=\s*(['"])(.*?)\1""", re.IGNORECASE | re.DOTALL)
_IMAGE = re.compile(r"\.(?:png|jpe?g|gif|webp|svg|ico|bmp|css)(?:$|[?#])", re.IGNORECASE)


def _key(override: str | None = None) -> str:
    if override is not None and str(override).strip():
        return str(override).strip()
    return remote.secret("anymessage")


def _reason(value: str) -> str:
    text = (value or "").strip()
    known = {
        "token": "The AnyMessage key was rejected.",
        "no emails": "No iCloud mail is available for Snapchat right now.",
        "no balance": "AnyMessage balance is empty.",
        "site": "Snapchat is not available on AnyMessage.",
        "domain": "iCloud mail is not available for Snapchat right now.",
    }
    return known.get(text.lower(), text or "AnyMessage refused the request.")


def _get(path: str, key: str | None = None) -> dict:
    query = path if "?" in path else path
    status, raw = call(f"{BASE}{query}", timeout=30)
    data = parse_json(raw)
    if not isinstance(data, dict):
        raise ApiError("AnyMessage returned a response that was not JSON.", 502)
    if status >= 400 or data.get("status") == "error":
        value = str(data.get("value") or "")
        if value in {"wait message", "no activation", "activation canceled", "activation already canceled"}:
            return data
        raise ApiError(_reason(value), 502)
    return data


def check_key(api_key: str | None = None) -> dict:
    data = _get(f"/user/balance?{urlencode({'token': _key(api_key)})}")
    balance = data.get("balance")
    if balance is None:
        return {"ok": True, "detail": "AnyMessage answered."}
    return {"ok": True, "detail": f"AnyMessage answered. Balance ${balance}."}


def _unfold(text: str) -> str:
    raw = unescape(text or "")
    raw = raw.replace("=\r\n", "").replace("=\n", "")
    return raw.replace("=3D", "=").replace("&amp;", "&")


def _clean(url: str) -> str:
    return _unfold(url).rstrip(").,;]}>")


def _is_asset(url: str) -> bool:
    low = (url or "").casefold()
    path = low.split("?", 1)[0].split("#", 1)[0]
    if _IMAGE.search(path):
        return True
    return "sc-cdn.net" in low or "/static/" in path or "/images/" in path or "/img/" in path


def usable_link(url: str) -> str:
    """Confirm Email href only. Logo and button images are not the link."""
    raw = _clean(url)
    if not raw:
        return ""
    decoded = unquote(unquote(raw))
    match = _CONFIRM_URL.search(decoded) or _CONFIRM_URL.search(raw)
    if not match:
        return ""
    found = _clean(match.group(0))
    if not found or _is_asset(found) or "notmyaccount" in found.casefold():
        return ""
    return found


def link_from(message: str, value: str = "") -> str:
    unfolded = _unfold(message or "")
    extra = value if isinstance(value, str) else ""
    preferred = []
    hrefs = []
    for blob in (unfolded, unquote(unquote(unfolded)), _unfold(extra), unquote(unquote(_unfold(extra)))):
        if not blob:
            continue
        for attrs, inner in _ANCHOR.findall(blob):
            href = _HREF.search(attrs)
            if not href:
                continue
            label = _SPACE.sub(" ", _TAG.sub(" ", inner)).strip().casefold()
            alt = " ".join(item[1] for item in _ALT.findall(inner)).casefold()
            target = href.group(2)
            if "confirm email" in label or "confirm email" in alt:
                preferred.append(target)
            else:
                hrefs.append(target)
        hrefs.extend(_LINK.findall(blob))
    for item in preferred + hrefs:
        found = usable_link(item)
        if found:
            return found
    return ""


def _preview(message: str) -> str:
    text = _SPACE.sub(" ", _TAG.sub(" ", unescape(message or ""))).strip()
    return text[:180]


def order_mail() -> dict:
    data = _get(f"/email/order?{urlencode({'token': _key(), 'site': SITE, 'domain': DOMAIN})}")
    email = str(data.get("email") or "").strip()
    order_id = str(data.get("id") or "").strip()
    if not email or not order_id:
        raise ApiError("AnyMessage did not return an iCloud address.", 502)
    return {"id": order_id, "email": email, "status": "waiting", "link": "", "preview": ""}


def get_mail(order_id: str) -> dict:
    order_id = (order_id or "").strip()
    if not order_id:
        raise ApiError("That mail order is missing.", 400)
    data = _get(f"/email/getmessage?{urlencode({'token': _key(), 'id': order_id})}")
    value = str(data.get("value") or "")
    if value == "wait message":
        return {"id": order_id, "status": "waiting", "link": "", "preview": ""}
    if value == "no activation":
        return {"id": order_id, "status": "ended", "link": "", "preview": "This iCloud order ended."}
    if value in {"activation canceled", "activation already canceled"}:
        return {"id": order_id, "status": "canceled", "link": "", "preview": ""}
    message = data.get("message") if isinstance(data.get("message"), str) else ""
    if not message and isinstance(data.get("value"), str) and "<" in data["value"]:
        message = data["value"]
    link = link_from(message, value)
    if not link:
        return {"id": order_id, "status": "waiting", "link": "", "preview": _preview(message)}
    return {"id": order_id, "status": "received", "link": link, "preview": ""}


def cancel_mail(order_id: str) -> dict:
    order_id = (order_id or "").strip()
    if not order_id:
        raise ApiError("That mail order is missing.", 400)
    _get(f"/email/cancel?{urlencode({'token': _key(), 'id': order_id})}")
    return {"id": order_id, "status": "canceled", "link": "", "preview": ""}
