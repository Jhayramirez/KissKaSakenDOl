"""Small JSON HTTP helper."""

from __future__ import annotations

import json
from urllib import error, request

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def call(
    url: str,
    *,
    method: str = "GET",
    headers: dict | None = None,
    body: dict | None = None,
    timeout: float = 30,
) -> tuple[int, str]:
    data = None
    req_headers = {"Accept": "application/json", "User-Agent": BROWSER_UA}
    if headers:
        req_headers.update(headers)
    if body is not None:
        data = json.dumps(body).encode()
        req_headers["Content-Type"] = "application/json"
    req = request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with request.urlopen(req, timeout=timeout) as response:
            return response.status, response.read().decode()
    except error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")
    except error.URLError as exc:
        raise ApiError(f"Could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise ApiError(f"Timed out waiting for {url}") from exc


def parse_json(raw: str) -> dict | list | None:
    try:
        return json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return None


def error_message(status: int, raw: str) -> str:
    data = parse_json(raw)
    if isinstance(data, dict):
        violations = data.get("violations")
        if isinstance(violations, list) and violations:
            parts = []
            for item in violations:
                if not isinstance(item, dict):
                    continue
                path = item.get("propertyPath") or "field"
                message = item.get("message") or "invalid"
                parts.append(f"{path}: {message}")
            if parts:
                return "; ".join(parts)
        detail = data.get("detail")
        if isinstance(detail, dict):
            err = detail.get("error") if isinstance(detail.get("error"), dict) else {}
            message = err.get("message") or detail.get("message")
            if message:
                return str(message)
        if isinstance(detail, str) and detail.strip():
            return detail.strip()
        for key in ("title", "message", "error"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    text = (raw or "").strip()
    if text:
        return text[:500]
    return f"Request failed ({status})"
