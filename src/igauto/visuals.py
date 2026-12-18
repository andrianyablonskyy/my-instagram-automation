"""Animated infographics drawn under the headline of a video scene.

Each scene in post.yml may have a ``visual:`` block. ``k`` is the scene progress (0..1) and
every visual animates itself from it, so the same spec works for any voiceover length.

Types::

    visual: {type: counter, to: 10000, suffix: " пристроїв"}         # number counts up
    visual: {type: devices, count: 48, dead: 0.5}                   # fleet grid going dark
    visual: {type: bars, items: [["Залізо", 30], ["Хмара", 45]]}    # growing bars
    visual: {type: checklist, items: ["Secure boot", "SBOM"]}       # items tick in
    visual: {type: flow, items: ["Пристрій", "Шлюз", "Хмара"]}      # boxes + moving packet
    visual: {type: slots, fail: true}                               # A/B firmware slots
    visual: {type: stamp, text: "ЦЕГЛА"}                             # big stamp slams in
"""

from __future__ import annotations

import math
from typing import Any, Callable

from PIL import ImageDraw

TOP, BOTTOM = 900, 1320          # drawing area between headline and subtitles
LEFT, RIGHT = 80, 1000
RED = (220, 45, 45)
GREEN = (30, 170, 90)


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def stagger(k: float, i: int, n: int, span: float = 0.7) -> float:
    """Progress of item i of n when items appear one after another over `span` of the scene."""
    start = span * i / max(1, n)
    return ease((k - start) / (span / max(1, n) + 0.15))


def fmt_number(v: float) -> str:
    return f"{int(round(v)):,}".replace(",", " ")


class Palette:
    def __init__(self, fg, accent, muted, dark, light):
        self.fg, self.accent, self.muted, self.dark, self.light = fg, accent, muted, dark, light


def draw_visual(d: ImageDraw.ImageDraw, spec: dict[str, Any], k: float, t: float,
                pal: Palette, font: Callable[[bool, int], Any]) -> None:
    kind = str(spec.get("type", "")).lower()
    fn = DRAWERS.get(kind)
    if fn:
        fn(d, spec, k, t, pal, font)


def _counter(d, spec, k, t, pal, font):
    a, b = float(spec.get("from", 0)), float(spec.get("to", 100))
    val = a + (b - a) * ease(k / 0.6)
    text = f"{spec.get('prefix', '')}{fmt_number(val)}"
    d.text((LEFT, TOP + 20), text, font=font(True, 190), fill=pal.accent)
    if spec.get("suffix"):
        d.text((LEFT, TOP + 250), str(spec["suffix"]).strip(), font=font(True, 64), fill=pal.fg)


def _devices(d, spec, k, t, pal, font):
    n = int(spec.get("count", 48))
    dead = float(spec.get("dead", 0.5))
    cols = 8
    rows = math.ceil(n / cols)
    size, gap = 92, 22
    for i in range(n):
        r, c = divmod(i, cols)
        x = LEFT + c * (size + gap)
        y = TOP + r * (size + gap)
        if y + size > BOTTOM:
            break
        # devices die in a pseudo-random order, spread over the scene
        order = (i * 37) % n / n
        is_dead = order < dead and k > 0.15 + 0.6 * order / max(dead, 0.01)
        fill = pal.dark if is_dead else pal.accent
        d.rounded_rectangle([x, y, x + size, y + size], 16, fill=fill)
        if is_dead:
            d.line([x + 24, y + 24, x + size - 24, y + size - 24], fill=pal.light, width=8)
            d.line([x + size - 24, y + 24, x + 24, y + size - 24], fill=pal.light, width=8)
    _ = rows


def _bars(d, spec, k, t, pal, font):
    items = spec.get("items") or []
    n = len(items)
    if not n:
        return
    vmax = max(float(v) for _, v in items) or 1
    row_h = min(110, (BOTTOM - TOP) // n)
    label_w = 300
    unit = str(spec.get("unit", ""))
    for i, (label, value) in enumerate(items):
        p = stagger(k, i, n)
        y = TOP + i * row_h
        d.text((LEFT, y + 18), str(label), font=font(True, 44), fill=pal.fg)
        w = int((RIGHT - LEFT - label_w - 140) * float(value) / vmax * p)
        d.rounded_rectangle([LEFT + label_w, y + 10, LEFT + label_w + max(w, 4), y + row_h - 24], 12,
                            fill=pal.accent if i < n - 1 else RED)
        if p > 0.05:
            d.text((LEFT + label_w + w + 16, y + 18), f"{fmt_number(float(value) * p)}{unit}",
                   font=font(True, 44), fill=pal.muted)


def _checklist(d, spec, k, t, pal, font):
    items = spec.get("items") or []
    n = len(items)
    row_h = min(100, (BOTTOM - TOP) // max(1, n))
    for i, item in enumerate(items):
        p = stagger(k, i, n)
        if p <= 0:
            continue
        y = TOP + i * row_h + int((1 - p) * 30)
        cx, cy, r = LEFT + 34, y + 34, 30
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=pal.accent)
        if p > 0.5:   # tick draws itself
            q = min(1.0, (p - 0.5) * 2)
            p1, p2, p3 = (cx - 14, cy), (cx - 4, cy + 12), (cx + 16, cy - 12)
            d.line([p1, (p1[0] + (p2[0] - p1[0]) * min(1, q * 2), p1[1] + (p2[1] - p1[1]) * min(1, q * 2))],
                   fill=pal.light, width=8)
            if q > 0.5:
                qq = (q - 0.5) * 2
                d.line([p2, (p2[0] + (p3[0] - p2[0]) * qq, p2[1] + (p3[1] - p2[1]) * qq)],
                       fill=pal.light, width=8)
        d.text((LEFT + 90, y + 6), str(item), font=font(True, 50), fill=pal.fg)


def _flow(d, spec, k, t, pal, font):
    items = [str(x) for x in (spec.get("items") or [])][:4]
    n = len(items)
    if not n:
        return
    box_h, gap = 84, 40
    total_h = n * box_h + (n - 1) * gap
    y0 = TOP + max(0, (BOTTOM - TOP - total_h) // 2)
    for i, label in enumerate(items):
        p = stagger(k, i, n, span=0.5)
        if p <= 0:
            continue
        y = y0 + i * (box_h + gap)
        w = int((RIGHT - LEFT) * (0.6 + 0.4 * p))
        x = LEFT + (RIGHT - LEFT - w) // 2
        d.rounded_rectangle([x, y, x + w, y + box_h], 20, outline=pal.accent, width=6, fill=pal.light)
        d.text((LEFT + (RIGHT - LEFT) // 2, y + box_h // 2), label, font=font(True, 46),
               fill=pal.fg, anchor="mm")
        if i < n - 1 and p > 0.6:
            ax = LEFT + (RIGHT - LEFT) // 2
            d.line([ax, y + box_h + 4, ax, y + box_h + gap - 6], fill=pal.muted, width=6)
    # a data packet travels down the chain in a loop once all boxes are there
    if k > 0.5 and n > 1:
        phase = (t * 0.8) % 1.0
        yy = y0 + box_h // 2 + phase * (total_h - box_h)
        cx = LEFT + (RIGHT - LEFT) // 2 + 300
        d.ellipse([cx - 18, yy - 18, cx + 18, yy + 18], fill=pal.accent)


def _slots(d, spec, k, t, pal, font):
    fail = bool(spec.get("fail", False))
    bw, bh = 400, 300
    ax, bx, y = LEFT, RIGHT - bw, TOP + 40
    active_b = k > 0.15
    for x, name in ((ax, "A"), (bx, "B")):
        d.rounded_rectangle([x, y, x + bw, y + bh], 28, outline=pal.accent, width=8, fill=pal.light)
        d.text((x + bw // 2, y + 90), f"Slot {name}", font=font(True, 56), fill=pal.fg, anchor="mm")
    d.text((ax + bw // 2, y + 190), "v1.0", font=font(True, 60), fill=GREEN, anchor="mm")
    # B: flash progress bar, then v2.0 or a failure
    prog = ease((k - 0.15) / 0.4)
    if active_b:
        d.rounded_rectangle([bx + 40, y + 220, bx + 40 + int((bw - 80) * prog), y + 250], 10, fill=pal.accent)
        label, col = ("v2.0", GREEN)
        if fail and k > 0.6:
            label, col = ("✗ FAIL", RED)
        if prog >= 1:
            d.text((bx + bw // 2, y + 165), label, font=font(True, 56), fill=col, anchor="mm")
    if fail and k > 0.7:   # rollback arrow B -> A
        q = ease((k - 0.7) / 0.2)
        x1, x2, yy = bx - 20, ax + bw + 20, y + bh // 2
        d.line([x1, yy, x1 - (x1 - x2) * q, yy], fill=GREEN, width=10)
        if q > 0.9:
            d.polygon([(x2, yy), (x2 + 34, yy - 22), (x2 + 34, yy + 22)], fill=GREEN)


def _stamp(d, spec, k, t, pal, font):
    text = str(spec.get("text", "!"))
    p = ease(k / 0.25)
    size = int(170 + (1 - p) * 120)
    shake = int(math.sin(t * 40) * 8 * (1 - p)) if p < 1 else 0
    cx, cy = (LEFT + RIGHT) // 2 + shake, (TOP + BOTTOM) // 2
    fnt = font(True, size)
    tw = d.textlength(text, font=fnt)
    if tw > RIGHT - LEFT - 100:   # shrink long stamps to fit the screen
        size = int(size * (RIGHT - LEFT - 100) / tw)
        fnt = font(True, size)
        tw = d.textlength(text, font=fnt)
    d.rounded_rectangle([cx - tw / 2 - 40, cy - size * 0.7, cx + tw / 2 + 40, cy + size * 0.7], 24,
                        outline=RED, width=14)
    d.text((cx, cy), text, font=fnt, fill=RED, anchor="mm")


DRAWERS = {
    "counter": _counter, "devices": _devices, "bars": _bars, "checklist": _checklist,
    "flow": _flow, "slots": _slots, "stamp": _stamp,
}
