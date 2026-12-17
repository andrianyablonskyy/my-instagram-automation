"""Render animated 9:16 Reels from a scene script in post.yml.

Pipeline per post:
  1. Voiceover per scene: ElevenLabs (your cloned voice), your own recorded files, or silent.
  2. Word timings: from ElevenLabs alignment, or spread evenly over the audio duration.
  3. Frames: kinetic headline + karaoke-style burned-in subtitles + progress bar (Pillow).
  4. ffmpeg muxes frames + voice (+ optional background music) into an Instagram-ready MP4
     and an .srt subtitle file is written next to it.

post.yml example::

    type: reel
    media: [reel.mp4]
    video:
      voice: auto          # auto | elevenlabs | files | none
      label: "HACK #1"     # small tag at the top
      ad: auto             # auto | none | <offer id from config/brand.yml>
      music: music.mp3     # optional, mixed quietly under the voice
      scenes:
        - show: "Your OTA update bricked 10k devices?"
          say: "So your OTA update just bricked ten thousand devices. Happy Monday."
        - show: "A/B partitions"
          say: "Hack number one: two partitions. Update one, keep the other as a parachute."
          audio: scene2.mp3   # only for voice: files
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import subprocess
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

from . import visuals

log = logging.getLogger(__name__)

W, H, FPS = 1080, 1920, 30
BG_TOP, BG_BOTTOM = (10, 18, 32), (22, 40, 66)
FG, ACCENT, MUTED, SUB_BG = (240, 244, 248), (0, 190, 225), (140, 155, 175), (0, 0, 0)
HIGHLIGHT = (255, 214, 0)
SUB_FG = (240, 244, 248)
GAP_S = 0.35                       # pause after each scene
WORDS_PER_SECOND = 2.6             # for silent videos
SUB_WORDS = 3                      # words per subtitle cue
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]
ELEVEN_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps"


LABEL_FG = BG_TOP


class VideoError(RuntimeError):
    pass


def hex_rgb(value: str) -> tuple[int, int, int]:
    v = value.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def apply_theme(theme: dict[str, str] | None) -> None:
    """Override the module colors from config/brand.yml `theme:`."""
    global BG_TOP, BG_BOTTOM, FG, ACCENT, MUTED, SUB_BG, SUB_FG, HIGHLIGHT, LABEL_FG
    if not theme:
        return
    t = {k: hex_rgb(v) for k, v in theme.items()}
    BG_TOP = t.get("bg_top", BG_TOP)
    BG_BOTTOM = t.get("bg_bottom", BG_BOTTOM)
    FG = t.get("text", FG)
    ACCENT = t.get("accent", ACCENT)
    HIGHLIGHT = t.get("highlight", HIGHLIGHT)
    MUTED = t.get("muted", MUTED)
    SUB_BG = t.get("subtitle_bg", SUB_BG)
    SUB_FG = t.get("subtitle_text", SUB_FG)
    LABEL_FG = t.get("label_text", BG_TOP)


# ----------------------------------------------------------------- helpers
def font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    names = ["DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"] if bold else \
            ["DejaVuSans.ttf", "Arial.ttf", "arial.ttf"]
    for d in FONT_DIRS:
        for n in names:
            if (Path(d) / n).is_file():
                return ImageFont.truetype(str(Path(d) / n), size)
    return ImageFont.load_default(size=size)


def screen_text(text: str) -> str:
    """Drop emoji and other symbols the video font can't draw."""
    return re.sub(r"[^\u0000-\uFFFF]|[\u2600-\u27BF\uFE0F]", "", text).strip()


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def ffprobe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout
    return float(json.loads(out)["format"]["duration"])


def even_words(text: str, start: float, duration: float) -> list[tuple[str, float, float]]:
    words = text.split()
    if not words:
        return []
    weights = [len(w) + 2 for w in words]
    total, t, out = sum(weights), start, []
    for w, wt in zip(words, weights):
        d = duration * wt / total
        out.append((w, t, t + d))
        t += d
    return out


def words_from_alignment(al: dict[str, Any], offset: float) -> list[tuple[str, float, float]]:
    chars = al.get("characters", [])
    starts = al.get("character_start_times_seconds", [])
    ends = al.get("character_end_times_seconds", [])
    words, cur, ws, we = [], "", None, None
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if cur:
                words.append((cur, offset + ws, offset + we))
            cur, ws = "", None
            continue
        if ws is None:
            ws = s
        cur += c
        we = e
    if cur:
        words.append((cur, offset + ws, offset + we))
    return words


def cues(words: list[tuple[str, float, float]], n: int = SUB_WORDS) -> list[dict[str, Any]]:
    """Group words into short subtitle cues; break early after punctuation."""
    out, group = [], []
    for w in words:
        group.append(w)
        if len(group) >= n or re.search(r"[.!?,:;]$", w[0]):
            out.append({"start": group[0][1], "end": group[-1][2], "words": group})
            group = []
    if group:
        out.append({"start": group[0][1], "end": group[-1][2], "words": group})
    return out


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def write_srt(all_cues: list[dict[str, Any]], path: Path) -> None:
    blocks = [f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n"
              f"{' '.join(w for w, _, _ in c['words'])}\n"
              for i, c in enumerate(all_cues, 1)]
    path.write_text("\n".join(blocks), encoding="utf-8")


# ------------------------------------------------------------------- voice
def tts_elevenlabs(text: str, out_mp3: Path) -> dict[str, Any]:
    key = os.environ.get("ELEVENLABS_API_KEY")
    voice = os.environ.get("ELEVENLABS_VOICE_ID")
    if not key or not voice:
        raise VideoError("ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID must be set for voice: elevenlabs")
    resp = requests.post(
        ELEVEN_URL.format(voice=voice),
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        json={"text": text,
              "model_id": os.environ.get("ELEVENLABS_MODEL_ID") or "eleven_multilingual_v2"},
        timeout=120,
    )
    if not resp.ok:
        raise VideoError(f"ElevenLabs HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    return data.get("alignment") or {}


def pick_voice_mode(spec: dict[str, Any], scenes: list[dict[str, Any]]) -> str:
    mode = str(spec.get("voice", "auto")).lower()
    if mode != "auto":
        return mode
    if os.environ.get("ELEVENLABS_API_KEY") and os.environ.get("ELEVENLABS_VOICE_ID"):
        return "elevenlabs"
    if scenes and all(s.get("audio") for s in scenes):
        return "files"
    return "none"


# ------------------------------------------------------------------ scenes
@dataclass
class Scene:
    show: str
    say: str
    start: float = 0.0
    duration: float = 0.0
    audio: Path | None = None
    words: list[tuple[str, float, float]] = field(default_factory=list)
    is_ad: bool = False
    visual: dict[str, Any] | None = None


def pick_offer(spec: dict[str, Any], config: dict[str, Any], post_id: str) -> dict[str, Any] | None:
    """Built-in advertising: the offer to promote at the end of the video."""
    ad = str(spec.get("ad", "auto")).lower()
    offers = config.get("offers") or []
    if ad == "none" or not offers:
        return None
    if ad != "auto":
        for o in offers:
            if o.get("id") == ad:
                return o
        raise VideoError(f"Offer '{ad}' not found in config/brand.yml")
    return offers[zlib.crc32(post_id.encode()) % len(offers)]   # stable rotation


def build_scenes(spec: dict[str, Any], offer: dict[str, Any] | None) -> list[Scene]:
    raw = list(spec.get("scenes") or [])
    if not raw:
        raise VideoError("video.scenes is empty")
    for s in raw:
        vis = s.get("visual")
        if vis and str(vis.get("type", "")).lower() not in visuals.DRAWERS:
            raise VideoError(f"Unknown visual type '{vis.get('type')}'. "
                             f"Use one of: {', '.join(visuals.DRAWERS)}")
    scenes = [Scene(show=screen_text(str(s.get("show", ""))), say=str(s.get("say", "")).strip(),
                    audio=Path(s["audio"]) if s.get("audio") else None,
                    visual=s.get("visual")) for s in raw]
    if offer:
        scenes.append(Scene(show=screen_text(offer.get("video_show", offer.get("name", ""))),
                            say=str(offer.get("video_say", "")).strip(), is_ad=True))
    return scenes


def prepare_audio(scenes: list[Scene], raw_specs: list[dict[str, Any]], mode: str,
                  folder: Path, work: Path) -> None:
    t = 0.0
    for i, sc in enumerate(scenes):
        if mode == "elevenlabs" and sc.say:
            mp3 = work / f"scene{i}.mp3"
            al = tts_elevenlabs(sc.say, mp3)
            sc.audio = mp3
            sc.duration = ffprobe_duration(mp3)
            sc.words = words_from_alignment(al, t) or even_words(sc.say, t, sc.duration)
        elif mode == "files" and sc.audio:
            path = folder / sc.audio
            if not path.is_file():
                raise VideoError(f"Audio file {path} not found")
            sc.audio = path
            sc.duration = ffprobe_duration(path)
            sc.words = even_words(sc.say, t, sc.duration)
        else:
            sc.audio = None
            n = len(sc.say.split()) or len(sc.show.split())
            sc.duration = max(1.8, n / WORDS_PER_SECOND)
            sc.words = even_words(sc.say, t, sc.duration)
        sc.start = t
        t += sc.duration + GAP_S


# ------------------------------------------------------------------ frames
class Renderer:
    def __init__(self, label: str, handle: str, ad_label: str = "WORK WITH ME"):
        self.ad_label = screen_text(ad_label)
        self.bg = Image.new("RGB", (W, H))
        top, bot = BG_TOP, BG_BOTTOM
        grad = ImageDraw.Draw(self.bg)
        for y in range(H):
            k = y / H
            grad.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(top, bot)))
        d = ImageDraw.Draw(self.bg)
        if handle:
            d.text((W // 2, H - 150), f"@{handle}", font=font(True, 40), fill=ACCENT, anchor="mm")
        self.label = screen_text(label)
        self.f_head = font(True, 104)
        self.f_sub = font(True, 60)
        self.f_label = font(True, 42)
        self.cache: dict[int, Image.Image] = {}

    def scene_layer(self, idx: int, sc: Scene) -> Image.Image:
        """Static parts of a scene, drawn once."""
        if idx not in self.cache:
            img = self.bg.copy()
            d = ImageDraw.Draw(img)
            tag = self.ad_label if sc.is_ad else self.label
            if tag:
                tw = d.textlength(tag, font=self.f_label)
                d.rounded_rectangle([80, 170, 80 + tw + 48, 240], 18,
                                    fill=HIGHLIGHT if sc.is_ad else ACCENT)
                d.text((104, 205), tag, font=self.f_label, fill=LABEL_FG, anchor="lm")
            self.cache[idx] = img
        return self.cache[idx]

    def frame(self, t: float, idx: int, sc: Scene, total: float,
              cue: dict[str, Any] | None) -> Image.Image:
        img = self.scene_layer(idx, sc).copy()
        d = ImageDraw.Draw(img)
        # progress bar
        d.rectangle([0, 0, int(W * min(1.0, t / total)), 14], fill=ACCENT)
        # headline: slide up + fade in during the first 0.35 s of the scene
        local = t - sc.start
        k = min(1.0, max(0.0, local / 0.35))
        ease = 1 - (1 - k) ** 3
        lines = wrap(d, sc.show, self.f_head, W - 160)
        y = 560 + int((1 - ease) * 80) - len(lines) * 60
        color = tuple(int(BG_TOP[i] + (FG[i] - BG_TOP[i]) * ease) for i in range(3))
        for line in lines:
            d.text((80, y), line, font=self.f_head, fill=color)
            y += 124
        # accent bar grows under the headline
        d.rectangle([80, y + 30, 80 + int(220 * ease), 44 + y], fill=HIGHLIGHT if sc.is_ad else ACCENT)
        # animated infographic
        if sc.visual:
            pal = visuals.Palette(FG, ACCENT, MUTED, SUB_BG, BG_TOP)
            visuals.draw_visual(d, sc.visual, local / max(sc.duration, 0.1), t, pal, font)
        # subtitles, active word highlighted
        if cue:
            self.subtitle(d, t, cue)
        return img

    def subtitle(self, d: ImageDraw.ImageDraw, t: float, cue: dict[str, Any]) -> None:
        words = cue["words"]
        space = d.textlength(" ", font=self.f_sub)
        widths = [d.textlength(w, font=self.f_sub) for w, _, _ in words]
        total_w = sum(widths) + space * (len(words) - 1)
        if total_w > W - 120:   # shrink long cues
            fnt = font(True, int(60 * (W - 120) / total_w))
            widths = [d.textlength(w, font=fnt) for w, _, _ in words]
            space = d.textlength(" ", font=fnt)
            total_w = sum(widths) + space * (len(words) - 1)
        else:
            fnt = self.f_sub
        x, y = (W - total_w) / 2, 1380
        d.rounded_rectangle([x - 36, y - 26, x + total_w + 36, y + 100], 24, fill=SUB_BG)
        for (w, s, e), wd in zip(words, widths):
            d.text((x, y), w, font=fnt, fill=HIGHLIGHT if s <= t < e + 0.05 else SUB_FG)
            x += wd + space


def render_video(folder: Path, spec: dict[str, Any], config: dict[str, Any], out: Path) -> Path:
    """Render ``out`` (MP4) and ``out.with_suffix('.srt')``. Returns the MP4 path."""
    apply_theme(config.get("theme"))
    offer = pick_offer(spec, config, folder.name)
    scenes = build_scenes(spec, offer)
    raw = list(spec.get("scenes") or [])
    mode = pick_voice_mode(spec, raw)
    log.info("Rendering %s: %d scenes, voice=%s, ad=%s", out.name, len(scenes), mode,
             offer.get("id") if offer else None)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepare_audio(scenes, raw, mode, folder, work)
        total = scenes[-1].start + scenes[-1].duration + 0.6
        all_cues = cues([w for sc in scenes for w in sc.words])
        write_srt(all_cues, out.with_suffix(".srt"))
        audio = build_audio(scenes, total, folder / spec["music"] if spec.get("music") else None, work)

        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(audio),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest",
               "-movflags", "+faststart", str(out)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        renderer = Renderer(str(spec.get("label", "")), str(config.get("handle", "")),
                            str((config.get("labels") or {}).get("ad", "WORK WITH ME")))
        try:
            ci = 0
            for f in range(int(total * FPS)):
                t = f / FPS
                idx = max(i for i, sc in enumerate(scenes) if sc.start <= t or i == 0)
                while ci < len(all_cues) - 1 and all_cues[ci]["end"] < t:
                    ci += 1
                cue = all_cues[ci] if all_cues and all_cues[ci]["start"] - 0.05 <= t <= all_cues[ci]["end"] + 0.25 else None
                proc.stdin.write(renderer.frame(t, idx, scenes[idx], total, cue).tobytes())
        finally:
            proc.stdin.close()
            if proc.wait() != 0:
                raise VideoError("ffmpeg failed to encode the video")
    return out


def build_audio(scenes: list[Scene], total: float, music: Path | None, work: Path) -> Path:
    """One WAV track: each scene's voice placed at its start time, optional quiet music."""
    out = work / "voice.wav"
    inputs, filters, labels = [], [], []
    for i, sc in enumerate(scenes):
        if sc.audio:
            inputs += ["-i", str(sc.audio)]
            n = len(labels)
            ms = int(sc.start * 1000)
            filters.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,"
                           f"adelay={ms}|{ms}[v{n}]")
            labels.append(f"[v{n}]")
    base = ["ffmpeg", "-y", "-loglevel", "error"]
    if not labels:
        subprocess.run(base + ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                               "-t", f"{total:.2f}", str(out)], check=True)
    else:
        mix = "".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad[a]"
        subprocess.run(base + inputs + ["-filter_complex", ";".join(filters + [mix]),
                                        "-map", "[a]", "-t", f"{total:.2f}", str(out)], check=True)
    if music and music.is_file():
        mixed = work / "mixed.wav"
        subprocess.run(base + ["-i", str(out), "-stream_loop", "-1", "-i", str(music),
                               "-filter_complex",
                               "[1:a]volume=0.12[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                               "-map", "[a]", "-t", f"{total:.2f}", str(mixed)], check=True)
        return mixed
    return out
