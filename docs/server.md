# Server: inst.yablonskyy.com (AWS, Docker)

An always-on server for the parts that GitHub Actions can't host, such as the comment → DM
auto-reply.

- Container `app` (`docker compose` in `/opt/igauto`): `python -m igauto serve` on
  `127.0.0.1:8010`, with `/healthz`, public post media at `/posts/<id>/<file>`, and the
  **post calendar dashboard** at <https://inst.yablonskyy.com/> behind a login.
- The server's existing **Apache** owns ports 80/443 (it also serves other sites and n8n).
  [`deploy/apache-site.sh`](../deploy/apache-site.sh) adds the vhost
  `/etc/apache2/sites-available/inst.yablonskyy.com.conf` in the same style as the other
  sites: Let's Encrypt via webroot `/var/www/letsencrypt`, HTTP → HTTPS redirect,
  TLS 1.2/1.3, security headers, reverse proxy to the container. It runs on every deploy, is a
  no-op when nothing changed, and restores the old config if `apache2ctl configtest` fails.
  Certificates are renewed by certbot's timer; a deploy hook reloads Apache afterwards.

Every push to `main` runs [`deploy.yml`](../.github/workflows/deploy.yml): tests → build the
image → push it to `ghcr.io/andrianyablonskyy/my-instagram-automation` → SSH to
`ubuntu@inst.yablonskyy.com` → `docker compose pull && up -d` in `/opt/igauto` → Apache vhost and certificate → check
`https://inst.yablonskyy.com/healthz` reports the new commit. It can also be started by hand:
Actions → *Deploy to server* → *Run workflow*.

## One-time setup

### 1. DNS and AWS

- DNS: an `A` record `inst.yablonskyy.com` → the instance's **Elastic IP** (a plain public IP
  changes when the instance is stopped).
- Security group, inbound: `22/tcp` (SSH, the GitHub runners use changing IPs),
  `80/tcp` and `443/tcp` (Let's Encrypt needs 80).
- The deploy needs passwordless `sudo` for `ubuntu` (default on AWS images), Apache and
  certbot (already on the server). Docker is installed by the deploy if it's missing.

### 2. A deploy SSH key

Use a separate key just for GitHub, not your personal one:

```bash
ssh-keygen -t ed25519 -N "" -C "github-deploy" -f igauto_deploy
ssh-copy-id -i igauto_deploy.pub ubuntu@inst.yablonskyy.com      # or append the .pub line
                                                                # to ~ubuntu/.ssh/authorized_keys
ssh-keyscan -H inst.yablonskyy.com > known_hosts                # pins the server's host key
```

### 3. GitHub secrets and variables

Repository → Settings → *Secrets and variables* → Actions:

| Name | Kind | Required | Value |
|---|---|---|---|
| `SSH_PRIVATE_KEY` | Secret | yes | Contents of `igauto_deploy` (the private key) |
| `DEPLOY_KNOWN_HOSTS` | Secret | recommended | Contents of `known_hosts` from step 2 |
| `APP_PORT` | Variable | no | Local port of the container, default `8010` |
| `DASHBOARD_PASSWORD` | Secret | for the dashboard | Login password. Without it the login is disabled. No `'` in it |
| `DASHBOARD_USER` | Variable | no | Login name, default `andrian` |
| `SESSION_SECRET` | Secret | no | Key that signs login cookies; if empty, one is generated on the server and kept |
| `DEPLOY_HOST` | Variable | no | Default `inst.yablonskyy.com` |
| `DEPLOY_USER` | Variable | no | Default `ubuntu` |

`IG_ACCESS_TOKEN`, `IG_USER_ID`, `IG_API_HOST` and `IG_API_VERSION` (already set for
publishing) are copied into `/opt/igauto/.env` on the server (mode 600) on each deploy, so the
server always has the current token after `token-refresh.yml` runs and the next deploy.

The image goes to GitHub Container Registry with the workflow's own token; no extra secret is
needed. The server logs in only for the pull and logs out again.

### 4. First deploy

Merge to `main` or run *Deploy to server* by hand. Then open
<https://inst.yablonskyy.com/healthz>; it shows `{"status": "ok", "version": "<commit>"}`.

## Dashboard

<https://inst.yablonskyy.com/> redirects to `/login`. After login it shows the post calendar
(month view, profile grid preview, slides/scenes, caption, offer, auto-publish state) built
from `posts/` and `config/brand.yml` in the deployed image, so it reflects `main` as of the
last deploy. Sessions last 7 days (HttpOnly, Secure, SameSite=Lax cookie). After 5 wrong
passwords from one address, login is blocked for 15 minutes. Changing `DASHBOARD_PASSWORD`
does not end existing sessions; changing `SESSION_SECRET` (or deleting the `data` volume,
which also holds the record of accounts) does.

The *Акаунти* page (`/contacts`) lists who commented or wrote to Direct and holds the
auto-reply switch: [`autoreply.md`](autoreply.md).

## Optional: serve post media from the server

Instagram must download media from a public URL. To use the server instead of the `media`
branch on GitHub, set the repository **variable** `MEDIA_BASE_URL=https://inst.yablonskyy.com`.
Only JPEG, PNG, MP4 and SRT files under `posts/post-*/` are served; `post.yml` and everything
else return 404.

Caveat: the image only holds files committed to `main`. With `MEDIA_BASE_URL` set,
`publish.yml` skips the upload to the `media` branch, so a Reel rendered during publishing
would 404. Set this variable only once every post's media (including rendered `.mp4`) is
committed, or once the server renders posts itself.

## Day-to-day

```bash
ssh ubuntu@inst.yablonskyy.com
cd /opt/igauto
docker compose ps
docker compose logs -f app
docker compose restart app
```

Roll back: Actions → *Deploy to server* → *Run workflow* on an older commit, or on the server
set `IMAGE=ghcr.io/andrianyablonskyy/my-instagram-automation:<old sha>` in `.env` and run
`docker compose up -d` (the old image must still be in the registry).
