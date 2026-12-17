from pathlib import Path

import pytest

from igauto.post import Post, PostError, caption_fingerprint, parse_ref

ROOT = Path(__file__).resolve().parent.parent


def write_post(tmp_path, body, files=("a.jpg",)):
    folder = tmp_path / "posts" / "post-20261218-080000"
    folder.mkdir(parents=True)
    (folder / "post.yml").write_text(body)
    for f in files:
        (folder / f).write_bytes(b"x")
    return folder


@pytest.mark.parametrize("ref", ["post-20261218-080000", "post-20240229-235959"])
def test_parse_ref_ok(ref):
    assert parse_ref(ref).year in (2024, 2026)


@pytest.mark.parametrize("ref", ["post-2026121-080000", "post-20261318-080000",
                                 "post-20261218-250000", "release-20261218-080000", "main"])
def test_parse_ref_rejects(ref):
    with pytest.raises(PostError):
        parse_ref(ref)


def test_caption_hashtags_dedup_and_limit(tmp_path):
    folder = write_post(tmp_path, "type: image\ncaption: 'Hook #IoT'\nhashtags: [iot, '#EmbeddedSystems']\n"
                                  "media: [a.jpg]\nmax_hashtags: 3\n")
    post = Post.load(folder)
    caption, tags = post.build_caption(["medtech", "embeddedsystems", "edgeai", "more"])
    # #iot already in text -> 1 slot used; 2 remaining
    assert tags == ["embeddedsystems", "medtech"]
    assert caption.endswith("#embeddedsystems #medtech")


def test_auto_hashtags_off(tmp_path):
    folder = write_post(tmp_path, "type: image\ncaption: Hook\nhashtags: [iot]\n"
                                  "auto_hashtags: false\nmedia: [a.jpg]\n")
    _, tags = Post.load(folder).build_caption(["medtech"])
    assert tags == ["iot"]


@pytest.mark.parametrize("body,files", [
    ("type: image\ncaption: x\nmedia: [a.jpg, b.jpg]\n", ("a.jpg", "b.jpg")),
    ("type: carousel\ncaption: x\nmedia: [a.jpg]\n", ("a.jpg",)),
    ("type: story\ncaption: x\nmedia: [a.jpg]\n", ("a.jpg",)),
    ("type: image\ncaption: ''\nmedia: [a.jpg]\n", ("a.jpg",)),
])
def test_invalid_posts(tmp_path, body, files):
    with pytest.raises(PostError):
        Post.load(write_post(tmp_path, body, files))


def test_media_urls_raw_github(tmp_path, monkeypatch):
    folder = write_post(tmp_path, "type: image\ncaption: x\nmedia: [a.jpg]\n")
    monkeypatch.delenv("MEDIA_BASE_URL", raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "me/repo")
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    assert Post.load(folder).media_urls(tmp_path) == [
        "https://raw.githubusercontent.com/me/repo/abc123/posts/post-20261218-080000/a.jpg"]


def test_media_missing_file(tmp_path, monkeypatch):
    folder = write_post(tmp_path, "type: image\ncaption: x\nmedia: [missing.jpg]\n", ())
    monkeypatch.setenv("MEDIA_BASE_URL", "https://cdn.example.com")
    with pytest.raises(PostError):
        Post.load(folder).media_urls(tmp_path)


def test_fingerprint_ignores_hashtags_and_spacing():
    assert caption_fingerprint("Hello   world\n\n#iot #x") == caption_fingerprint("Hello world #other")


def test_repo_posts_are_valid():
    for folder in sorted((ROOT / "posts").glob("post-*")):
        parse_ref(folder.name)
        post = Post.load(folder)
        post.build_caption(["embeddedsystems"], max_chars=500)
        if post.raw.get("video"):
            continue  # media is rendered by the workflow
        for m in post.media:
            assert (folder / m).is_file(), f"{folder.name}: {m} missing"
