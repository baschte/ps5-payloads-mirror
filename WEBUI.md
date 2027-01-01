# Web UI

A small React + FastAPI app to manage the mirror from the browser: **add**,
**update** (single or all), and **remove** mirrored payloads. All actions are
local — they edit `payloads.json`, `icons.json`, the `payloads/` directory and `README.md`.
Publishing to GitHub Releases stays the job of the existing daily GitHub Action.

## Architecture

- **`mirror_core.py`** — reusable, non-interactive logic (shared by the CLI scripts and the API).
- **`mirror_icons.py`** — turns an uploaded image or URL into an icon within Payload Manager's limits (needs Pillow; only loaded when an icon is set).
- **`server/main.py`** — FastAPI backend; also serves the built frontend.
- **`web/`** — Vite + React + TypeScript frontend, styled with **Tailwind CSS v4** (CSS-first `@theme` tokens) and bundled Fontsource fonts (Bricolage Grotesque / Hanken Grotesk / JetBrains Mono) so it works fully offline. Includes a **light/dark mode** toggle (persisted to `localStorage`, respects the OS preference, no flash on load) driven by `.dark` CSS-variable overrides.

The CLI scripts (`add_payload.py`, `update_payloads.py`) and the GitHub Action
keep working unchanged — they now just call into `mirror_core`.

## Scheduler

An in-process scheduler runs a full update automatically. It lives inside the
FastAPI process (a single asyncio task), so no external cron is needed — it fits
the single-container deployment. Defaults: **enabled, every 4 hours**. The
interval is adjustable **1–24 hours** from the UI ("Automatic updates" panel)
and persisted to `scheduler_config.json` so it survives restarts. Scheduled and
manual operations are serialized via a shared lock, and `payloads.json` is
written atomically, so concurrent runs can never corrupt or drop entries.

## How updates find the right file

A mirror remembers the file you chose. Later releases are matched **ignoring
version numbers, the release tag and build hashes**, so
`OpenLeonidaMenu-v0.8.0-7f296527.elf` is followed by
`OpenLeonidaMenu-v0.8.1-f03d22a82.elf`, but never by the `-base.elf` variant.
The same applies to files inside `.zip` and `.rar` archives.

If the latest release doesn't contain the file, the last 30 releases are
searched. An older release never replaces a newer one. Each check ends as:

| Status | Meaning |
| --- | --- |
| `updated` | A new version was downloaded |
| `current` | Nothing to do |
| `attention` | The file wasn't found, several files match, the source or download failed, or a newer version exists without this file |

Mirrors needing attention are listed with the reason in the "Automatic updates"
panel. Usually upstream renamed the file: open **Edit → Change file…** once.

`.rar` archives are unpacked with `bsdtar`: included in macOS and the Docker
image, otherwise install `libarchive-tools` (Debian/Ubuntu). Encrypted and
multi-part archives are not supported.

## Published feed

`payloads.json` follows the
[custom repository format](https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md)
of PS5 Payload Manager:

```json
{
  "name": "Baschtes PS5 Payloads",
  "icons_url": "icons.json",
  "payloads": [
    {
      "id": "kstuff-ng-14-xx",
      "name": "Kstuff NG - 14.xx",
      "filename": "kstuff-ng-14-xx_v1.06.elf",
      "version": "v1.06",
      "icon_key": "71724aa9…"
    }
  ]
}
```

(Shortened; items also carry `url`, `description`, `category`, `last_update`,
`checksum`, `source` and a few fields this app needs itself.)

- **`id`** is set when a mirror is added and never changes, because Payload
  Manager ties installed copies, favorites and autoload to it. The management
  API calls it `name`.
- **`name`** is the title you can edit at any time (`title` in the API).
- Editing a title or source therefore never renames the id or the file. To get a
  different id, remove the mirror and add it again.

**Changed from earlier versions:** the feed's `title` field is gone (read `name`),
and `name` is no longer an identifier (read `id`). Old files are converted
automatically on the next write.

### Images

Upload a PNG, JPEG, WebP, GIF or SVG (up to 5 MB), or enter an image URL, a
GitHub file link or `@github-user` for an avatar. The image is fetched once,
scaled to at most 128×128 and stored as PNG or JPEG of at most 12,000 characters
(the format allows 12,288). SVGs are kept as they are and must fit that limit,
about 9 KB.

Images are published in `icons.json`. Those used only by hidden mirrors stay in
the git-ignored `hidden_icons.json`.

## Authentication (optional)

The UI and the management API can be protected with a login screen. Set **both**
env vars to enable it:

```
MIRROR_AUTH_USER=admin
MIRROR_AUTH_PASSWORD=change-me
```

Signing in posts the credentials to `POST /api/auth/login`, which returns a
short-lived signed token in an `HttpOnly`, `SameSite=Lax` cookie. The session is
**sliding**: it is renewed while you use the app and expires after 8 idle hours.
`POST /api/auth/logout` ends it; `GET /api/auth/me` reports it.

- **Protected**: `/api/*` (except the paths below), plus `/docs`, `/redoc` and
  `/openapi.json`.
- **Always public**, even with auth on: `GET /payloads.json` and
  `GET /icons.json` (the read-only feed), `GET /api/health` (so the container healthcheck keeps working),
  `/api/auth/*`, and the frontend shell (`/`, `/assets/*`) — the login screen
  has to be able to render before you have any credentials, so the JS bundle is
  served unauthenticated. It contains no secrets.
- When the vars are empty/unset, everything stays open (default) and no login
  screen or sign-out button appears.

Details worth knowing:

- **No separate secret to configure.** The token signing key is derived from
  `MIRROR_AUTH_USER` + `MIRROR_AUTH_PASSWORD`, so sessions survive a container
  restart — but changing either value signs everybody out immediately.
- **`MIRROR_COOKIE_SECURE`** (`auto` | `true` | `false`, default `auto`) decides
  whether the cookie gets the `Secure` flag. `auto` sets it whenever the request
  arrived over HTTPS, which keeps the login working both behind an HTTPS reverse
  proxy and via direct `http://host:PORT` access on a LAN. Set it to `true` only
  if the app is reachable exclusively over HTTPS — over plain HTTP the browser
  silently drops a `Secure` cookie and the login appears to do nothing.
- **Behind a reverse proxy** (nginx-proxy-manager, Traefik, …), uvicorn only
  honours `X-Forwarded-Proto` from senders it trusts, and defaults to
  `127.0.0.1`. `docker-compose.yml` therefore sets `FORWARDED_ALLOW_IPS: "*"`;
  without it `auto` never sees the HTTPS and the cookie loses its `Secure` flag.
- **Failed logins are throttled** by a progressive delay (up to 5 s) rather than
  a lockout, so brute force is slowed down but nobody can lock you out.
- Because cookies are per-origin, `https://mirror.example.com` and
  `http://192.168.1.10:8000` hold independent sessions.
- Adding `PyJWT` means an upgrade needs `docker compose up -d --build` — pulling
  or restarting the old image is not enough.

## Publish to GitHub (optional)

A **Publish** button commits `payloads.json`, `icons.json` and `README.md`, runs `git pull
--rebase`, then pushes — so you can persist edits made in the UI straight to the
GitHub repo. Enable it by setting **all four** env vars:

```
GIT_USERNAME=your-github-user
GIT_PASSWORD=ghp_xxx          # a GitHub PAT with repo write access (NOT your password)
GIT_AUTHOR_NAME=Your Name
GIT_AUTHOR_EMAIL=you@example.com
```

Requirements & behaviour:
- The container needs the **full git working tree**, so `docker-compose.yml`
  bind-mounts the whole repo (`.:/app`). The built frontend lives at
  `/opt/web/dist` in the image, so the mount doesn't hide it.
- Always runs `git pull --rebase <branch>` before pushing; on conflict it does
  `git rebase --abort` and returns an error (never a force-push).
- The token is passed to git via a one-shot credential helper from the
  environment — never written to disk, never in argv, never in the remote URL,
  and any git output is scrubbed of it before reaching the client.
- The endpoint sits behind the login above. Use HTTPS in production.
- When the four vars aren't set (or it isn't a git repo), the button is hidden.

### Auto-publish

When publishing is configured, every change to `payloads.json` — whether made
manually in the UI or found by the scheduler — automatically triggers a commit &
push **after a short debounce window** (default 60s). Several changes inside the
window coalesce into a single publish. The manual **Publish** button still works
as an immediate override.

Tune it with env vars (both optional):

```
AUTO_PUBLISH_DELAY_SECONDS=60   # debounce window in seconds (default 60)
AUTO_PUBLISH_ENABLED=0          # set to 0/false to disable auto-publish entirely
```

The publish runs under the same data lock as the manual one, so it never
overlaps an in-flight edit or scheduled update. `GET /api/git/auto-publish`
reports its state.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/payloads` | List all mirrors |
| `POST` | `/api/payloads` | Add a mirror `{url, title?, description?, category?, icon?, asset_name?, extract_file?}` |
| `PUT` | `/api/payloads/{name}` | Edit a mirror (same fields; omitted = unchanged, `""` = clear) |
| `POST` | `/api/payloads/{name}/update` | Update one mirror; returns `status` (see above) |
| `POST` | `/api/payloads/update-all` | Update every mirror |
| `DELETE` | `/api/payloads/{name}` | Remove a mirror (local file + JSON) |
| `GET` | `/api/scheduler` | Scheduler status (enabled, interval, last/next run, mirrors needing attention) |
| `PUT` | `/api/scheduler` | Set `{enabled, interval_hours}` (1–24) |
| `POST` | `/api/scheduler/run-now` | Trigger an update immediately |
| `GET` | `/api/git/status` | Whether the Publish button is enabled |
| `POST` | `/api/git/push` | Commit payloads.json, icons.json + README.md, rebase, push |
| `GET` | `/api/git/auto-publish` | Auto-publish status (enabled, delay, pending, last result) |

## Run locally (dev)

Two terminals:

```bash
# 1. Backend (with hot reload) — needs `gh auth login` for github.com sources
python -m venv .venv && .venv/bin/pip install -e .
.venv/bin/fastapi dev server/main.py        # http://localhost:8000

# 2. Frontend dev server (proxies /api -> :8000)
cd web && npm install && npm run dev         # http://localhost:5173
```

Run the backend tests with `.venv/bin/python -m unittest`.

## Run as a single container

### Docker Compose (recommended)

```bash
cp .env.example .env          # set GH_TOKEN (and optionally PORT)
docker compose up -d --build  # build + start in the background
docker compose logs -f        # follow logs
docker compose down           # stop & remove
```

The UI is then on `http://localhost:8000` (or `PORT`). `docker-compose.yml`
bind-mounts `payloads.json`, `README.md` and `payloads/` so the mirror data
persists on the host across rebuilds, and adds a `/api/health` healthcheck +
`restart: unless-stopped`.

### Upgrading to the Payload Manager feed format

An old server process would misread the new file format, so the order matters:

1. Stop the container: `docker compose down`
2. Push the new code. The GitHub Action converts `payloads.json` on its next run.
3. Pull on the host: `git pull`
4. Rebuild and start: `docker compose up -d --build`

To roll back, stop the container, revert the code and restore `payloads.json`
from the last commit before the change.

### Plain Docker

```bash
docker build -t ps5-payloads-mirror .
docker run -p 8000:8000 -e GH_TOKEN=<your_github_token> ps5-payloads-mirror
```

`GH_TOKEN` (or `GITHUB_TOKEN`) is needed so the `gh` CLI can read release
metadata from github.com. Non-GitHub hosts (e.g. Gitea) are reached directly.
