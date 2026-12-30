"""Small always-on HTTP service for the server at inst.yablonskyy.com.

Endpoints
---------
GET  /healthz             JSON status and the deployed git commit (used by the deploy job).
GET  /posts/<id>/<file>   Post media (JPEG, MP4, SRT) so Instagram can download it from a
                          public URL: set MEDIA_BASE_URL=https://inst.yablonskyy.com.
GET  /                    Post calendar dashboard (login required, else redirect to /login).
GET  /login, POST /login  Login form (user and password from the environment, see auth.py).
POST /logout              End the session.
GET  /contacts            Accounts that commented or wrote to Direct (login required).
POST /contacts/autoreply  Switch the auto-reply on or off (login required).
POST /contacts/forget     Delete everything about one account (login required).
GET  /checklists/<f>.pdf  Checklists that the auto-reply links to (public).
GET  /privacy             Privacy policy, which Meta needs to publish the app (public).

Built on http.server. TLS is terminated by Apache on the host, which proxies here.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .auth import COOKIE, SESSION_TTL, Auth
from .contacts import Contacts
from .dashboard import render_contacts, render_dashboard, render_login, render_privacy
from .inbox import Inbox, start

log = logging.getLogger("igauto.server")

MEDIA_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
               ".mp4": "video/mp4", ".srt": "text/plain; charset=utf-8"}


def resolve_media(root: Path, url_path: str) -> Path | None:
    """Map /posts/<id>/<file> to a file under root/posts, or None if not allowed."""
    parts = url_path.split("?", 1)[0].strip("/").split("/")
    if len(parts) != 3 or parts[0] != "posts" or not parts[1].startswith("post-"):
        return None
    if any(p in ("", ".", "..") or "\\" in p for p in parts):
        return None
    base = (root / "posts").resolve()
    path = (base / parts[1] / parts[2]).resolve()
    if base not in path.parents or path.suffix.lower() not in MEDIA_TYPES:
        return None
    return path if path.is_file() else None


def resolve_checklist(root: Path, url_path: str) -> Path | None:
    """Map /checklists/<file>.pdf to a file, or None if not allowed."""
    parts = url_path.split("?", 1)[0].strip("/").split("/")
    if len(parts) != 2 or parts[0] != "checklists" or "\\" in parts[1]:
        return None
    base = (root / "checklists").resolve()
    path = (base / parts[1]).resolve()
    return path if path.parent == base and path.suffix == ".pdf" and path.is_file() else None


SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}


def make_handler(root: Path, version: str, auth: Auth, contacts: Contacts | None = None,
                 inbox: Inbox | None = None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "igauto"

        def _send(self, code: int, body: bytes, ctype: str, head_only: bool = False,
                  headers: dict[str, str] | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def _html(self, code: int, body: bytes, head_only: bool = False, **extra: str) -> None:
            self._send(code, body, "text/html; charset=utf-8", head_only,
                       {**SECURITY_HEADERS, **{k.replace("_", "-"): v for k, v in extra.items()}})

        def _redirect(self, location: str, cookie: str | None = None) -> None:
            headers = {"Location": location, **SECURITY_HEADERS}
            if cookie:
                headers["Set-Cookie"] = cookie
            self._send(303, b"", "text/plain", headers=headers)

        def _client(self) -> str:
            # Apache on the host proxies to us and appends the real address last.
            fwd = self.headers.get("X-Forwarded-For", "")
            return fwd.split(",")[-1].strip() or self.client_address[0]

        def _cookie(self, value: str, max_age: int) -> str:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            return f"{COOKIE}={value}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}"

        def _session_user(self) -> str | None:
            jar = SimpleCookie()
            try:
                jar.load(self.headers.get("Cookie", ""))
            except Exception:  # malformed cookie header
                return None
            morsel = jar.get(COOKIE)
            return auth.verify(morsel.value if morsel else None)

        def _form(self) -> dict[str, str]:
            length = min(int(self.headers.get("Content-Length") or 0), 8192)
            raw = self.rfile.read(length).decode("utf-8", "replace")
            return {k: v[0] for k, v in parse_qs(raw).items()}

        def _get(self, head_only: bool) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                body = json.dumps({"status": "ok", "version": version}).encode()
                return self._send(200, body, "application/json", head_only)
            if path in ("/", "/dashboard"):
                user = self._session_user()
                if not user:
                    return self._redirect("/login")
                return self._html(200, render_dashboard(root, user), head_only)
            if path == "/login":
                if self._session_user():
                    return self._redirect("/")
                return self._html(200, render_login(disabled=not auth.enabled), head_only)
            if path == "/contacts" and contacts:
                user = self._session_user()
                if not user:
                    return self._redirect("/login")
                return self._html(200, render_contacts(contacts, inbox, user), head_only)
            if path == "/privacy":
                return self._html(200, render_privacy(), head_only)
            pdf = resolve_checklist(root, self.path)
            if pdf:
                return self._send(200, pdf.read_bytes(), "application/pdf", head_only)
            media = resolve_media(root, self.path)
            if media is None:
                return self._send(404, b"not found\n", "text/plain", head_only)
            ctype = MEDIA_TYPES.get(media.suffix.lower()) or mimetypes.guess_type(media.name)[0]
            self._send(200, media.read_bytes(), ctype or "application/octet-stream", head_only)

        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            self._get(head_only=False)

        def do_HEAD(self) -> None:  # noqa: N802
            self._get(head_only=True)

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/login":
                form = self._form()
                client = self._client()
                if auth.blocked(client):
                    log.warning("Login blocked for %s (too many attempts)", client)
                    return self._html(429, render_login("Забагато спроб. Спробуйте через 15 хвилин."))
                if auth.check(client, form.get("user", ""), form.get("password", "")):
                    log.info("Login OK for %s from %s", auth.user, client)
                    return self._redirect("/", self._cookie(auth.issue(), SESSION_TTL))
                log.warning("Login failed from %s", client)
                return self._html(401, render_login("Невірний логін або пароль.",
                                                    disabled=not auth.enabled))
            if path in ("/contacts/autoreply", "/contacts/forget") and contacts:
                if not self._session_user():
                    return self._redirect("/login")
                # SameSite=Lax lets other subdomains of yablonskyy.com through; this does not.
                if urlsplit(self.headers.get("Origin", "")).netloc != self.headers.get("Host"):
                    return self._send(403, b"forbidden\n", "text/plain")
                form = self._form()
                if path == "/contacts/autoreply":
                    on = form.get("state") == "on"
                    contacts.set("autoreply", "on" if on else "off")
                    log.info("Auto-reply switched %s", "on" if on else "off")
                elif form.get("id", "").isdigit():
                    contacts.forget(int(form["id"]), time.time())
                return self._redirect("/contacts")
            if path == "/logout":
                return self._redirect("/login", self._cookie("", 0))
            self._send(404, b"not found\n", "text/plain")

        def log_message(self, fmt: str, *args) -> None:
            log.info("%s %s", self._client(), fmt % args)

    return Handler


def serve(root: Path, host: str = "0.0.0.0", port: int = 8000) -> None:
    version = os.environ.get("GIT_SHA", "dev")
    data_dir = Path(os.environ.get("DATA_DIR", root / "data"))
    auth = Auth.from_env(data_dir)
    if not auth.enabled:
        log.warning("DASHBOARD_PASSWORD is not set: dashboard login is disabled")
    contacts = Contacts(data_dir / "contacts.db")
    inbox = start(root, contacts)
    httpd = ThreadingHTTPServer((host, port), make_handler(root, version, auth, contacts, inbox))
    log.info("Serving on %s:%d (version %s)", host, port, version)
    httpd.serve_forever()
