"""Trend analysis: hashtag top media and benchmark accounts via the Graph API."""

from __future__ import annotations

import json
import logging
import re
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .graph import GraphClient, GraphError
from .post import normalize_tag

log = logging.getLogger(__name__)

# Instagram allows 30 unique hashtag searches per 7 days; stay well below.
MAX_HASHTAG_QUERIES = 10


def engagement(media: dict[str, Any]) -> int:
    return int(media.get("like_count") or 0) + int(media.get("comments_count") or 0)


def hook_of(caption: str | None) -> str:
    """First non-empty line of a caption: the hook."""
    for line in (caption or "").splitlines():
        line = line.strip()
        if line:
            return line[:140]
    return ""


def hashtags_in(caption: str | None) -> list[str]:
    return [normalize_tag(t) for t in re.findall(r"#\w+", caption or "")]


def summarize_media(items: list[dict[str, Any]]) -> dict[str, Any]:
    if not items:
        return {"count": 0}
    eng = [engagement(m) for m in items]
    by_type: dict[str, list[int]] = {}
    for m in items:
        by_type.setdefault(m.get("media_type", "UNKNOWN"), []).append(engagement(m))
    top = sorted(items, key=engagement, reverse=True)[:5]
    return {
        "count": len(items),
        "median_engagement": statistics.median(eng),
        "mean_engagement": round(statistics.fmean(eng), 1),
        "media_types": {k: {"count": len(v), "median_engagement": statistics.median(v)}
                        for k, v in sorted(by_type.items())},
        "top_posts": [
            {"permalink": m.get("permalink"), "engagement": engagement(m),
             "media_type": m.get("media_type"), "hook": hook_of(m.get("caption"))}
            for m in top
        ],
    }


def analyze(client: GraphClient, hashtags: list[str], accounts: list[str]) -> dict[str, Any]:
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hashtags": {},
        "accounts": {},
        "co_hashtags": [],
        "recommended_hashtags": [],
        "notes": [],
    }
    if not client.supports_discovery:
        report["notes"].append(
            "Hashtag search and business discovery need Facebook Login (IG_API_HOST="
            "graph.facebook.com). Skipped."
        )
        return report

    co = Counter()
    for tag in [normalize_tag(t) for t in hashtags][:MAX_HASHTAG_QUERIES]:
        try:
            hid = client.hashtag_id(tag)
            items = client.hashtag_media(hid, "top_media") if hid else []
        except GraphError as exc:
            log.warning("hashtag #%s: %s", tag, exc)
            report["notes"].append(f"#{tag}: {exc}")
            continue
        report["hashtags"][tag] = summarize_media(items)
        for m in items:
            co.update(t for t in set(hashtags_in(m.get("caption"))) if t != tag)

    for username in accounts:
        try:
            bd = client.business_discovery(username)
        except GraphError as exc:
            log.warning("account @%s: %s", username, exc)
            report["notes"].append(f"@{username}: {exc}")
            continue
        media = (bd.get("media") or {}).get("data", [])
        summary = summarize_media(media)
        followers = bd.get("followers_count") or 0
        if followers and media:
            summary["engagement_rate_pct"] = round(
                100 * statistics.fmean(engagement(m) for m in media) / followers, 2)
        summary["followers"] = followers
        summary["media_count"] = bd.get("media_count")
        report["accounts"][username] = summary

    report["co_hashtags"] = co.most_common(20)
    report["recommended_hashtags"] = recommend_hashtags(report)
    return report


def recommend_hashtags(report: dict[str, Any], limit: int = 10) -> list[str]:
    """Rank analysed hashtags by median engagement of their top media."""
    ranked = sorted(
        ((tag, s.get("median_engagement", 0)) for tag, s in report.get("hashtags", {}).items()
         if s.get("count")),
        key=lambda x: x[1], reverse=True,
    )
    return [t for t, _ in ranked][:limit]


def to_markdown(report: dict[str, Any]) -> str:
    lines = [f"# Instagram trend report ({report['generated_at']})", ""]
    if report.get("recommended_hashtags"):
        lines += ["**Recommended hashtags:** " +
                  " ".join(f"#{t}" for t in report["recommended_hashtags"]), ""]
    if report.get("hashtags"):
        lines += ["## Hashtags (top media)", "",
                  "| Hashtag | Sampled | Median eng. | Best format | Top hook |",
                  "|---|---|---|---|---|"]
        for tag, s in report["hashtags"].items():
            types = s.get("media_types", {})
            best = max(types, key=lambda k: types[k]["median_engagement"]) if types else "-"
            hook = s["top_posts"][0]["hook"].replace("|", "/") if s.get("top_posts") else ""
            lines.append(f"| #{tag} | {s['count']} | {s.get('median_engagement', 0)} | {best} | {hook} |")
        lines.append("")
    if report.get("accounts"):
        lines += ["## Benchmark accounts", "",
                  "| Account | Followers | Eng. rate % | Best format | Top hook |",
                  "|---|---|---|---|---|"]
        for user, s in report["accounts"].items():
            types = s.get("media_types", {})
            best = max(types, key=lambda k: types[k]["median_engagement"]) if types else "-"
            hook = s["top_posts"][0]["hook"].replace("|", "/") if s.get("top_posts") else ""
            lines.append(f"| @{user} | {s.get('followers', 0)} | {s.get('engagement_rate_pct', '-')} | {best} | {hook} |")
        lines.append("")
    if report.get("co_hashtags"):
        lines += ["## Hashtags that appear next to ours", "",
                  ", ".join(f"#{t} ({n})" for t, n in report["co_hashtags"]), ""]
    if report.get("notes"):
        lines += ["## Notes", ""] + [f"- {n}" for n in report["notes"]] + [""]
    return "\n".join(lines)


def save(report: dict[str, Any], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = report["generated_at"][:10].replace("-", "")
    (out_dir / "latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = out_dir / f"trends-{stamp}.md"
    md.write_text(to_markdown(report), encoding="utf-8")
    return md
