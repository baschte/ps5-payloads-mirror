# PS5 Payloads Mirror

An automated mirror of useful payloads for the jailbroken PlayStation 5 – including a web UI for management, an automatic update scheduler, and an optional publish-to-GitHub workflow.

This project is a **fork/continuation** of [itsPLK/ps5-payloads-mirror](https://github.com/itsPLK/ps5-payloads-mirror) – see [Credits](#credits--thanks) at the end.

## Contents

- [What this project does](#what-this-project-does)
- [Architecture](#architecture)
- [Local setup](#local-setup)
- [Running with Docker](#running-with-docker)
- [Configuration (environment)](#configuration-environment)
- [Working with the mirror](#working-with-the-mirror)
- [Development with OpenSpec](#development-with-openspec)
- [Automation (GitHub Actions)](#automation-github-actions)
- [Available payloads](#available-payloads)
- [Support & Suggestions](#support--suggestions)
- [Credits & Thanks](#credits--thanks)

## What this project does

- Downloads PS5 payloads from GitHub/Git releases (directly or from `.zip`/`.rar` archives) and mirrors them as its own release assets.
- Maintains a `payloads.json` in the [custom repository format](https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md) of PS5 Payload Manager, including titles, descriptions and icons.
- Provides a **web UI** to add, edit, reorder, hide, and manually update payloads.
- Updates payloads automatically via an internal scheduler or a GitHub Action.
- Can optionally commit and push changes back to GitHub automatically ("Publish to GitHub").

## Architecture

| Part | Technology | Purpose |
| --- | --- | --- |
| `mirror_core.py` | Python | Core logic: downloads, versioning, JSON maintenance, locking |
| `mirror_icons.py` | Python (Pillow) | Scales and converts icons to Payload Manager's limits |
| `server/` | FastAPI | Backend API + serving the frontend |
| `web/` | React + TypeScript + Vite + Tailwind v4 | Web UI for managing mirrors |
| `add_payload.py` | Python CLI | Interactively add a new payload |
| `update_payloads.py` | Python CLI | Update all payloads (also used by the GitHub Action) |
| `tests/` | Python `unittest` | Backend tests, run with `python -m unittest` |
| `openspec/` | Spec-Driven Development | Structured change process for new features |

Detailed API reference and architecture description: see [WEBUI.md](WEBUI.md).

## Local setup

**Requirements:** Python ≥ 3.10, Node.js ≥ 20, `git`, optionally the [`gh` CLI](https://cli.github.com/) for release metadata. Sources that ship `.rar` files also need `bsdtar` (included in macOS; `libarchive-tools` on Debian/Ubuntu; already in the Docker image).

```bash
git clone <repo-url>
cd ps5-payloads-mirror
./start.sh
```

`start.sh` automatically handles:
1. Creates a `.venv` (if missing) and installs the backend via `pip install -e .`
2. Installs the frontend dependencies (`npm install` in `web/`)
3. Starts the backend (`uvicorn server.main:app --reload`, port `8000`) and the frontend (`npm run dev`, Vite, port `5173`) in parallel
4. Cleanly stops both processes on `Ctrl+C`

Afterwards:
- Web UI: [http://localhost:5173](http://localhost:5173)
- API directly: [http://localhost:8000](http://localhost:8000)

### Manual setup (without `start.sh`)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
uvicorn server.main:app --reload --port 8000

# in a second terminal
cd web
npm install
npm run dev
```

## Running with Docker

```bash
cp .env.example .env   # adjust as needed
docker compose up -d --build
```

- Builds the frontend (`node:20-slim`) and bundles it with the Python backend (`python:3.12-slim`) into one image.
- The container always listens internally on port `8000`, mapped externally via `PORT` (default `8000`).
- Healthcheck runs against `/api/health`.
- The entire repo is mounted as a volume so data changes (`payloads.json`, Git publish) persist.

## Configuration (environment)

All variables are optional, see [.env.example](.env.example):

| Variable | Purpose |
| --- | --- |
| `GH_TOKEN` | GitHub token for the `gh` CLI (reading release metadata) |
| `PORT` | Host-side port, default `8000` |
| `MIRROR_TITLE` | Fallback collection title, used if none is set in `payloads.json` |
| `MIRROR_AUTH_USER` / `MIRROR_AUTH_PASSWORD` | Enables the login screen for the UI & management API (`/payloads.json` and `/api/health` always stay public). Changing either value signs out all open sessions |
| `MIRROR_COOKIE_SECURE` | Session cookie `Secure` flag: `auto` (default, follows the request scheme), `true`, or `false` |
| `GIT_USERNAME` / `GIT_PASSWORD` | GitHub credentials (personal access token) for "Publish to GitHub" |
| `GIT_AUTHOR_NAME` / `GIT_AUTHOR_EMAIL` | Commit author for automatic pushes |

All four Git variables must be set for the "Publish to GitHub" workflow to work.

## Working with the mirror

**Via the web UI** (recommended): add a payload by GitHub release URL, pick the right file if a release contains several, set a title, description, category and image (upload or URL), adjust visibility/order, trigger a manual update, configure the update scheduler (default: every 4h, adjustable 1–24h).

**Via the CLI:**

```bash
# Interactively add a new payload
python add_payload.py

# Update all payloads (fetches new releases, updates README + payloads.json)
python update_payloads.py
```

### Using it in Payload Manager

Add the direct URL of your `payloads.json` under **Settings → Manage Sources**, e.g.
`https://raw.githubusercontent.com/baschte/ps5-payloads-mirror/main/payloads.json`.
Icons are loaded from `icons.json` next to it.

How updates recognise renamed files, and details on the feed and icons, are described in [WEBUI.md](WEBUI.md).

The full API reference (routes, scheduler, Git endpoints) is in [WEBUI.md](WEBUI.md).

## Development with OpenSpec

New features and larger changes are developed using the **Spec-Driven Development** approach via [OpenSpec](openspec/) – no separate CLI tool required, the workflow runs directly through Claude Code skills/slash commands.

Typical flow:

```text
/opsx:explore   → think through the idea/problem, clarify requirements
/opsx:propose   → generate a change proposal including design & specs
/opsx:apply     → implement the tasks from the change
/opsx:sync      → merge delta specs into the main specs
/opsx:archive   → archive the completed change
```

- Current feature specs live under `openspec/specs/` (e.g. `git-publish`, `mirror-visibility`, `update-scheduler`, `mirror-editing`).
- Completed change proposals are archived under `openspec/changes/archive/`.
- Configuration lives in `openspec/config.yaml` (schema `spec-driven`).

## Automation (GitHub Actions)

The workflow [`.github/workflows/update_mirror.yml`](.github/workflows/update_mirror.yml) runs:

- every 2 hours (cron `0 */2 * * *`),
- on every push to `main`,
- manually via `workflow_dispatch`.

It calls `update_payloads.py`, uploads new assets as GitHub release files (`gh release upload --clobber`), and automatically commits and pushes changes to `payloads.json`, `icons.json` and `README.md`.

## Available payloads

<!-- PAYLOADS_START -->
| Payload | Version | Description | Last Updated | Source | Download |
| --- | --- | --- | --- | --- | --- |
| **CheatRunner** | `v0.18.2` | CheatRunner is a PS5 web launcher and cheat trainer for already-jailbroken PS5 consoles. | `2026-12-27` | [Source](https://github.com/notmaj0r/CheatRunner/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/cheatrunner_v0.18.2.elf) |
| **garlic-savemgr** | `v2.0.24` | PS5 save decrypt/encrypt/browse with embedded web UI. | `2027-01-02` | [Source](https://github.com/earthonion/garlic-savemgr/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/garlic-savemgr_v2.0.24.elf) |
| **ShadowMountPlus** | `1.17beta13b` | A fully automated, background 'Auto-Mounter' payload for Jailbroken PlayStation 5 consoles. | `2026-12-23` | [Source](https://github.com/drakmor/ShadowMountPlus/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/shadowmountplus_1.17beta13b.elf) |
| **ps5debug-NG** | `1.3.5` | PS5 debugger payload - userland TCP wire-protocol server hosted inside SceShellCore. | `2026-12-27` | [Source](https://github.com/OpenSourcereR-dev/ps5debug-NG/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5debug-ng_1.3.5.elf) |
| **onionHEN** | `v1.1.0` | An all-in-one HEN and Toolbox for PlayStation 5 | `2026-12-29` | [Source](https://github.com/aydencharles/onionHEN/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/onionHEN_v1.1.0.elf) |
| **Prospero Manager** | `v1.2.2` | A Web-Based All-In-One homebrew manager for your PlayStation 5! | `2026-12-27` | [Source](https://github.com/notmaj0r/ProsperoMgr/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/prospero-manager_v1.2.2.elf) |
| **PS5 Discord NG** | `1.0.7` | Discord Game Base voice chat and native Go Live streaming | `2026-12-25` | [Source](https://github.com/geodox/ps5-discord-ng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-discord-ng_1.0.7.elf) |
| **Kstuff NG - 14.xx** | `v1.06` | Kstuff for all FW from 14.00 to 14.42 | `2026-12-26` | [Source](https://github.com/EchoStretch/kstuff-ng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/kstuff-ng-14-xx_v1.06.elf) |
| **Kstuff NG** | `v1.06` | Kstuff for all FW up to 13.60 | `2026-12-26` | [Source](https://github.com/EchoStretch/kstuff-ng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/kstuff-ng_v1.06.elf) |
| **OpenLeonidaMenu** | `v0.8.3-menu` | Modmenu for GTA VI | `2027-01-01` | [Source](https://github.com/jamesst20/OpenLeonidaMenu/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/openleonidamenu_v0.8.3-menu.elf) |
| **Elnino Autoloader** | `elnino-v1.0.8` | No description provided. | `2026-12-31` | [Source](https://github.com/eymenhuda/elnino-autoloader/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/elnino-autoloader_elnino-v1.0.8.elf) |
| **Kstuff NG Pharaoh2k** | `v1.06-p2k.5` | Next-generation PS5 kstuff by EchoStretch and the community | `2027-01-01` | [Source](https://github.com/Pharaoh2k/kstuff-ng-p2k/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/kstuff-ng-pharaoh2k_v1.06-p2k.5.elf) |
| **GTAVI FGNG** | `v1.0.1` | No description provided. | `2026-12-31` | [Source](https://github.com/Swordpdf/ps5-fgng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/gtavi-fgng_v1.0.1.elf) |
| **App Dumper** | `v2.10.8` | Allows to dump games up to latest 14.42 Firmware | `2027-01-02` | [Source](https://github.com/zefie/ps5-app-dumper/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/app-dumper_v2.10.8.elf) |
| **nexHEN** | `v2.00` | a native toolbox, instant plugins and everything else you need, on both consoles. | `2027-01-02` | [Source](https://github.com/ItsJokerZz/nexHEN/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/nexhen_v2.00.elf) |
| **Webkit Autoloader** | `v0.9.1` | An automated payload loader for exploited PS5 consoles | `2026-12-29` | [Source](https://github.com/itsPLK/ps5-webkit-autoloader/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-webkit-autoloader_v0.9.1.elf) |
| **ps5-web-file-manager** | `v1.19` | A file manager for PS5 with a web UI. | `2026-12-30` | [Source](https://github.com/owendswang/ps5-web-file-manager/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-web-file-manager_v1.19.elf) |
| **nanoDNS** | `0.4a` | Playstation 5 DNS proxy server | `2026-12-24` | [Source](https://github.com/drakmor/nanoDNS/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/nanodns_0.4a.elf) |
| **ps5-pkg-manager** | `v1.5.2` | A clean and intuitive package manager for PS5 | `2026-12-28` | [Source](https://github.com/itsPLK/ps5-pkg-manager/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-pkg-manager_v1.5.2.elf) |
| **ps5upload** | `v14.0.26` | Send games, apps and homebrew to a jailbroken PS5, and manage the console from your computer, phone or browser. | `2027-01-01` | [Source](https://github.com/phantomptr/ps5upload/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5upload_v14.0.26.elf) |
<!-- PAYLOADS_END -->

## Support & Suggestions

If you have suggestions for a new payload to be added, or run into an issue with one, please report it in the [Issues section](https://github.com/itsPLK/ps5-payloads-mirror/issues/new).

## Credits & Thanks

This project is based on the original [ps5-payloads-mirror by itsPLK](https://github.com/itsPLK/ps5-payloads-mirror). A big thank you to itsPLK for the original idea and foundation of this mirror – and to all the payload developers in the PS5 homebrew community, without whom this mirror wouldn't exist. 🙏
