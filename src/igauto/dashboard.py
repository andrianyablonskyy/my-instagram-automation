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


STATUS = {"waiting": "чекає", "sending": "надсилається", "sent": "чекліст надіслано",
          "failed": "не надіслано", "skipped": "без відповіді"}


def _when(ts: float) -> str:
    return datetime.fromtimestamp(ts, ZoneInfo("Europe/Kyiv")).strftime("%d.%m.%Y %H:%M")


def _contact_row(c: dict) -> str:
    name = _esc(c["username"] or f"id {c['ig_id']}")
    link = (f'<a href="https://www.instagram.com/{name}/" target="_blank" rel="noopener noreferrer">@{name}</a>'
            if c["username"] else name)
    n = {k: sum(e["kind"] == k for e in c["events"]) for k in ("comment", "dm")}
    asked = next((e for e in c["events"] if e["status"]), None)
    tags = "".join(f'<span class="tag a">{_esc(x)}</span>' for x in sorted({e["lead"] for e in c["events"] if e["lead"]}))
    if asked:
        detail = f'<small>{_esc(asked["detail"])}</small>' if asked["detail"] else ""
        tags += f'<span class="tag {asked["status"]}">{STATUS[asked["status"]]}</span>{detail}'
    items = "".join(
        f'<li><small>{_when(e["at"])} · '
        + (f'<a href="{_esc(e["permalink"])}" target="_blank" rel="noopener noreferrer">коментар</a>'
           if e["kind"] == "comment" and e["permalink"] else "коментар" if e["kind"] == "comment" else "Direct")
        + f'</small>{_esc(e["text"]) or "(без тексту)"}</li>' for e in c["events"][:20])
    return f"""<article class="card"><div class="top"><h2>{link}</h2><span class="tags">{tags}</span></div>
<p class="meta">Коментарів: {n["comment"]} · у Direct: {n["dm"]} · вперше {_when(c["first_seen"])} · востаннє {_when(c["last_seen"])}</p>
<details><summary>Що писали</summary><ul>{items}</ul>
<form method="post" action="/contacts/forget"><input type="hidden" name="id" value="{c["id"]}"><button>Видалити дані акаунта</button></form></details></article>"""


def render_contacts(contacts, inbox, user: str) -> bytes:
    people = contacts.list()
    on = contacts.enabled
    if inbox is None:
        state = "Instagram ще не підключений: немає секрету IG_MESSAGING_TOKEN, тому коментарі й Direct не читаються."
    elif inbox.errors:
        state = "Помилка Instagram: " + "; ".join(inbox.errors)
    elif inbox.last_ok:
        state = f"Instagram підключений, остання перевірка {_when(inbox.last_ok)}."
    else:
        state = "Instagram підключений, перша перевірка ще триває."
    if inbox is not None and not inbox.checklists:
        state += " Файл чекліста ще не додано, тому надсилати нічого."
    html = (WEB / "contacts.html").read_text(encoding="utf-8")
    for key, value in {
        "USER": _esc(user), "STATE": _esc(state), "TOTAL": str(len(people)),
        "SENT": str(sum(e["status"] == "sent" for c in people for e in c["events"])),
        "LEADS": str(sum(any(e["lead"] for e in c["events"]) for c in people)),
        "SWITCH": "увімкнена" if on else "вимкнена", "NEXT": "off" if on else "on",
        "ACTION": "Вимкнути" if on else "Увімкнути",
        # Last: it holds other people's text, which must not be scanned for placeholders.
        "ROWS": "".join(map(_contact_row, people)) or '<p class="card">Поки що ніхто не писав.</p>',
    }.items():
        html = html.replace("{{" + key + "}}", value)
    return html.encode()


def render_privacy() -> bytes:
    return (WEB / "privacy.html").read_bytes()


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))
