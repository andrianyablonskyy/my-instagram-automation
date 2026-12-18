import shutil

import pytest

from igauto import video
from igauto.post import Post, PostError

CONFIG = {"handle": "me", "offers": [
    {"id": "a", "caption_cta": "Book a call", "video_show": "Book", "video_say": "Book a call."},
    {"id": "b", "caption_cta": "DM me", "video_show": "DM", "video_say": "DM me."}]}


def test_words_from_alignment():
    al = {"characters": list("Hi you"),
          "character_start_times_seconds": [0, .1, .2, .3, .4, .5],
          "character_end_times_seconds": [.1, .2, .3, .4, .5, .6]}
    assert video.words_from_alignment(al, 10) == [("Hi", 10, 10.2), ("you", 10.3, 10.6)]


def test_cues_break_on_punctuation():
    words = video.even_words("One two. Three four five six", 0, 3)
    groups = [" ".join(w for w, _, _ in c["words"]) for c in video.cues(words)]
    assert groups == ["One two.", "Three four five", "six"]


def test_pick_offer():
    assert video.pick_offer({"ad": "none"}, CONFIG, "x") is None
    assert video.pick_offer({"ad": "b"}, CONFIG, "x")["id"] == "b"
    auto = video.pick_offer({}, CONFIG, "post-20261219-120000")
    assert auto == video.pick_offer({}, CONFIG, "post-20261219-120000")  # stable
    with pytest.raises(video.VideoError):
        video.pick_offer({"ad": "zzz"}, CONFIG, "x")


def test_screen_text_strips_emoji():
    assert video.screen_text("Hello 🎉 world ✅") == "Hello  world"


def _post(tmp_path, caption, extra=""):
    folder = tmp_path / "post-20261219-120000"
    folder.mkdir(parents=True)
    (folder / "post.yml").write_text(f"type: reel\ncaption: '{caption}'\nmedia: [reel.mp4]\n{extra}")
    return Post.load(folder)


def test_caption_limit_cta_and_hashtags(tmp_path):
    post = _post(tmp_path, "x" * 470, "hashtags: [iot, embeddedsystems]\n")
    caption, tags = post.build_caption(["medtech"], max_chars=500, cta="Book a call")
    assert len(caption) <= 500
    assert "Book a call" in caption and tags == ["iot", "medtech"]  # long tag skipped
    with pytest.raises(PostError):
        _post(tmp_path / "2", "y" * 501).build_caption(max_chars=500)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_render_silent_video(tmp_path):
    spec = {"label": "HACK", "ad": "a", "scenes": [{"show": "Hello", "say": "Hi there."}]}
    out = video.render_video(tmp_path, spec, CONFIG, tmp_path / "reel.mp4")
    assert out.stat().st_size > 1000
    assert 2.0 < video.ffprobe_duration(out) < 10
    srt = (tmp_path / "reel.srt").read_text()
    assert "Hi there." in srt and "Book a call." in srt


@pytest.mark.parametrize("visual", [
    {"type": "counter", "to": 10000, "suffix": " пристроїв"},
    {"type": "devices", "count": 24, "dead": 0.5},
    {"type": "bars", "items": [["Залізо", 30], ["Хмара", 45]], "unit": "%"},
    {"type": "checklist", "items": ["Secure boot", "SBOM"]},
    {"type": "flow", "items": ["Пристрій", "Шлюз", "Хмара"]},
    {"type": "slots", "fail": True},
    {"type": "stamp", "text": "ЦЕГЛА"},
])
def test_visuals_draw_every_phase(visual):
    r = video.Renderer("ЛАЙФХАК", "me")
    sc = video.Scene(show="Заголовок", say="", start=0, duration=2, visual=visual)
    frames = [r.frame(t, 0, sc, 2, None) for t in (0, 0.5, 1.2, 2.0)]
    assert frames[0].tobytes() != frames[-1].tobytes()   # it actually animates


def test_unknown_visual_rejected():
    with pytest.raises(video.VideoError):
        video.build_scenes({"scenes": [{"show": "x", "say": "y", "visual": {"type": "nope"}}]}, None)
