#!/usr/bin/env python3
"""Create posts/post-YYYYMMDD-HHMMSS/post.yml from a template.

Usage: python scripts/new_post.py [--type image|carousel|reel] [--at 20261218-080000]
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TEMPLATES = {
    "carousel": """type: carousel
caption: |
  Joke hook. 👇

  The value in 2-4 short lines. Max 500 characters in total, light and funny.

  💾 Save · 📩 Send to the colleague who needs it
hashtags: [embeddedsystems, iot]
auto_hashtags: true   # add best hashtags from the trend analysis
max_hashtags: 5
dry_run: false
media: [slide-01.jpg, slide-02.jpg, slide-03.jpg]
# Text slides rendered by scripts/render_slides.py into the media files above.
slides:
  - title: "Your prototype is 20% of the product"
    body: "Here's the other 80% nobody budgets for"
  - title: "1. OTA updates"
    body: "A/B partitions, signed images, staged rollout, automatic rollback."
  - title: "Save this"
    body: "Follow @andrian.yablonskyy for connected-device architecture."
""",
    "image": """type: image
caption: |
  Hook line here.

  Value in 3-6 short lines.

  📩 Send this to your CTO.
hashtags: [embeddedsystems]
auto_hashtags: true
max_hashtags: 5
dry_run: false
media: [image.jpg]
""",
    "reel": """type: reel
caption: |
  Joke hook about the pain. 🫠

  The hack in 2-3 short sentences.

  Save it before your next release Friday. 😉
hashtags: [embeddedsystems, iot]
auto_hashtags: true
max_hashtags: 5
dry_run: false
media: [reel.mp4]          # rendered from the scenes below if missing
share_to_feed: true
video:
  voice: auto              # elevenlabs (your cloned voice) | files | none
  label: "HACK #N"
  ad: auto                 # offer id from config/brand.yml, auto or none
  scenes:
    - show: "The pain, as a question?"
      say: "The pain, said like a joke."
    - show: "Hack: the trick"
      say: "Here's the hack."
    - show: "Why it works"
      say: "One sentence on why it works."
""",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", choices=TEMPLATES, default="carousel")
    ap.add_argument("--at", help="YYYYMMDD-HHMMSS (default: now)")
    args = ap.parse_args()
    stamp = args.at or datetime.now().strftime("%Y%m%d-%H%M%S")
    post_id = f"post-{stamp}"
    folder = ROOT / "posts" / post_id
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "post.yml").write_text(TEMPLATES[args.type], encoding="utf-8")
    print(f"Created {folder.relative_to(ROOT)}/post.yml")
    print("Next: edit it, add media (or run scripts/render_slides.py), commit, push, then:")
    print(f"  git tag {post_id} && git push origin {post_id}")


if __name__ == "__main__":
    main()
