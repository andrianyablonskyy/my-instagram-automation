# Server: inst.yablonskyy.com (AWS, Docker)

An always-on server for the parts that GitHub Actions can't host (for example a webhook
receiver for comment → DM automation). It runs two containers:

| Container | What it does |
|---|---|
| `app` | `python -m igauto serve`: `/healthz` and public post media at `/posts/<id>/<file>` |
| `caddy` | HTTPS for `inst.yablonskyy.com` (free Let's Encrypt certificate), proxies to `app` |

Every push to `main` runs [`deploy.yml`](../.github/workflows/deploy.yml): tests → build the
image → push it to `ghcr.io/andrianyablonskyy/my-instagram-automation` → SSH to
`ubuntu@inst.yablonskyy.com` → `docker compose pull && up -d` in `/opt/igauto` → check
`https://inst.yablonskyy.com/healthz` reports the new commit. It can also be started by hand:
Actions → *Deploy to server* → *Run workflow*.

## One-time setup

### 1. DNS and AWS

- DNS: an `A` record `inst.yablonskyy.com` → the instance's **Elastic IP** (a plain public IP
  changes when the instance is stopped).
- Security group, inbound: `22/tcp` (SSH, the GitHub runners use changing IPs),
  `80/tcp` and `443/tcp` (HTTP/HTTPS, Caddy needs 80 to get the certificate).
- Ubuntu 22.04 or 24.04. Docker is installed by the first deploy (the `ubuntu` user has
  passwordless `sudo` on AWS images), so nothing else is needed on the machine.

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
