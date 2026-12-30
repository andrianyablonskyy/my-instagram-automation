# One-time setup

The automation uses the **official Instagram Graph API**. It never stores or uses your
Instagram password: password-based bots break Instagram's terms, trip 2FA and "suspicious
login" checks, and can get the account restricted. "Login" in the workflow means verifying
an API access token stored in GitHub Secrets.

## 1. Prepare the Instagram account

1. Instagram app → Settings → *Account type and tools* → **Switch to professional account**
   (Creator or Business).
2. Create a Facebook Page for your consulting brand (or use an existing one) and link the
   Instagram account to it (Page settings → *Linked accounts* → Instagram).

## 2. Create the Meta app

1. Go to <https://developers.facebook.com/apps> → **Create app** → type *Business*.
2. Add the Instagram use case / product with **Facebook Login** (needed for trend analysis).
3. Request these permissions: `instagram_basic`, `instagram_content_publish`,
   `pages_show_list`, `pages_read_engagement`, `business_management`.
   Hashtag search also needs the *Instagram Public Content Access* feature. While the app is
   in development mode everything works for accounts that have a role on the app (you).

## 3. Get a token and your Instagram user id

**Recommended: a System User token that doesn't expire.**
Meta Business Suite → Settings → Users → *System users* → Add → assign the app and the
Instagram account/Page as assets → *Generate token* with the permissions above.

**Alternative: a long-lived user token (60 days).**
Graph API Explorer → select your app → *Generate Access Token* with the permissions above →
exchange it for a long-lived token:

```bash
curl -G "https://graph.facebook.com/v26.0/oauth/access_token" \
  -d grant_type=fb_exchange_token -d client_id=APP_ID -d client_secret=APP_SECRET \
  -d fb_exchange_token=SHORT_LIVED_TOKEN
```

The `token-refresh.yml` workflow then refreshes it monthly.

**Find `IG_USER_ID`** (the Instagram business account id, not your username):

```bash
curl -G "https://graph.facebook.com/v26.0/me/accounts" -d access_token=TOKEN          # -> PAGE_ID
curl -G "https://graph.facebook.com/v26.0/PAGE_ID" \
  -d fields=instagram_business_account -d access_token=TOKEN                        # -> IG_USER_ID
```

## 4. Add GitHub secrets and variables

Repository → Settings → *Secrets and variables* → Actions.

| Name | Kind | Required | Value |
|---|---|---|---|
| `IG_ACCESS_TOKEN` | Secret | yes | Token from step 3 |
| `IG_USER_ID` | Secret | yes | Instagram business account id |
| `IG_MESSAGING_TOKEN` | Secret | for auto-reply | Instagram Login token, see [`autoreply.md`](autoreply.md) |
| `META_APP_ID` | Secret | for token refresh | App id |
| `META_APP_SECRET` | Secret | for token refresh | App secret |
| `GH_SECRETS_PAT` | Secret | for token refresh | Fine-grained PAT, this repo, *Secrets: read and write* |
| `ELEVENLABS_API_KEY` | Secret | for your voice | ElevenLabs API key |
| `ELEVENLABS_VOICE_ID` | Secret | for your voice | Id of your cloned voice |
| `ELEVENLABS_MODEL_ID` | Variable | no | Default `eleven_multilingual_v2` (works for Ukrainian, English and more) |
| `IG_API_HOST` | Variable | no | `graph.facebook.com` (default) or `graph.instagram.com` |
| `IG_API_VERSION` | Variable | no | Default `v26.0` |
| `MEDIA_BASE_URL` | Variable | no | Public base URL for media if the repo is private |

**Instagram Login instead of Facebook Login?** Set `IG_API_HOST=graph.instagram.com` and use a
token with `instagram_business_basic` + `instagram_business_content_publish`. No Facebook Page
is needed, but hashtag search and competitor discovery are not available, so trend analysis is
skipped and `fallback_hashtags` from `config/brand.yml` are used.

## 5. Your voice for the videos

Pick one:

- **Fully automatic (recommended):** create an ElevenLabs account (voice cloning needs a paid
  plan), *Voices → Add voice → Instant/Professional voice clone*, upload 1-3 minutes of clean
  recordings of yourself. Copy the voice id and an API key into the secrets above. Every
  video's `say:` lines are then spoken in your voice, with word-level subtitle timing.
- **Your own recordings:** record each scene (`scene1.mp3`, ...), put the files in the post
  folder, set `audio:` per scene and `voice: files`. Subtitles are timed to the recording.
- **Silent:** with no voice the video still renders with animated text and subtitles
  (useful for previews; CI renders this way).

Optional background music: add `music: music.mp3` under `video:` (use royalty-free tracks).

## 6. Test

1. Actions → *Publish Instagram post* → *Run workflow* with `ref_name=post-20261230-180000`
   and **dry run** checked. The job summary shows the login result, trend report and the
   final caption.
2. Actions → *Weekly Instagram trend report* → *Run workflow*.
3. Publish for real by creating the tag:
   `git tag post-20261230-180000 && git push origin post-20261230-180000`.

Rendered videos are pushed to a `media` branch so Instagram can download them from a public
URL. Preview renders from CI are attached to each workflow run as artifacts.

## Limits worth knowing

- Instagram caps API publishing per account per rolling 24 hours; the login step prints your
  current quota usage.
- Hashtag search: 30 unique hashtags per 7 days. `config/brand.yml` lists 8 and the code uses
  at most 10.
- Images must be JPEG; carousels 2-10 items; Reels 9:16 MP4 (H.264/AAC).
- Media URLs must be publicly reachable. With a public repo the workflow uses
  `raw.githubusercontent.com/<repo>/<commit>/...`.

## Server (optional)

An always-on Docker server at `inst.yablonskyy.com` (for webhooks and public media) is
deployed automatically from `main`. Setup: [`docs/server.md`](server.md).
