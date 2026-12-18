"""Data and HTML for the post calendar dashboard (served after login)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

WEB = Path(__file__).parent / "web"


def _slides(folder: Path) -> list[str]:
    return [f"/posts/{folder.name}/{f.name}" for f in sorted(folder.glob("slide-*.jpg"))]


def _video(folder: Path, post: dict) -> str | None:
    """URL of the rendered Reel (first media file) if it exists."""
    media = post.get("media") or []
    if media and str(media[0]).endswith(".mp4") and (folder / media[0]).is_file():
        return f"/posts/{folder.name}/{media[0]}"
    return None


def build_data(root: Path) -> dict:
    cfg_path = root / "config" / "brand.yml"
    brand = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
    offers = {o["id"]: o["name"] for o in brand.get("offers", [])}
    tz = ZoneInfo(brand.get("timezone", "Europe/Kyiv"))
    posts = []
    for folder in sorted((root / "posts").glob("post-*")):
        yml = folder / "post.yml"
        if not yml.is_file():
            continue
        try:
            p = yaml.safe_load(yml.read_text(encoding="utf-8")) or {}
            when = datetime.strptime(folder.name[5:], "%Y%m%d-%H%M%S").replace(tzinfo=tz)
        except (yaml.YAMLError, ValueError):
            continue
        video = p.get("video") or {}
        slides = p.get("slides") or []
        scenes = video.get("scenes") or []
        ad = p.get("ad") or video.get("ad")
        title = (slides[0].get("title") if slides else scenes[0].get("show") if scenes else folder.name)
        posts.append({
            "id": folder.name,
            "at": when.strftime("%Y-%m-%dT%H:%M"),
            "iso": when.isoformat(),
            "type": p.get("type", "carousel"),
            "auto": bool(p.get("auto_publish")),
            "caption": str(p.get("caption", "")).strip(),
            "tags": p.get("hashtags", []) or [],
            "offer": offers.get(ad, ad),
            "label": video.get("label") or "Карусель",
            "title": title,
            "slides": [{"t": s.get("title", ""), "b": s.get("body", "")} for s in slides],
            "scenes": [{"t": s.get("show", ""), "b": s.get("say", "")} for s in scenes],
            "imgs": _slides(folder),
            "video": _video(folder, p),
        })
    return {"handle": brand.get("handle", ""), "posts": posts}


def render_dashboard(root: Path, user: str) -> bytes:
    html = (WEB / "dashboard.html").read_text(encoding="utf-8")
    data = json.dumps(build_data(root), ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("/*DATA*/", data).replace("{{USER}}", _esc(user))
    return html.encode()


def render_login(error: str = "", disabled: bool = False) -> bytes:
    html = (WEB / "login.html").read_text(encoding="utf-8")
    if disabled:
        error = "Вхід ще не налаштований: додайте секрет DASHBOARD_PASSWORD і задеплойте."
    msg = f'<p class="err" role="alert">{_esc(error)}</p>' if error else ""
    return html.replace("{{ERROR}}", msg).encode()


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))
