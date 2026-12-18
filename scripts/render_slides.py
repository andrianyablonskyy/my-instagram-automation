#!/usr/bin/env python3
"""Render the `slides:` of a post.yml into 1080x1350 JPEG carousel slides.

Usage: python scripts/render_slides.py posts/post-YYYYMMDD-HHMMSS
The n-th slide is written to the n-th file name in `media:`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (14, 23, 38)          # deep navy
FG = (240, 244, 248)
ACCENT = (0, 180, 216)     # cyan accent
MUTED = (140, 155, 175)
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]


def hex_rgb(v: str) -> tuple:
    v = v.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def apply_theme(theme: dict | None) -> None:
    global BG, FG, ACCENT, MUTED
    if theme:
        BG = hex_rgb(theme.get("bg_top", "#0E1726"))
        FG = hex_rgb(theme.get("text", "#F0F4F8"))
        ACCENT = hex_rgb(theme.get("accent", "#00B4D8"))
        MUTED = hex_rgb(theme.get("muted", "#8C9BAF"))


def font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    names = ["DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"] if bold else \
            ["DejaVuSans.ttf", "Arial.ttf", "arial.ttf"]
    for d in FONT_DIRS:
        for n in names:
            p = Path(d) / n
            if p.is_file():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size=size)


def pixel_wrap(d: ImageDraw.ImageDraw, text: str, fnt, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if d.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def render(slide: dict, idx: int, total: int, handle: str, out: Path, swipe: str = "swipe →") -> None:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    title = pixel_wrap(d, str(slide.get("title", "")), font(True, 92), W - 160)
    body = [ln for para in str(slide.get("body", "")).split("\n")
            for ln in (pixel_wrap(d, para, font(False, 56), W - 160) or [""])]
    height = len(title) * 108 + 60 + len(body) * 76
    y = max(160, (H - height) // 2 - 60)   # vertically centred block
    d.rectangle([80, y - 60, 200, y - 48], fill=ACCENT)
    for line in title:
        d.text((80, y), line, font=font(True, 92), fill=FG)
        y += 108
    y += 60
    for line in body:
        d.text((80, y), line, font=font(False, 56), fill=FG)
        y += 76
    d.text((80, H - 110), f"@{handle}", font=font(True, 36), fill=ACCENT)
    d.text((W - 80, H - 110), f"{idx}/{total}", font=font(False, 36), fill=MUTED, anchor="ra")
    if idx < total:
        d.text((W - 80, H - 170), swipe, font=font(False, 32), fill=MUTED, anchor="ra")
    img.save(out, "JPEG", quality=92)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    spec = yaml.safe_load((folder / "post.yml").read_text(encoding="utf-8"))
    slides, media = spec.get("slides") or [], spec.get("media") or []
    if not slides:
        sys.exit("post.yml has no slides:")
    if len(media) < len(slides):
        sys.exit(f"media: lists {len(media)} files but there are {len(slides)} slides")
    cfg = Path(__file__).resolve().parent.parent / "config" / "brand.yml"
    conf = (yaml.safe_load(cfg.read_text()) or {}) if cfg.is_file() else {}
    handle = conf.get("handle", "")
    apply_theme(conf.get("theme"))
    for i, (slide, name) in enumerate(zip(slides, media), 1):
        render(slide, i, len(slides), handle, folder / name,
               (conf.get("labels") or {}).get("swipe", "swipe →"))
        print("wrote", folder / name)


if __name__ == "__main__":
    main()
