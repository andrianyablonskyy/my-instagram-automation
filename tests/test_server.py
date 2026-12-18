import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from igauto.auth import Auth
from igauto.server import make_handler, resolve_media


@pytest.fixture
def root(tmp_path):
    post = tmp_path / "posts" / "post-20270101-080000"
    post.mkdir(parents=True)
    (post / "reel.mp4").write_bytes(b"video")
    (post / "post.yml").write_text("secret: no")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "brand.yml").write_text("x: 1")
    return tmp_path


def test_resolve_media_allows_only_post_media(root):
    assert resolve_media(root, "/posts/post-20270101-080000/reel.mp4") is not None
    assert resolve_media(root, "/posts/post-20270101-080000/post.yml") is None
    assert resolve_media(root, "/posts/post-20270101-080000/missing.mp4") is None
    assert resolve_media(root, "/posts/../config/brand.yml") is None
    assert resolve_media(root, "/posts/post-x/../../config/brand.yml") is None
    assert resolve_media(root, "/config/brand.yml") is None


def test_http_endpoints(root):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root, "abc123", Auth("andrian", "pw", b"k")))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/healthz") as r:
            assert json.load(r) == {"status": "ok", "version": "abc123"}
        with urllib.request.urlopen(base + "/posts/post-20270101-080000/reel.mp4") as r:
            assert r.headers["Content-Type"] == "video/mp4" and r.read() == b"video"
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "/posts/post-20270101-080000/post.yml")
        assert err.value.code == 404
    finally:
        httpd.shutdown()
