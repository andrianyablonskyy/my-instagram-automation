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
  Your prototype is 20% of the product. Here's the other 80%. 👇

  Write the value of the post here, 3-6 short lines.

  💾 Save this for your next design review.
  📩 Send it to the person who owns your device roadmap.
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
  Hook line here (also say it in the first 2 seconds of the video).

  💾 Save · 📩 Share
hashtags: [embeddedsystems]
auto_hashtags: true
max_hashtags: 5
dry_run: false
media: [reel.mp4]        # 9:16, H.264, AAC, 3-90 s
# cover: cover.jpg
share_to_feed: true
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
