"""Login for the dashboard: one user from the environment, signed session cookies.

Environment
-----------
DASHBOARD_USER       Login name (default ``andrian``).
DASHBOARD_PASSWORD   Password. If empty, login is disabled and the dashboard is closed.
SESSION_SECRET       Key that signs session cookies. If empty, a random key is created
                     once and kept in ``<data dir>/session_secret`` so logins survive restarts.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import threading
import time
from pathlib import Path

COOKIE = "igauto_session"
SESSION_TTL = 7 * 24 * 3600
MAX_FAILURES = 5          # per client address ...
FAILURE_WINDOW = 15 * 60  # ... within this many seconds


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def load_secret(data_dir: Path) -> bytes:
    env = os.environ.get("SESSION_SECRET", "")
    if env:
        return env.encode()
    path = data_dir / "session_secret"
    if path.is_file():
        return path.read_bytes()
    data_dir.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(key)
    return key


class Auth:
    def __init__(self, user: str, password: str, secret: bytes):
        self.user = user
        self._salt = secrets.token_bytes(16)
        # Keep only a hash in memory; compare in constant time.
        self._hash = self._digest(password) if password else None
        self._secret = secret
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls, data_dir: Path) -> "Auth":
        return cls(os.environ.get("DASHBOARD_USER") or "andrian",
                   os.environ.get("DASHBOARD_PASSWORD", ""), load_secret(data_dir))

    @property
    def enabled(self) -> bool:
        return self._hash is not None

    def _digest(self, password: str) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", password.encode(), self._salt, 200_000)

    # ------------------------------------------------------------ login attempts
    def blocked(self, client: str, now: float | None = None) -> bool:
        now = now or time.time()
        with self._lock:
            recent = [t for t in self._failures.get(client, []) if now - t < FAILURE_WINDOW]
            self._failures[client] = recent
            return len(recent) >= MAX_FAILURES

    def check(self, client: str, user: str, password: str) -> bool:
        if not self.enabled or self.blocked(client):
            return False
        ok_user = hmac.compare_digest(user.strip().lower().encode(), self.user.lower().encode())
        ok_pass = hmac.compare_digest(self._digest(password), self._hash)
        if ok_user and ok_pass:
            with self._lock:
                self._failures.pop(client, None)
            return True
        with self._lock:
            self._failures.setdefault(client, []).append(time.time())
        return False

    # ------------------------------------------------------------ sessions
    def _sign(self, payload: bytes) -> str:
        return _b64(hmac.new(self._secret, payload, hashlib.sha256).digest())

    def issue(self, now: float | None = None) -> str:
        exp = int((now or time.time()) + SESSION_TTL)
        payload = f"{self.user}|{exp}|{secrets.token_hex(8)}".encode()
        return f"{_b64(payload)}.{self._sign(payload)}"

    def verify(self, token: str | None, now: float | None = None) -> str | None:
        """User name of a valid, unexpired session token, else None."""
        if not token or "." not in token or not self.enabled:
            return None
        body, sig = token.rsplit(".", 1)
        try:
            payload = _unb64(body)
        except ValueError:
            return None
        if not hmac.compare_digest(sig, self._sign(payload)):
            return None
        try:
            user, exp, _ = payload.decode().split("|")
        except ValueError:
            return None
        if int(exp) < (now or time.time()) or user != self.user:
            return None
        return user
