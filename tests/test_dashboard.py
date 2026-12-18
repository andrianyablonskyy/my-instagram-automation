import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from igauto.auth import Auth
from igauto.dashboard import build_data
from igauto.server import make_handler

REPO = Path(__file__).resolve().parent.parent


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)


def call(url, data=None, cookie=None, headers=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None)
    if cookie:
        req.add_header("Cookie", cookie)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        r = opener.open(req)
    except urllib.error.HTTPError as err:
        r = err
    return r.status if hasattr(r, "status") else r.code, r.headers, r.read().decode()


@pytest.fixture
def server():
    auth = Auth("andrian", "s3cret pass", b"test-key")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(REPO, "v1", auth))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_build_data_reads_repo_posts():
    data = build_data(REPO)
    assert data["handle"] == "andrian.yablonskyy"
    ids = [p["id"] for p in data["posts"]]
    assert ids == sorted(ids) and ids
    post = next(p for p in data["posts"] if p["id"] == "post-20261218-080000")
    assert post["iso"] == "2026-12-18T08:00:00+02:00"
    assert post["imgs"][0] == "/posts/post-20261218-080000/slide-01.jpg"


def test_dashboard_requires_login(server):
    code, headers, _ = call(server + "/")
    assert code == 303 and headers["Location"] == "/login"
    code, _, body = call(server + "/login")
    assert code == 200 and 'name="password"' in body


def test_wrong_password(server):
    code, headers, body = call(server + "/login", {"user": "andrian", "password": "nope"})
    assert code == 401 and "Невірний" in body and "Set-Cookie" not in headers


def test_login_shows_calendar_then_logout(server):
    code, headers, _ = call(server + "/login", {"user": "Andrian", "password": "s3cret pass"},
                            headers={"X-Forwarded-Proto": "https"})
    assert code == 303 and headers["Location"] == "/"
    cookie = headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie
    session = cookie.split(";")[0]

    code, _, body = call(server + "/", cookie=session)
    assert code == 200 and "Календар" in body and "andrian" in body
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',
                                body, re.S).group(1))
    assert len(data["posts"]) == len(build_data(REPO)["posts"])

    code, headers, _ = call(server + "/logout", {"x": "1"}, cookie=session)
    assert code == 303 and "Max-Age=0" in headers["Set-Cookie"]


def test_tampered_cookie_rejected(server):
    auth = Auth("andrian", "s3cret pass", b"other-key")
    code, _, _ = call(server + "/", cookie=f"igauto_session={auth.issue()}")
    assert code == 303


def test_lockout_after_failures(server):
    for _ in range(5):
        call(server + "/login", {"user": "andrian", "password": "bad"})
    code, _, body = call(server + "/login", {"user": "andrian", "password": "s3cret pass"})
    assert code == 429 and "Забагато" in body


def test_session_expiry_and_disabled_login():
    auth = Auth("andrian", "pw", b"k")
    token = auth.issue(now=1000)
    assert auth.verify(token, now=1001) == "andrian"
    assert auth.verify(token, now=1000 + 8 * 24 * 3600) is None
    off = Auth("andrian", "", b"k")
    assert not off.enabled and not off.check("ip", "andrian", "")


def test_video_url_only_when_rendered(tmp_path):
    post = tmp_path / "posts" / "post-20270101-080000"
    post.mkdir(parents=True)
    (post / "post.yml").write_text("type: reel\nmedia: [reel.mp4]\ncaption: x\n"
                                   "video:\n  scenes:\n    - {show: A, say: a}\n")
    assert build_data(tmp_path)["posts"][0]["video"] is None
    (post / "reel.mp4").write_bytes(b"v")
    assert build_data(tmp_path)["posts"][0]["video"] == "/posts/post-20270101-080000/reel.mp4"
