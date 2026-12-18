# Posts

Each post is a folder named `post-YYYYMMDD-HHMMSS` with a `post.yml` and its media.
Creating a **branch or tag with the same name** publishes it
(`.github/workflows/publish.yml`).

```bash
python scripts/new_post.py --type reel            # or carousel / image
PYTHONPATH=src python -m igauto render post-...   # optional local preview (needs ffmpeg)
python scripts/render_slides.py posts/post-...    # text slides -> JPEG (carousels)
git add posts && git commit -m "Add post" && git push
git tag post-... && git push origin post-...      # publish
```

`post.yml` fields:

| Field | Meaning |
|---|---|
| `type` | `image`, `carousel` (2-10 items) or `reel` |
| `caption` | Light, funny, first line is the hook. **Max 500 characters** including the offer CTA and hashtags (configurable as `caption_max_chars` in `config/brand.yml`). Use `|` block style so `#` isn't read as a YAML comment |
| `ad` | Offer to advertise: id from `config/brand.yml`, `auto` (rotate, default) or `none` |
| `video` | Reels only: `voice`, `label`, `ad`, `music`, `scenes` (`show` = on-screen text, `say` = voiceover line, `audio` = recording, `visual` = animated infographic: counter, devices, bars, checklist, flow, slots, stamp; see `src/igauto/visuals.py`). Rendered to `media[0]` if that file is missing |
| `media` | File names in the folder (or full https URLs) |
| `hashtags` | Hashtags always used |
| `auto_hashtags` | Add best hashtags from the trend analysis (default `true`) |
| `max_hashtags` | Total cap (default 5) |
| `cover` | Reel cover image (optional) |
| `share_to_feed` | Reel also in the grid (default `true`) |
| `auto_publish` | `true` = published automatically at the folder's time by `schedule.yml` (timezone from `config/brand.yml`); default: only when you create the tag |
| `dry_run` | `true` = build everything, don't publish |
| `slides` | `title`/`body` pairs rendered by `scripts/render_slides.py` |

If the same caption was already published in the last 25 posts, the workflow skips it, so
re-running a job doesn't double-post.
