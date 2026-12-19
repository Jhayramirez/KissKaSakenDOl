#!/usr/bin/env python3
"""KissKaSakenDOl. Run this file: python3 app.py"""

from __future__ import annotations

import sys
from pathlib import Path


def _frozen_stdlib() -> None:
    """The Windows build ships Python's http and urllib next to the exe payload."""
    if not getattr(sys, "frozen", False):
        return
    bundled = Path(getattr(sys, "_MEIPASS", "")) / "py-stdlib"
    if bundled.is_dir():
        sys.path.insert(0, str(bundled))


_frozen_stdlib()

from desk.config import VERSION  # noqa: E402

print(f"KissKaSakenDOl v{VERSION}", flush=True)

import json  # noqa: E402
import os  # noqa: E402
import threading  # noqa: E402
import webbrowser  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from urllib.parse import parse_qs, urlparse  # noqa: E402

from desk import accounts, anymessage, anyip, db, diddy, linken, profiles, remote  # noqa: E402
from desk.config import load_config, load_last, public_view, save_config, save_last  # noqa: E402
from desk.net import ApiError  # noqa: E402

def _bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


WEB = _bundle_root() / "web"
HOST = "127.0.0.1"
PORT = 8734

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _with_va(body: dict) -> dict:
    data = dict(body)
    remote.refresh_if_stale()
    saved = str(remote.public().get("va_name") or "").strip()
    data["va_name"] = saved
    return data


def settings_view() -> dict:
    remote.refresh_if_stale()
    view = public_view(load_config())
    view.update(remote.public())
    view["kiss_login_hint"] = public_view(load_config()).get("kiss_login_hint") or ""
    if not view.get("va_name"):
        view["va_name"] = ""
    return view


def _sync() -> None:
    remote.sync_desk(db.snapshot())


def present_db(view: dict) -> dict:
    session = view.get("session")
    if isinstance(session, dict) and isinstance(session.get("proxy"), dict):
        session["proxy"] = present_proxy(session["proxy"])
    return view


def _mail_result(mail: dict) -> dict:
    state = present_db(db.save_mail(mail))
    stored = db.find_mail(mail.get("id"))
    if isinstance(stored, dict):
        mail = stored
    return {"mail": mail, "db": state}


def session_proxy() -> dict:
    proxy = db.active_proxy()
    if not proxy or not proxy.get("username"):
        raise ApiError("Generate a proxy on this session first.", 400)
    return proxy


def present_proxy(record: dict | None) -> dict | None:
    if not record or not record.get("username"):
        return None
    account_id = record.get("proxy_account_id")
    session_name = record.get("session_name")
    if account_id and session_name:
        record = dict(record)
        record["rotation_url"] = anyip.rotation_url(account_id, session_name)
    return anyip.build_proxy_view(record)


class DeskHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print("%s %s" % (self.address_string(), fmt % args))

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PUT(self) -> None:
        self._handle()

    def _handle(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = self._body() if self.command in {"POST", "PUT"} else None
            self._route(parsed.path, parse_qs(parsed.query), body)
        except ApiError as exc:
            self._json(exc.status, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 — show unexpected failures in the page
            self._json(500, {"error": str(exc)})

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1_000_000:
            raise ApiError("Request is too large.", 413)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode() or "{}")
        except json.JSONDecodeError as exc:
            raise ApiError("Request was not JSON.", 400) from exc
        if not isinstance(data, dict):
            raise ApiError("Request was not a JSON object.", 400)
        return data

    def _route(self, path: str, query: dict, body: dict | None) -> None:
        if path == "/":
            self._file(WEB / "index.html")
            return
        if path == "/profiles":
            self._file(WEB / "profiles.html")
            return
        if path.startswith("/assets/"):
            rel = path[len("/assets/") :]
            target = (WEB / rel).resolve()
            if not str(target).startswith(str(WEB.resolve())) or not target.is_file():
                self._json(404, {"error": "Not found"})
                return
            self._file(target)
            return
        if path == "/api/settings" and body is None:
            self._json(200, settings_view())
            return
        if path == "/api/settings" and body is not None:
            self._save_settings(body)
            return
        if path == "/api/proxy" and body is None:
            proxy = db.active_proxy()
            self._json(200, {"proxy": present_proxy(proxy) if proxy else None})
            return
        if path == "/api/db" and body is None:
            db.autofill_proxy()
            self._json(200, present_db(db.public()))
            return
        self._json(200, self._api(path, query, body))

    def _api(self, path: str, query: dict, body: dict | None) -> dict:
        if path == "/api/countries":
            return {"countries": anyip.countries()}
        if path == "/api/isps":
            country = (query.get("country") or ["US"])[0]
            return {"isps": anyip.isps(country)}
        if path == "/api/db/desks" and body is not None:
            view = present_db(db.create_desk(str(body.get("date") or "")))
            _sync()
            return view
        if path == "/api/db/desks/select" and body is not None:
            return present_db(db.select_desk(str(body.get("desk_id") or "")))
        if path == "/api/db/sessions" and body is not None:
            view = present_db(db.create_session())
            _sync()
            return view
        if path == "/api/db/sessions/select" and body is not None:
            return present_db(db.select_session(str(body.get("session_id") or "")))
        if path == "/api/db/sessions/delete" and body is not None:
            view = present_db(db.delete_session(str(body.get("session_id") or "")))
            _sync()
            return view
        if path == "/api/session" and body is not None:
            view = present_db(db.patch_session(body))
            _sync()
            return view
        if path == "/api/proxy" and body is not None:
            _desk, session = db.require_pair()
            req = str(body.get("req") or (session or {}).get("req") or "").strip()
            if session is not None and req:
                db.patch_session({"req": req})
            remote.refresh_if_stale()
            view = anyip.generate(
                remote.public().get("va_name") or "",
                str((session or {}).get("username") or body.get("username") or ""),
                req,
            )
            save_last(view)
            state = db.save_proxy(view)
            remote.log("proxy", "generated", {"profile": view.get("profile_name") or "", "req": str((session or {}).get("req") or "")})
            _sync()
            return {"proxy": present_proxy(view), "db": present_db(state)}
        if path == "/api/proxy/check" and body is not None:
            proxy = session_proxy()
            geo = anyip.check_exit(proxy)
            db.save_geo(geo)
            return {"geo": geo}
        if path == "/api/rotate" and body is not None:
            proxy = session_proxy()
            current = present_proxy(proxy) or {}
            link = current.get("rotation_url")
            if link:
                result = anyip.rotate(link)
                remote.log("proxy", "rotated", {"profile": current.get("profile_name") or ""})
                return {"result": result, "proxy": current, "mode": "link", "db": present_db(db.public())}
            updated = anyip.new_session(proxy)
            save_last(updated)
            state = db.save_proxy(updated)
            remote.log("proxy", "rotated", {"profile": updated.get("profile_name") or ""})
            _sync()
            return {
                "result": {
                    "status": 200,
                    "body": "New session. Scan the QR again. The next connection gets a new IP.",
                },
                "proxy": present_proxy(updated),
                "mode": "session",
                "db": present_db(state),
            }
        if path == "/api/anyip/check" and body is not None:
            return anyip.check_key(body.get("anyip_api_key") or None)
        if path == "/api/diddy/check" and body is not None:
            return diddy.check_key(body.get("diddysms_api_key") or None)
        if path == "/api/diddy/services":
            search = (query.get("search") or [""])[0]
            return diddy.services(search)
        if path == "/api/diddy/orders" and body is not None:
            order = diddy.create_order("snapchat")
            db.save_sms(order)
            remote.log("sms", "ordered", {"phone": order.get("phone_number") or "", "id": order.get("id") or ""})
            _sync()
            return {"order": order}
        if path.startswith("/api/diddy/orders/") and path.endswith("/cancel") and body is not None:
            order_id = path.split("/")[4]
            order = diddy.cancel_order(order_id)
            db.save_sms(order)
            remote.log("sms", "cancelled", {"id": order_id})
            _sync()
            return {"order": order}
        if path.startswith("/api/diddy/orders/") and body is None:
            order_id = path.split("/")[4]
            order = diddy.get_order(order_id)
            db.save_sms(order)
            if order.get("sms_code"):
                remote.log_once(f"sms-code-{order_id}", "sms", "code", {"id": order_id, "phone": order.get("phone_number") or ""})
                _sync()
            return {"order": order}
        if path == "/api/anymessage/check" and body is not None:
            return anymessage.check_key(body.get("anymessage_api_key") or None)
        if path == "/api/anymessage/order" and body is not None:
            mail = anymessage.order_mail()
            remote.log("mail", "ordered", {"email": mail.get("email") or "", "id": mail.get("id") or ""})
            result = _mail_result(mail)
            _sync()
            return result
        if path.startswith("/api/anymessage/orders/") and path.endswith("/cancel") and body is not None:
            order_id = path.split("/")[4]
            result = _mail_result(anymessage.cancel_mail(order_id))
            remote.log("mail", "cancelled", {"id": order_id})
            _sync()
            return result
        if path.startswith("/api/anymessage/orders/") and body is None:
            mail = anymessage.get_mail(path.split("/")[4])
            if mail.get("status") == "received":
                remote.log_once(f"mail-link-{mail.get('id')}", "mail", "link", {"id": mail.get("id") or "", "email": mail.get("email") or ""})
            result = _mail_result(mail)
            if mail.get("status") == "received":
                _sync()
            return result
        if path == "/api/accounts" and body is None:
            return {"people": accounts.people()}
        if path == "/api/accounts" and body is not None:
            created = accounts.save_user(_with_va(body).get("va_name"), body.get("username"), body.get("password"))
            return {"people": accounts.people(), "created_at": created.isoformat(timespec="seconds")}
        if path == "/api/linken/preview" and body is not None:
            desk_row, session_row = db.require_pair()
            created = db.when_of(desk_row["date"]) if desk_row else None
            proxy = db.active_proxy() or load_last()
            sms = session_row.get("sms") if isinstance(session_row, dict) else None
            mail = session_row.get("mail") if isinstance(session_row, dict) else None
            return accounts.preview(_with_va(body), proxy, created, sms, mail)
        if path == "/api/profiles" and body is None:
            return profiles.listing(load_config().get("linken_port"))
        if path == "/api/profiles/mark" and body is not None:
            saved = profiles.mark(body.get("uuid"), body.get("mark"))
            return {"mark": saved, "board": profiles.listing(load_config().get("linken_port"))}
        if path == "/api/profiles/open" and body is not None:
            opened = profiles.open_profile(load_config().get("linken_port"), body.get("uuid"))
            return {"opened": opened, "board": profiles.listing(load_config().get("linken_port"))}
        if path == "/api/linken/check" and body is not None:
            port = body.get("linken_port", load_config().get("linken_port"))
            return linken.check(port)
        if path == "/api/linken/open" and body is not None:
            desk_row, session_row = db.require_active()
            proxy = db.active_proxy() or load_last()
            profile = accounts.prepare(
                _with_va(body),
                proxy,
                db.when_of(desk_row["date"]),
                session_row.get("sms"),
                session_row.get("mail"),
            )
            opened = linken.open_session(load_config().get("linken_port"), profile)
            opened["description"] = profile["description"]
            state = db.mark_opened(profile, opened)
            remote.log("session", "opened", {"username": profile.get("username") or "", "req": profile.get("req") or ""})
            _sync()
            return {"session": opened, "db": present_db(state)}
        raise ApiError("Not found", 404)

    def _save_settings(self, body: dict) -> None:
        updates = {}
        if "linken_port" in body and str(body.get("linken_port") or "").strip():
            updates["linken_port"] = int(body["linken_port"])
        if str(body.get("kiss_login_key") or "").strip():
            updates["kiss_login_key"] = str(body.get("kiss_login_key") or "").strip()
        if str(body.get("kiss_base") or "").strip():
            updates["kiss_base"] = str(body.get("kiss_base") or "").strip()
        save_config(updates)
        remote.refresh()
        self._json(200, settings_view())

    def _file(self, path: Path) -> None:
        content = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def _json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def main() -> None:
    remote.start_watch()
    server = ThreadingHTTPServer((HOST, PORT), DeskHandler)
    url = f"http://{HOST}:{PORT}"
    print(f"KissKaSakenDOl v{VERSION} is at {url}")
    if not os.environ.get("KISSKA_NO_BROWSER"):
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
