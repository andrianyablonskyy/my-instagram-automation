"""Post definitions: ref-name parsing, post.yml loading, caption and media URL building."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

REF_PATTERN = re.compile(r"^post-(\d{8})-(\d{6})$")
CAPTION_LIMIT = 2200
DEFAULT_MAX_HASHTAGS = 5
POST_TYPES = ("image", "carousel", "reel")


class PostError(ValueError):
    pass


def parse_ref(ref_name: str) -> datetime:
    """Validate ``post-YYYYMMDD-HHMMSS`` and return its timestamp."""
    m = REF_PATTERN.match(ref_name)
    if not m:
        raise PostError(f"Ref '{ref_name}' does not match post-YYYYMMDD-HHMMSS")
    try:
        return datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    except ValueError as exc:
        raise PostError(f"Ref '{ref_name}' has an invalid date/time: {exc}") from None


def normalize_tag(tag: str) -> str:
    return re.sub(r"[^\w]", "", tag.lstrip("#")).lower()


@dataclass
class Post:
    post_id: str
    folder: Path
    type: str
    caption: str
    media: list[str]
    hashtags: list[str] = field(default_factory=list)
    auto_hashtags: bool = True
    max_hashtags: int = DEFAULT_MAX_HASHTAGS
    cover: str | None = None
    share_to_feed: bool = True
    dry_run: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, folder: Path) -> "Post":
        spec_file = folder / "post.yml"
        if not spec_file.is_file():
            raise PostError(f"{spec_file} not found")
        data = yaml.safe_load(spec_file.read_text(encoding="utf-8")) or {}
        ptype = str(data.get("type", "image")).lower()
        if ptype not in POST_TYPES:
            raise PostError(f"type must be one of {POST_TYPES}, got '{ptype}'")
        media = [str(m) for m in (data.get("media") or [])]
        if not media:
            raise PostError("post.yml must list at least one file under 'media'")
        if data.get("video") and ptype != "reel":
            raise PostError("'video:' scenes are only supported for type 'reel'")
        if ptype == "image" and len(media) != 1:
            raise PostError("type 'image' needs exactly 1 media file (use 'carousel' for more)")
        if ptype == "carousel" and not 2 <= len(media) <= 10:
            raise PostError("type 'carousel' needs 2 to 10 media files")
        if ptype == "reel" and len(media) != 1:
            raise PostError("type 'reel' needs exactly 1 video file")
        caption = str(data.get("caption", "")).strip()
        if not caption:
            raise PostError("caption is empty")
        return cls(
            post_id=folder.name,
            folder=folder,
            type=ptype,
            caption=caption,
            media=media,
            hashtags=[normalize_tag(t) for t in (data.get("hashtags") or []) if normalize_tag(t)],
            auto_hashtags=bool(data.get("auto_hashtags", True)),
            max_hashtags=int(data.get("max_hashtags", DEFAULT_MAX_HASHTAGS)),
            cover=data.get("cover"),
            share_to_feed=bool(data.get("share_to_feed", True)),
            dry_run=bool(data.get("dry_run", False)),
            raw=data,
        )

    # ---------------------------------------------------------------- caption
    def build_caption(self, suggested: list[str] | None = None, max_chars: int = CAPTION_LIMIT,
                      cta: str | None = None) -> tuple[str, list[str]]:
        """Return (caption, hashtags used).

        The caption text must fit ``max_chars``. A call-to-action line (built-in advert) and
        hashtags (post's own first, then trend suggestions) are only added while they fit.
        """
        max_chars = min(max_chars, CAPTION_LIMIT)
        caption = self.caption
        if len(caption) > max_chars:
            raise PostError(f"Caption is {len(caption)} chars, the limit is {max_chars}. "
                            "Keep it short and light.")
        if cta and cta.strip() and cta.strip() not in caption:
            with_cta = f"{caption}\n\n{cta.strip()}"
            if len(with_cta) <= max_chars:
                caption = with_cta
        extra = (suggested or []) if self.auto_hashtags else []
        tags: list[str] = []
        for t in self.hashtags + extra:
            t = normalize_tag(t)
            if t and t not in tags:
                tags.append(t)
        # Don't repeat hashtags already written inside the caption text.
        in_text = {normalize_tag(t) for t in re.findall(r"#\w+", caption)}
        tags = [t for t in tags if t not in in_text][: max(0, self.max_hashtags - len(in_text))]
        used: list[str] = []
        for t in tags:
            if len(caption) + len("\n\n") + len(" ".join(f"#{x}" for x in used + [t])) <= max_chars:
                used.append(t)
        if used:
            caption += "\n\n" + " ".join(f"#{t}" for t in used)
        return caption, used

    # ------------------------------------------------------------------ media
    def media_urls(self, repo_root: Path) -> list[str]:
        return [self._url(m, repo_root) for m in self.media]

    def cover_url(self, repo_root: Path) -> str | None:
        return self._url(self.cover, repo_root) if self.cover else None

    def _url(self, item: str, repo_root: Path) -> str:
        if item.startswith(("https://", "http://")):
            return item
        path = self.folder / item
        if not path.is_file():
            raise PostError(f"Media file {path} not found")
        rel = path.resolve().relative_to(repo_root.resolve()).as_posix()
        base = os.environ.get("MEDIA_BASE_URL", "").rstrip("/")
        if base:
            return f"{base}/{rel}"
        repo = os.environ.get("GITHUB_REPOSITORY")
        sha = os.environ.get("GITHUB_SHA")
        if not repo or not sha:
            raise PostError("Set MEDIA_BASE_URL or run inside GitHub Actions to build media URLs")
        return f"https://raw.githubusercontent.com/{repo}/{sha}/{rel}"


def caption_fingerprint(caption: str | None) -> str:
    """Normalized prefix used to detect a post that was already published."""
    text = re.sub(r"#\w+", "", caption or "")
    return re.sub(r"\s+", " ", text).strip().lower()[:120]
