"""Publish a Post through the Graph API."""

from __future__ import annotations

import logging
from typing import Any

import requests

from .graph import GraphClient, GraphError
from .post import Post, caption_fingerprint

log = logging.getLogger(__name__)

VIDEO_EXT = (".mp4", ".mov")


def is_video(url: str) -> bool:
    return url.lower().split("?")[0].endswith(VIDEO_EXT)


def check_urls(urls: list[str]) -> None:
    """Fail early with a clear message if Instagram won't be able to fetch the media."""
    for url in urls:
        try:
            resp = requests.head(url, allow_redirects=True, timeout=20)
        except requests.RequestException as exc:
            raise GraphError(f"Media URL not reachable: {url} ({type(exc).__name__})") from None
        if resp.status_code != 200:
            raise GraphError(f"Media URL returned HTTP {resp.status_code}: {url}")


def already_published(client: GraphClient, caption: str) -> dict[str, Any] | None:
    fp = caption_fingerprint(caption)
    for media in client.recent_media(25):
        if fp and caption_fingerprint(media.get("caption")) == fp:
            return media
    return None


def publish(client: GraphClient, post: Post, caption: str, media_urls: list[str],
            cover_url: str | None = None) -> dict[str, Any]:
    if post.type == "image":
        cid = client.create_container(image_url=media_urls[0], caption=caption)
    elif post.type == "carousel":
        children = []
        for url in media_urls:
            params = ({"media_type": "VIDEO", "video_url": url} if is_video(url)
                      else {"image_url": url})
            child = client.create_container(is_carousel_item="true", **params)
            client.wait_container(child)
            children.append(child)
        cid = client.create_container(media_type="CAROUSEL", children=",".join(children),
                                      caption=caption)
    elif post.type == "reel":
        cid = client.create_container(
            media_type="REELS", video_url=media_urls[0], caption=caption,
            cover_url=cover_url, share_to_feed="true" if post.share_to_feed else "false",
        )
    else:  # validated in Post.load
        raise GraphError(f"Unsupported type {post.type}")

    log.info("Container %s created, waiting until it is ready", cid)
    client.wait_container(cid, timeout_s=900 if post.type == "reel" else 300)
    media_id = client.publish_container(cid)
    info = client.media_info(media_id)
    log.info("Published %s: %s", media_id, info.get("permalink"))
    return info
