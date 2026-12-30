"""Minimal client for the official Instagram Graph API.

Two login flavours are supported, selected by the API host:

* ``graph.facebook.com``  - Instagram API with Facebook Login (Business/Creator account linked
  to a Facebook Page). Supports publishing, hashtag search and business discovery.
* ``graph.instagram.com`` - Instagram API with Instagram Login (no Facebook Page needed).
  Supports publishing; hashtag search and business discovery are not available.

The access token is never logged or included in exception messages.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

import requests

log = logging.getLogger(__name__)

DEFAULT_HOST = "graph.facebook.com"
DEFAULT_VERSION = "v26.0"

MEDIA_FIELDS = "id,caption,like_count,comments_count,media_type,permalink,timestamp"


class GraphError(RuntimeError):
    """Error returned by the Graph API (token-free message)."""

    def __init__(self, message: str, status: int | None = None, code: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass
class GraphClient:
    access_token: str
    ig_user_id: str
    host: str = DEFAULT_HOST
    version: str = DEFAULT_VERSION
    timeout: float = 30.0
    max_retries: int = 3
    session: requests.Session = field(default_factory=requests.Session)

    # ------------------------------------------------------------------ setup
    @classmethod
    def from_env(cls) -> "GraphClient":
        token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
        user_id = os.environ.get("IG_USER_ID", "").strip()
        if not token or not user_id:
            raise GraphError("IG_ACCESS_TOKEN and IG_USER_ID must be set (GitHub Secrets).")
        return cls(
            access_token=token,
            ig_user_id=user_id,
            host=os.environ.get("IG_API_HOST", "").strip() or DEFAULT_HOST,
            version=os.environ.get("IG_API_VERSION", "").strip() or DEFAULT_VERSION,
        )

    @property
    def base_url(self) -> str:
        return f"https://{self.host}/{self.version}"

    @property
    def supports_discovery(self) -> bool:
        """Hashtag search and business discovery need Facebook Login."""
        return self.host == "graph.facebook.com"

    # ------------------------------------------------------------- transport
    def request(self, method: str, path: str, **params: Any) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        params = {k: v for k, v in params.items() if v is not None}
        params["access_token"] = self.access_token
        last_error: GraphError | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                if method == "GET":
                    resp = self.session.get(url, params=params, timeout=self.timeout)
                else:
                    resp = self.session.request(method, url, data=params, timeout=self.timeout)
            except requests.RequestException as exc:  # network problem
                last_error = GraphError(f"{method} {path}: network error {type(exc).__name__}")
            else:
                if resp.ok:
                    return resp.json() if resp.content else {}
                last_error = _to_error(method, path, resp)
                # Retry only on transient errors (5xx, throttling codes 4/17/32/613).
                if resp.status_code < 500 and last_error.code not in (4, 17, 32, 613):
                    raise last_error
            if attempt < self.max_retries:
                time.sleep(2 ** attempt)
        assert last_error is not None
        raise last_error

    def get(self, path: str, **params: Any) -> dict[str, Any]:
        return self.request("GET", path, **params)

    def post(self, path: str, **params: Any) -> dict[str, Any]:
        return self.request("POST", path, **params)

    def post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """One POST with a JSON body and no retry: for messages, where a retry may send twice."""
        try:
            resp = self.session.post(f"{self.base_url}/{path}", json=body, timeout=self.timeout,
                                     headers={"Authorization": f"Bearer {self.access_token}"})
        except requests.RequestException as exc:
            raise GraphError(f"POST {path}: network error {type(exc).__name__}") from None
        if not resp.ok:
            raise _to_error("POST", path, resp)
        return resp.json() if resp.content else {}

    # ------------------------------------------------------------------ login
    def login(self) -> dict[str, Any]:
        """Verify the token and return basic account info."""
        return self.get(self.ig_user_id, fields="id,username,followers_count,media_count")

    def publishing_limit(self) -> dict[str, Any]:
        data = self.get(
            f"{self.ig_user_id}/content_publishing_limit", fields="config,quota_usage"
        ).get("data", [])
        return data[0] if data else {}

    # ------------------------------------------------------------- publishing
    def create_container(self, **params: Any) -> str:
        return self.post(f"{self.ig_user_id}/media", **params)["id"]

    def wait_container(self, container_id: str, timeout_s: int = 600, poll_s: int = 5) -> None:
        deadline = time.monotonic() + timeout_s
        while True:
            info = self.get(container_id, fields="status_code,status")
            status = info.get("status_code")
            if status in ("FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise GraphError(f"Container {container_id} failed: {info.get('status')}")
            if time.monotonic() > deadline:
                raise GraphError(f"Container {container_id} not ready after {timeout_s}s")
            time.sleep(poll_s)

    def publish_container(self, container_id: str) -> str:
        return self.post(f"{self.ig_user_id}/media_publish", creation_id=container_id)["id"]

    def media_info(self, media_id: str) -> dict[str, Any]:
        return self.get(media_id, fields="id,permalink,timestamp,media_type")

    def recent_media(self, limit: int = 25) -> list[dict[str, Any]]:
        return self.get(
            f"{self.ig_user_id}/media", fields="id,caption,timestamp,permalink", limit=limit
        ).get("data", [])

    # ------------------------------------------------------- trend discovery
    def hashtag_id(self, tag: str) -> str | None:
        data = self.get("ig_hashtag_search", user_id=self.ig_user_id, q=tag).get("data", [])
        return data[0]["id"] if data else None

    def hashtag_media(self, hashtag_id: str, edge: str = "top_media", limit: int = 50) -> list[dict]:
        return self.get(
            f"{hashtag_id}/{edge}", user_id=self.ig_user_id, fields=MEDIA_FIELDS, limit=limit
        ).get("data", [])

    def business_discovery(self, username: str, media_limit: int = 12) -> dict[str, Any]:
        fields = (
            f"business_discovery.username({username})"
            "{username,name,biography,followers_count,media_count,"
            f"media.limit({media_limit}){{{MEDIA_FIELDS}}}}}"
        )
        return self.get(self.ig_user_id, fields=fields).get("business_discovery", {})


def _to_error(method: str, path: str, resp: requests.Response) -> GraphError:
    try:
        err = resp.json().get("error", {})
    except ValueError:
        err = {}
    msg = err.get("message") or resp.text[:200]
    return GraphError(
        f"{method} {path} -> HTTP {resp.status_code}: {msg}",
        status=resp.status_code,
        code=err.get("code"),
    )


def refresh_long_lived_token(token: str, host: str = DEFAULT_HOST, version: str = DEFAULT_VERSION,
                             app_id: str | None = None, app_secret: str | None = None) -> dict:
    """Return a fresh long-lived token payload ({access_token, expires_in, ...})."""
    if host == "graph.instagram.com":
        resp = requests.get(
            "https://graph.instagram.com/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
            timeout=30,
        )
    else:
        if not app_id or not app_secret:
            raise GraphError("META_APP_ID and META_APP_SECRET are needed to refresh a Facebook Login token.")
        resp = requests.get(
            f"https://graph.facebook.com/{version}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "fb_exchange_token": token,
            },
            timeout=30,
        )
    if not resp.ok:
        raise _to_error("GET", "access_token refresh", resp)
    return resp.json()
