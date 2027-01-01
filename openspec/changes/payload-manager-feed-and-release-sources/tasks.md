# Tasks

## 1. Preparation

- [x] 1.1 Pull the latest `main` (data commits only) and verify `payloads.json` lists `openleonidamenu`
- [x] 1.2 Download the newest `ps5-app-dumper.rar` from `zefie/ps5-app-dumper` into a temporary folder; verify `bsdtar` lists and extracts its `.elf` on macOS and in the `python:3.12-slim` image, and record the member list in design.md. If it fails, switch design decision 3 to 7-Zip before group 3
- [x] 1.3 Create a `tests/` folder using `unittest` with temporary data paths and a fake release source; verify `python -m unittest` passes and leaves the real `payloads.json` and `README.md` untouched

## 2. Reliable automatic updates

- [x] 2.1 Implement the asset signature (design decision 1) in `mirror_core.py`; verify tests cover OpenLeonidaMenu menu/base, `ps5debug-NG`, ShadowMountPlus, `kstuff-ng-p2k`, `ps5-fg-ng` and the `ps5-app-dumper` rename
- [x] 2.2 Use exact match, then unique signature match, in `select_update_asset`, including archive members; verify tests for renamed, missing and multiple matching files
- [x] 2.3 Add the release fallback with the no-downgrade and lower-version rules for GitHub and Gitea; verify tests for a `-base` mirror, an older-only match and a newer release without the file
- [x] 2.4 Return `status` (`updated`, `current`, `attention`) from single and bulk updates and expose it in the API models; verify tests for each status, including download failure and unreachable source
- [x] 2.5 Keep the last run's attention list in the scheduler status and count it in the summary; verify a test shows it filled and then cleared by a clean run
- [x] 2.6 Show attention mirrors in `SchedulerPanel.tsx` and use an error toast for manual updates; verify `npm run build` passes and the panel shows a simulated problem in the browser
- [x] 2.7 Document the matching behaviour in WEBUI.md; verify the text matches the implemented statuses

## 3. RAR sources

- [x] 3.1 Replace the ZIP-only helpers with one archive helper for ZIP and RAR (list, extract one member, timeout, size cap, escaped patterns); verify tests for ZIP, a small RAR fixture, a damaged archive and a missing tool
- [x] 3.2 Use the helper everywhere `.zip` is special-cased (candidates, resolve, add, edit, update, URL filename detection, legacy scoring) and take the output extension from the member; verify tests add and update a RAR mirror
- [x] 3.3 Install `libarchive-tools` in the Dockerfile and the GitHub Action; verify the image builds and `bsdtar --version` runs in it
- [x] 3.4 Reject an add whose derived name or file stem is taken, with a hint to set a title; verify a test with two repos named `ps5-app-dumper`
- [x] 3.5 Update README.md and WEBUI.md for RAR sources and the local `bsdtar` requirement; verify `bsdtar --version` works as documented

## 4. Payload Manager feed format

- [x] 4.1 Port Payload Manager's id rule and convert between the internal model and the `id`/`name` format on read and write, for visible and hidden files; verify tests for a legacy file, `onionHEN`, duplicate ids and an identical second write
- [x] 4.2 Freeze `name` and file stem on title and source edits and remove the rename code; verify tests show id, filename and file on disk unchanged after a title edit
- [x] 4.3 Show display names in the README table; verify a test with a titled and an untitled mirror
- [x] 4.4 Show the identifier read-only in the edit dialog; verify in the browser that a title edit changes the row title only
- [x] 4.5 Convert a copy of the published `payloads.json` and check it against the format's field rules; verify every id is valid and unique and no filename or URL changed
- [x] 4.6 Document the feed format and the breaking changes in README.md and WEBUI.md; verify the example is taken from real converted output

## 5. Icons

- [x] 5.1 Add Pillow to `pyproject.toml` and the Dockerfile and implement icon loading and normalisation (design decision 7); verify tests for PNG with transparency, JPEG, WebP, small and oversized SVG, a non-image and an oversized input
- [x] 5.2 Store icons by content hash, split into `icons.json` and the git-ignored `hidden_icons.json`, and emit `icon_key` and `icons_url`; verify tests for sharing, orphan removal, and hiding and showing a mirror
- [x] 5.3 Accept `icon` in the add and edit API, return the icon data with mirrors, and serve public `/icons.json` with CORS; verify tests for set by upload, set by URL, keep, remove, rejection, and access without login
- [x] 5.4 Add `icons.json` to the publish files and to the Action's `git add`, tolerating its absence; verify a publish test against a local bare repository never includes hidden files
- [x] 5.5 Add a choice of file upload or URL, with preview and removal, to both the add form and the edit dialog, and show icons in the table; verify `npm run build` passes and that upload and URL each work in both forms in the browser, in light and dark theme
- [x] 5.6 Document icons in README.md and WEBUI.md; verify the documented limits match the code

## 6. Integration check

- [x] 6.1 On a copy of the repository data, run a full update and add `zefie/ps5-app-dumper` with its own title; verify `shadowmountplus` and `ps5debug-ng` reach their newest stable release and the RAR mirror's checksum matches its extracted file
- [x] 6.2 Run `update_payloads.py` with a plain Python without extra packages, as the Action does, with release cleanup disabled; verify it completes and keeps existing icons
- [x] 6.3 Write the deployment order from design.md into WEBUI.md; verify it starts with stopping the container

## Workflow follow-up

- Deploy in the documented order, then refresh the source in Payload Manager on the PS5 and check titles and icons.
- Archive the change after that check.
