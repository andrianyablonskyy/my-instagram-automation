from igauto import trends
from igauto.graph import GraphClient
from igauto.post import Post
from igauto.publish import already_published, publish


class FakeClient(GraphClient):
    """GraphClient with the HTTP layer replaced by canned responses."""

    def __init__(self, host="graph.facebook.com"):
        super().__init__(access_token="t", ig_user_id="1", host=host)
        self.calls = []
        self.n = 0

    def request(self, method, path, **params):
        self.calls.append((method, path, params))
        if path == "ig_hashtag_search":
            return {"data": [{"id": "h-" + params["q"]}]}
        if path.endswith("/top_media"):
            boost = 100 if "iot" in path else 1
            return {"data": [
                {"id": "m1", "caption": "Big hook\nbody #iot #edgeai", "like_count": 10 * boost,
                 "comments_count": 2, "media_type": "CAROUSEL_ALBUM", "permalink": "p1"},
                {"id": "m2", "caption": "Other", "like_count": 3, "media_type": "VIDEO"},
            ]}
        if path == "1" and "business_discovery" in params.get("fields", ""):
            return {"business_discovery": {"followers_count": 1000, "media_count": 5, "media": {
                "data": [{"caption": "Hook A", "like_count": 50, "comments_count": 0,
                          "media_type": "IMAGE"}]}}}
        if path == "1/media" and method == "POST":
            self.n += 1
            return {"id": f"c{self.n}"}
        if path == "1/media" and method == "GET":
            return {"data": [{"id": "old", "caption": "Old post #x", "permalink": "old-link"}]}
        if path == "1/media_publish":
            return {"id": "media-1"}
        if params.get("fields") == "status_code,status":
            return {"status_code": "FINISHED"}
        if path == "media-1":
            return {"id": "media-1", "permalink": "https://instagram.com/p/x"}
        raise AssertionError(f"unexpected call {method} {path} {params}")


def test_trends_rank_and_report():
    client = FakeClient()
    report = trends.analyze(client, ["iot", "medtech"], ["someone"])
    assert report["recommended_hashtags"][0] == "iot"
    assert report["accounts"]["someone"]["engagement_rate_pct"] == 5.0
    assert ("edgeai", 2) in report["co_hashtags"]
    md = trends.to_markdown(report)
    assert "#iot" in md and "@someone" in md


def test_trends_skipped_for_instagram_login():
    report = trends.analyze(FakeClient(host="graph.instagram.com"), ["iot"], [])
    assert report["hashtags"] == {} and report["notes"]


def test_publish_carousel(tmp_path):
    folder = tmp_path / "post-20261218-080000"
    folder.mkdir()
    (folder / "post.yml").write_text("type: carousel\ncaption: Hi\nmedia: [a.jpg, b.mp4]\n")
    post = Post.load(folder)
    client = FakeClient()
    info = publish(client, post, "Hi", ["https://x/a.jpg", "https://x/b.mp4"])
    assert info["permalink"] == "https://instagram.com/p/x"
    creates = [p for m, path, p in client.calls if m == "POST" and path == "1/media"]
    assert creates[0] == {"is_carousel_item": "true", "image_url": "https://x/a.jpg"}
    assert creates[1]["media_type"] == "VIDEO"
    assert creates[2]["media_type"] == "CAROUSEL" and creates[2]["children"] == "c1,c2"


def test_already_published_detects_duplicate():
    client = FakeClient()
    assert already_published(client, "Old post #different")["permalink"] == "old-link"
    assert already_published(client, "Brand new") is None
