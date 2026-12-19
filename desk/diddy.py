"""DiddySMS number rental and code polling."""

from __future__ import annotations

from urllib.parse import urlencode

from desk import remote
from desk.net import ApiError, call, error_message, parse_json

BASE = "https://api.diddysms.com/v1"


def _key(override: str | None = None) -> str:
    if override is not None and str(override).strip():
        return str(override).strip()
    return remote.secret("diddy")


def _headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _checked(path: str, *, method: str = "GET", body: dict | None = None, timeout: float = 30, key: str | None = None):
    status, raw = call(
        f"{BASE}{path}",
        method=method,
        headers=_headers(_key(key)),
        body=body,
        timeout=timeout,
    )
    data = parse_json(raw)
    if status >= 400:
        raise ApiError(error_message(status, raw), status)
    if data is None:
        raise ApiError("DiddySMS returned a response that was not JSON.", 502)
    return data


def check_key(api_key: str | None = None) -> dict:
    data = _checked("/balance", timeout=20, key=api_key)
    balance = None
    if isinstance(data, dict):
        balance = data.get("balance", data.get("amount"))
    if balance is None and isinstance(data, dict):
        return {"ok": True, "detail": "DiddySMS answered."}
    return {"ok": True, "detail": f"DiddySMS answered. Balance ${balance}."}


def services(search: str = "") -> dict:
    params = {"per_page": 100, "page": 1}
    if search.strip():
        params["search"] = search.strip()
    data = _checked(f"/services?{urlencode(params)}", timeout=30)
    rows = data.get("services") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ApiError("Service list was not available.", 502)
    return {"services": rows, "pagination": data.get("pagination") if isinstance(data, dict) else None}


def create_order(service: str) -> dict:
    name = (service or "").strip()
    if not name:
        raise ApiError("Pick a service.", 400)
    data = _checked("/orders", method="POST", body={"service": name}, timeout=60)
    order = data.get("order") if isinstance(data, dict) else None
    if not isinstance(order, dict):
        raise ApiError("DiddySMS did not return an order.", 502)
    return order


def get_order(order_id: str) -> dict:
    data = _checked(f"/orders/{order_id}", timeout=30)
    order = data.get("order") if isinstance(data, dict) else None
    if not isinstance(order, dict):
        raise ApiError("DiddySMS did not return that order.", 502)
    return order


def cancel_order(order_id: str) -> dict:
    status, raw = call(
        f"{BASE}/orders/{order_id}/cancel",
        method="POST",
        headers=_headers(_key()),
        timeout=30,
    )
    if status >= 400:
        message = error_message(status, raw)
        if "code_arrived" in (raw or "") or "code_arrived" in message:
            return get_order(order_id)
        raise ApiError(message, status)
    data = parse_json(raw)
    if isinstance(data, dict) and isinstance(data.get("order"), dict):
        return data["order"]
    return get_order(order_id)
