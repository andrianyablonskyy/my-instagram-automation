"""Small always-on HTTP service for the server at inst.yablonskyy.com.

Endpoints
---------
GET /healthz              JSON status and the deployed git commit (used by the deploy job).
GET /posts/<id>/<file>    Post media (JPEG, MP4, SRT) so Instagram can download it from a
                          public URL: set MEDIA_BASE_URL=https://inst.yablonskyy.com.

Only the standard library is used. TLS is terminated by Caddy in front of this service
(see docker-compose.yml). More endpoints, such as a Meta webhook receiver, go here.
"""

from __future__ import annotations

import json
import logging
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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


def make_handler(root: Path, version: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "igauto"

        def _send(self, code: int, body: bytes, ctype: str, head_only: bool = False) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def _get(self, head_only: bool) -> None:
            if self.path.split("?", 1)[0] == "/healthz":
                body = json.dumps({"status": "ok", "version": version}).encode()
                return self._send(200, body, "application/json", head_only)
            path = resolve_media(root, self.path)
            if path is None:
                return self._send(404, b"not found\n", "text/plain", head_only)
            ctype = MEDIA_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0]
            self._send(200, path.read_bytes(), ctype or "application/octet-stream", head_only)

        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            self._get(head_only=False)

        def do_HEAD(self) -> None:  # noqa: N802
            self._get(head_only=True)

        def log_message(self, fmt: str, *args) -> None:
            log.info("%s %s", self.address_string(), fmt % args)

    return Handler


def serve(root: Path, host: str = "0.0.0.0", port: int = 8000) -> None:
    version = os.environ.get("GIT_SHA", "dev")
    httpd = ThreadingHTTPServer((host, port), make_handler(root, version))
    log.info("Serving on %s:%d (version %s)", host, port, version)
    httpd.serve_forever()
