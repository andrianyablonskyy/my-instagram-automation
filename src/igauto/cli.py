"""Command line entry point: ``python -m igauto <command>``.

Commands
--------
login            Verify the access token and print account info.
trends           Run trend analysis and write reports/.
render REF       Render the animated Reel of posts/REF if it has video: scenes.
publish REF      Publish posts/REF (REF = post-YYYYMMDD-HHMMSS).
due              List posts with auto_publish: true whose time has come (for the scheduler).
refresh-token    Print a refreshed long-lived token to a file (for the refresh workflow).
serve            Run the HTTP service (health check + public post media) on the server.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import yaml

from . import trends as trends_mod
from .graph import GraphClient, GraphError, refresh_long_lived_token
from .post import Post, PostError, parse_ref
from .publish import already_published, check_urls, publish
from .video import VideoError, pick_offer, render_video

log = logging.getLogger("igauto")
ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd()))


def load_config() -> dict:
    path = ROOT / "config" / "brand.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}


def summary(text: str) -> None:
    """Append Markdown to the GitHub Actions job summary (and print it)."""
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def set_output(name: str, value: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{name}={value}\n")


def has_credentials() -> bool:
    return bool(os.environ.get("IG_ACCESS_TOKEN") and os.environ.get("IG_USER_ID"))


# ---------------------------------------------------------------- commands
def cmd_login(_: argparse.Namespace) -> int:
    client = GraphClient.from_env()
    info = client.login()
    limit = client.publishing_limit()
    summary(f"### Instagram login OK\n\n@{info.get('username')} · followers: "
            f"{info.get('followers_count')} · posts: {info.get('media_count')} · "
            f"publishing quota used (24h): {limit.get('quota_usage', '?')}"
            f"/{(limit.get('config') or {}).get('quota_total', '?')}\n")
    return 0


def run_trends(client: GraphClient | None) -> dict:
    cfg = load_config().get("trends", {})
    if client is None:
        return {"recommended_hashtags": [], "notes": ["No credentials: trend analysis skipped."]}
    report = trends_mod.analyze(client, cfg.get("hashtags", []), cfg.get("benchmark_accounts", []))
    md = trends_mod.save(report, ROOT / "reports")
    summary(trends_mod.to_markdown(report))
    log.info("Trend report written to %s", md)
    return report


def cmd_trends(_: argparse.Namespace) -> int:
    run_trends(GraphClient.from_env() if has_credentials() else None)
    return 0


def post_offer(post: Post, config: dict) -> dict | None:
    """Offer advertised by this post (video.ad, else top-level ad, default auto rotation)."""
    ad = (post.raw.get("video") or {}).get("ad", post.raw.get("ad", "auto"))
    return pick_offer({"ad": ad}, config, post.post_id)


def cmd_render(args: argparse.Namespace) -> int:
    parse_ref(args.ref)
    post = Post.load(ROOT / "posts" / args.ref)
    spec = post.raw.get("video")
    out = post.folder / post.media[0]
    if not spec:
        print("No video: scenes in post.yml, nothing to render.")
        set_output("rendered", "false")
        return 0
    if out.is_file() and not args.force:
        print(f"{out.relative_to(ROOT)} already exists (use --force to re-render).")
        set_output("rendered", "false")
        return 0
    spec = dict(spec, ad=spec.get("ad", post.raw.get("ad", "auto")))
    render_video(post.folder, spec, load_config(), out)
    summary(f"🎬 Rendered {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB) + subtitles .srt")
    set_output("rendered", "true")
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    ref = args.ref
    when = parse_ref(ref)
    folder = ROOT / "posts" / ref
    post = Post.load(folder)
    dry_run = args.dry_run or post.dry_run or not has_credentials()

    client = GraphClient.from_env() if has_credentials() else None
    if client:
        cmd_login(args)

    suggested: list[str] = []
    if post.auto_hashtags and not args.skip_trends:
        try:
            suggested = run_trends(client).get("recommended_hashtags", [])
        except GraphError as exc:  # trends are best effort, never block a post
            log.warning("Trend analysis failed: %s", exc)
    if not suggested:
        suggested = load_config().get("trends", {}).get("fallback_hashtags", [])

    config = load_config()
    offer = post_offer(post, config)
    caption, tags = post.build_caption(
        suggested, max_chars=int(config.get("caption_max_chars", 500)),
        cta=offer.get("caption_cta") if offer else None)
    media_urls = post.media_urls(ROOT)
    cover_url = post.cover_url(ROOT)

    summary(f"### Post {ref} ({when:%Y-%m-%d %H:%M:%S})\n\n"
            f"- type: **{post.type}**, media: {len(media_urls)}\n"
            f"- hashtags: {' '.join('#' + t for t in tags) or '-'}\n"
            f"- advertised offer: {offer.get('id') if offer else '-'}\n"
            f"- caption length: {len(caption)}\n"
            f"- dry run: **{dry_run}**\n\n```text\n{caption}\n```\n")

    if dry_run:
        reason = "no IG secrets" if not has_credentials() else "dry_run requested"
        summary(f"Dry run ({reason}): nothing was published.")
        for url in media_urls:
            print("media:", url)
        return 0

    assert client is not None
    check_urls(media_urls + ([cover_url] if cover_url else []))
    existing = already_published(client, caption)
    if existing:
        summary(f"Already published, skipping: {existing.get('permalink')}")
        set_output("permalink", existing.get("permalink", ""))
        return 0

    info = publish(client, post, caption, media_urls, cover_url)
    summary(f"✅ Published: {info.get('permalink')}")
    set_output("permalink", info.get("permalink", ""))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / f"published-{ref}.json").write_text(json.dumps(info, indent=2))
    return 0


def due_posts(now_utc, tz_name: str, published: set[str], max_age_h: float = 48) -> list[str]:
    """Post ids with auto_publish: true, timestamp <= now and not older than max_age_h."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(tz_name)
    out = []
    for folder in sorted((ROOT / "posts").glob("post-*")):
        try:
            when = parse_ref(folder.name).replace(tzinfo=tz)
            post = Post.load(folder)
        except PostError as exc:
            log.warning("%s skipped: %s", folder.name, exc)
            continue
        if not post.raw.get("auto_publish") or folder.name in published:
            continue
        if now_utc - timedelta(hours=max_age_h) <= when <= now_utc:
            out.append(folder.name)
    return out


def cmd_due(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    published = set(Path(args.published).read_text().split()) if args.published else set()
    tz_name = load_config().get("timezone", "UTC")
    ids = due_posts(datetime.now(timezone.utc), tz_name, published)
    print("\n".join(ids))
    set_output("due", " ".join(ids))
    return 0


def cmd_refresh_token(args: argparse.Namespace) -> int:
    token = os.environ.get("IG_ACCESS_TOKEN", "")
    if not token:
        raise GraphError("IG_ACCESS_TOKEN is not set")
    data = refresh_long_lived_token(
        token,
        host=os.environ.get("IG_API_HOST") or "graph.facebook.com",
        version=os.environ.get("IG_API_VERSION") or "v26.0",
        app_id=os.environ.get("META_APP_ID"),
        app_secret=os.environ.get("META_APP_SECRET"),
    )
    new = data.get("access_token")
    if not new:
        raise GraphError("Refresh response had no access_token")
    Path(args.out).write_text(new)
    os.chmod(args.out, 0o600)
    days = int(data.get("expires_in", 0)) // 86400 if data.get("expires_in") else "no expiry"
    summary(f"Token refreshed (valid for {days} days).")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .server import serve

    serve(ROOT, args.host, args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="igauto")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login").set_defaults(func=cmd_login)
    sub.add_parser("trends").set_defaults(func=cmd_trends)
    rd = sub.add_parser("render")
    rd.add_argument("ref")
    rd.add_argument("--force", action="store_true")
    rd.set_defaults(func=cmd_render)
    p = sub.add_parser("publish")
    p.add_argument("ref", help="post-YYYYMMDD-HHMMSS")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--skip-trends", action="store_true")
    p.set_defaults(func=cmd_publish)
    du = sub.add_parser("due")
    du.add_argument("--published", help="file with already tagged post ids, one per line")
    du.set_defaults(func=cmd_due)
    r = sub.add_parser("refresh-token")
    r.add_argument("--out", default="new_token.txt")
    r.set_defaults(func=cmd_refresh_token)
    sv = sub.add_parser("serve")
    sv.add_argument("--host", default="0.0.0.0")
    sv.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    sv.set_defaults(func=cmd_serve)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (GraphError, PostError, VideoError) as exc:
        summary(f"❌ {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
