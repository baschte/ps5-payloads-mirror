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

- Downloads PS5 payloads from GitHub/Git releases and mirrors them as its own release assets.
- Maintains a `payloads.json` with name, version, description, source, and download link.
- Provides a **web UI** to add, edit, reorder, hide, and manually update payloads.
- Updates payloads automatically via an internal scheduler or a GitHub Action.
- Can optionally commit and push changes back to GitHub automatically ("Publish to GitHub").

## Architecture

| Part | Technology | Purpose |
| --- | --- | --- |
| `mirror_core.py` | Python | Core logic: downloads, versioning, JSON maintenance, locking |
| `server/` | FastAPI | Backend API + serving the frontend |
| `web/` | React + TypeScript + Vite + Tailwind v4 | Web UI for managing mirrors |
| `add_payload.py` | Python CLI | Interactively add a new payload |
| `update_payloads.py` | Python CLI | Update all payloads (also used by the GitHub Action) |
| `openspec/` | Spec-Driven Development | Structured change process for new features |

Detailed API reference and architecture description: see [WEBUI.md](WEBUI.md).

## Local setup

**Requirements:** Python ≥ 3.10, Node.js ≥ 20, `git`, optionally the [`gh` CLI](https://cli.github.com/) for release metadata.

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

**Via the web UI** (recommended): add a payload by GitHub release URL, pick the right file if a release contains multiple `.elf` files, adjust title/visibility/order, trigger a manual update, configure the update scheduler (default: every 4h, adjustable 1–24h).

**Via the CLI:**

```bash
# Interactively add a new payload
python add_payload.py

# Update all payloads (fetches new releases, updates README + payloads.json)
python update_payloads.py
```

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

It calls `update_payloads.py`, uploads new assets as GitHub release files (`gh release upload --clobber`), and automatically commits and pushes changes to `payloads.json` and `README.md`.

## Available payloads

<!-- PAYLOADS_START -->
| Payload | Version | Description | Last Updated | Source | Download |
| --- | --- | --- | --- | --- | --- |
| **cheatrunner** | `v0.18.1` | CheatRunner is a PS5 web launcher and cheat trainer for already-jailbroken PS5 consoles. | `2026-11-03` | [Source](https://github.com/notmaj0r/CheatRunner/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/cheatrunner_v0.18.1.elf) |
| **ps5-bar-tool-all** | `v0.4` | PS5 implements a feature called "Backup and Restore" (BAR) to allow users to move or save user data and application information. | `2026-10-01` | [Source](https://github.com/c0w-ar/ps5-bar-tool/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-bar-tool-all_v0.4.elf) |
| **ps5-bar-tool-info** | `v0.4` | PS5 implements a feature called "Backup and Restore" (BAR) to allow users to move or save user data and application information. | `2026-10-01` | [Source](https://github.com/c0w-ar/ps5-bar-tool/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-bar-tool-info_v0.4.elf) |
| **ps5-bar-tool-savedata** | `v0.4` | PS5 implements a feature called "Backup and Restore" (BAR) to allow users to move or save user data and application information. | `2026-10-01` | [Source](https://github.com/c0w-ar/ps5-bar-tool/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-bar-tool-savedata_v0.4.elf) |
| **ps5-bar-tool-main-segment** | `v0.4` | PS5 implements a feature called "Backup and Restore" (BAR) to allow users to move or save user data and application information. | `2026-10-01` | [Source](https://github.com/c0w-ar/ps5-bar-tool/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-bar-tool-main-segment_v0.4.elf) |
| **pegasus-dl** | `v1.11.0` | Direct package downloading from your PS5, managed through a local web interface. | `2026-10-09` | [Source](https://github.com/pegasus-ps5/pegasus-dl/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/pegasus-dl_v1.11.0.elf) |
| **ps5-game-compressor** | `v1.0.4` | Standalone PS5 payload for compressing, unpacking, validating, repairing, and moving ShadowMountPlus-mounted games from a simple web UI. | `2026-08-21` | [Source](https://github.com/juma-sayeh/PS5-Game-Compressor/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-game-compressor_v1.0.4.elf) |
| **ps5-app-dumper** | `v1.11` | A small utility to dump PS5 application files from the console's pfsmnt to a connected USB storage device. | `2026-07-28` | [Source](https://github.com/EchoStretch/ps5-app-dumper/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-app-dumper_v1.11.elf) |
| **ps5upload** | `v5.33.2` | Fast, reliable transfers from your computer to your PS5. | `2026-09-23` | [Source](https://github.com/phantomptr/ps5upload/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5upload_v5.33.2.elf) |
| **garlic-savemgr** | `v2.0.2` | PS5 save decrypt/encrypt/browse with embedded web UI. | `2026-11-27` | [Source](https://git.etawen.dev/earthonion/garlic-savemgr/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/garlic-savemgr_v2.0.2.elf) |
| **shadowmountplus** | `1.7beta1` | A fully automated, background 'Auto-Mounter' payload for Jailbroken PlayStation 5 consoles. | `2026-09-20` | [Source](https://github.com/drakmor/ShadowMountPlus/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/shadowmountplus_1.7beta1.elf) |
| **ps5debug-ng** | `1.3.4` | PS5 debugger payload - userland TCP wire-protocol server hosted inside SceShellCore. | `2026-12-25` | [Source](https://github.com/OpenSourcereR-dev/ps5debug-NG/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5debug-ng_1.3.4.elf) |
| **ps5-patch-system** | `48007192576` | App patching system for PS4/PS5. | `2026-12-08` | [Source](https://github.com/illusionyy/ps-patch-system/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-patch-system_48007192576.elf) |
| **nanodns** | `0.4a` | Minimal PS4/PS5 payload DNS proxy | `2026-12-24` | [Source](https://github.com/drakmor/nanoDNS/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/nanodns_0.4a.elf) |
| **klogsrv** | `v0.9` | A simple socket server that redirects /dev/klog to sockets connected on port 3232 | `2026-08-02` | [Source](https://github.com/ps5-payload-dev/klogsrv/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/klogsrv_v0.9.elf) |
| **shsrv** | `v0.20` | A simple telnet-like shell server for jailbroken PS5s that accepts connections on port 2323 | `2026-08-02` | [Source](https://github.com/ps5-payload-dev/shsrv/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/shsrv_v0.20.elf) |
| **actremotelink-pin** | `v2.0` | ActRemoteLink is a set of payloads and utilities for PS5 jailbreak workflows focused on offline activation of a local account and Remote Play / Chiaki pairing without PSN access. | `2026-06-21` | [Source](https://github.com/francoataffarel/ActRemoteLink/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/actremotelink-pin_v2.0.elf) |
| **onionHEN** | `v1.0.0-beta10` | An all-in-one HEN and Toolbox for PlayStation 5 | `2026-12-21` | [Source](https://github.com/aydencharles/onionHEN/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/onionHEN_v1.0.0-beta10.elf) |
| **apr-emu-updater** | `v2.0.6` | A standalone PS5 payload that keeps APR Emu up to date on installed titles | `2026-08-29` | [Source](https://github.com/tsuramatsu1/apr-emu-updater/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/apr-emu-updater_v2.0.6.elf) |
| **lpz-framegen** | `v2.0` | Frame generation injected into a PS5 game on a jailbroken base PS5: the game runs at a locked 30 FPS and LPZ Framegen inserts a generated frame between every two real ones, so the TV gets 60 frames per second. Research code. | `2026-12-16` | [Source](https://github.com/Lilpez/LPZ-Framegen/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/lpz-framegen_v2.0.elf) |
| **prospero-manager** | `v1.2.1` | A Web-Based All-In-One homebrew manager for your PlayStation 5! | `2026-11-15` | [Source](https://github.com/notmaj0r/ProsperoMgr/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/prospero-manager_v1.2.1.elf) |
| **ps5-mvfg** | `v0.9` | Adds frame generation to a PS5 game on a jailbroken PS5 or PS5 Pro | `2026-12-04` | [Source](https://github.com/Swordpdf/ps5-mvfg/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-mvfg_v0.9.elf) |
| **ps5-discord-ng** | `1.0.7` | Discord Game Base voice chat and native Go Live streaming | `2026-12-25` | [Source](https://github.com/geodox/ps5-discord-ng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/ps5-discord-ng_1.0.7.elf) |
| **gta-vi-modmenu** | `1` | A mod menu for GTA VI (story mode) on jailbroken PS5 consoles, with a pet companion system. | `2026-12-23` | [Source](https://github.com/re4re43/map/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/gta-vi-modmenu_1.elf) |
| **kstuff-ng-14-xx** | `v1.06` | No description provided. | `2026-12-26` | [Source](https://github.com/EchoStretch/kstuff-ng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/kstuff-ng-14-xx_v1.06.elf) |
| **kstuff-ng** | `v1.06` | No description provided. | `2026-12-26` | [Source](https://github.com/EchoStretch/kstuff-ng/releases) | [Download](https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror/kstuff-ng_v1.06.elf) |
<!-- PAYLOADS_END -->

## Support & Suggestions

If you have suggestions for a new payload to be added, or run into an issue with one, please report it in the [Issues section](https://github.com/itsPLK/ps5-payloads-mirror/issues/new).

## Credits & Thanks

This project is based on the original [ps5-payloads-mirror by itsPLK](https://github.com/itsPLK/ps5-payloads-mirror). A big thank you to itsPLK for the original idea and foundation of this mirror – and to all the payload developers in the PS5 homebrew community, without whom this mirror wouldn't exist. 🙏
