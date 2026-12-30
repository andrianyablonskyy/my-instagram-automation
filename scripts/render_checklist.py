#!/usr/bin/env python3
"""Render a checklist .yml into a phone-sized PDF next to it, in the brand theme.

Usage: pip install reportlab && python scripts/render_checklist.py checklists/<name>.yml
The PDF is committed, so the server and CI don't need reportlab.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

W, H, M = 432, 540, 32          # 4:5, like the carousel slides
BOTTOM = 48                     # content must stay above the footer
FONTS = Path("/usr/share/fonts/truetype/dejavu")
ROOT = Path(__file__).resolve().parent.parent


class Pdf:
    def __init__(self, out: Path, title: str, brand: dict, pages: int):
        pdfmetrics.registerFont(TTFont("R", str(FONTS / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("B", str(FONTS / "DejaVuSans-Bold.ttf")))
        self.c = Canvas(str(out), pagesize=(W, H), invariant=1, lang="uk")
        self.c.setTitle(title)
        self.c.setAuthor("@" + brand["handle"])
        self.col = {k: HexColor(v) for k, v in brand["theme"].items()}
        self.handle, self.pages, self.page, self.y = "@" + brand["handle"], pages, 0, 0.0

    def start(self) -> None:
        self.page += 1
        self.y = H - M
        self.c.setFillColor(self.col["bg_top"])
        self.c.rect(0, 0, W, H, stroke=0, fill=1)
        self.c.setFillColor(self.col["accent"])
        self.c.rect(0, H - 5, 56, 5, stroke=0, fill=1)
        self.c.setFont("B", 10)
        self.c.drawString(M, 22, self.handle)
        self.c.setFillColor(self.col["muted"])
        self.c.setFont("R", 10)
        self.c.drawRightString(W - M, 22, f"{self.page}/{self.pages}")

    def end(self) -> None:
        if self.y < BOTTOM:
            raise SystemExit(f"Page {self.page} overflows by {BOTTOM - self.y:.0f} pt, shorten the text")
        self.c.showPage()

    def text(self, s: str, size: float, bold=False, color="text", x=M, lead=1.32) -> None:
        font, line, lines = "B" if bold else "R", "", []
        for word in s.split():
            trial = f"{line} {word}".strip()
            if line and pdfmetrics.stringWidth(trial, font, size) > W - M - x:
                lines.append(line)
                line = word
            else:
                line = trial
        self.c.setFillColor(self.col[color])
        self.c.setFont(font, size)
        for ln in [*lines, line]:
            self.y -= size * lead
            self.c.drawString(x, self.y, ln)

    def pill(self, s: str) -> None:
        w = pdfmetrics.stringWidth(s, "B", 10) + 16
        self.c.setFillColor(self.col["accent"])
        self.c.roundRect(M, self.y - 20, w, 20, 4, stroke=0, fill=1)
        self.c.setFillColor(self.col["label_text"])
        self.c.setFont("B", 10)
        self.c.drawString(M + 8, self.y - 13.5, s)
        self.y -= 26

    def bar(self) -> None:
        self.y -= 18
        self.c.setFillColor(self.col["accent"])
        self.c.rect(M, self.y, 48, 4, stroke=0, fill=1)
        self.y -= 10

    def checkbox(self) -> None:
        self.c.setStrokeColor(self.col["accent"])
        self.c.setFillColor(self.col["label_text"])
        self.c.setLineWidth(2)
        self.c.roundRect(M + 1, self.y - 20, 18, 18, 4, stroke=1, fill=1)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    spec = yaml.safe_load(src.read_text(encoding="utf-8"))
    brand = yaml.safe_load((ROOT / "config" / "brand.yml").read_text(encoding="utf-8"))
    sections, note, score = spec["sections"], spec["note"], spec["score"]
    p = Pdf(src.with_suffix(".pdf"), spec["title"], brand, len(sections) + 3)

    p.start()
    p.y = H - 90
    p.pill("ЧЕКЛІСТ")
    p.text(spec["title"], 31, bold=True, lead=1.2)
    p.bar()
    p.text(spec["subtitle"], 15)
    p.y -= 16
    for line in spec["how"]:
        p.text(line, 12, color="muted")
        p.y -= 8
    p.end()

    for i, sec in enumerate(sections, 1):
        p.start()
        p.pill(f"{i} з {len(sections)}")
        p.text(sec["title"], 22, bold=True)
        p.bar()
        for head, body in sec["items"]:
            p.y -= 7
            p.checkbox()
            p.text(head, 14, bold=True, x=M + 32)
            p.text(body, 12.5, x=M + 32)
            p.y -= 7
        p.end()

    p.start()
    p.pill("ДОВІДКА")
    p.text(note["title"], 22, bold=True)
    p.bar()
    for head, body in note["items"]:
        p.y -= 6
        p.text(head, 13.5, bold=True, color="accent")
        p.text(body, 12)
        p.y -= 6
    p.y -= 4
    p.text(note["footer"], 10, color="muted")
    p.end()

    p.start()
    p.pill("РЕЗУЛЬТАТ")
    p.text(score["title"], 22, bold=True)
    p.bar()
    for head, body in score["items"]:
        p.y -= 4
        p.text(head, 22, bold=True, color="accent")
        p.text(body, 13)
        p.y -= 6
    p.text(score["footer"], 10, color="muted")
    p.y -= 24
    p.text(score["cta_title"], 16, bold=True)
    p.y -= 4
    p.text(score["cta"], 13)
    p.end()
    p.c.save()
    print("wrote", src.with_suffix(".pdf"))


if __name__ == "__main__":
    main()
