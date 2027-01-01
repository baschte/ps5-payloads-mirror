# Proposal

## Why

Mirrors silently stop updating when upstream puts a version or build hash in the
asset filename, because the stored filename is matched exactly. This has already
left `shadowmountplus` and `ps5debug-ng` behind and forces a manual re-selection
for every OpenLeonidaMenu release. In addition, sources that ship `.rar` archives
(e.g. `zefie/ps5-app-dumper`) cannot be added, and our feed does not use the
title and icon support that PS5 Payload Manager defines in its
[custom repository format](https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md).

## What Changes

- Automatic updates recognise the chosen asset across releases when only its
  version or build hash changes. Existing mirrors benefit without being
  re-selected.
- If the newest release lacks the chosen file (e.g. it is the other variant),
  recent releases are searched for it. An older release is never installed over
  a newer one.
- Mirrors whose file cannot be identified are reported by name in the UI instead
  of being skipped silently.
- `.rar` assets are supported like `.zip`: listing, choosing, extracting, updating.
- Adding a mirror whose derived name is already taken is rejected with a hint to
  set a title. Today, adding without a title can create two mirrors of one name.
- The published `payloads.json` follows the Payload Manager format: `id` is the
  stable identifier and `name` the human-readable title.
- Mirrors can have an icon, set by upload, image URL or `@github-user`, published
  through a separate `icons.json`.
- **BREAKING**: changing a mirror's title or source no longer renames its
  identifier or file. Payload Manager ties favorites and autoload to the id.
- **BREAKING**: consumers reading the feed's `title` field must read `name`, and
  those treating `name` as an identifier must read `id`.

## Capabilities

### New Capabilities
- `payload-manager-feed`: the format contract of the published catalog and the
  stability of payload ids.
- `payload-icons`: setting, normalising, storing and publishing mirror icons.

### Modified Capabilities
- `asset-candidate-selection`: RAR members as candidates; version-independent
  matching and release fallback for automatic updates.
- `mirror-editing`: title and source edits keep the identifier and filename.
- `mirror-management-api`: name collisions on add, icon input, update status,
  no rename on edit, feed mapping.
- `git-publish`: `icons.json` becomes a tracked, published file.
- `update-scheduler`: run status lists the mirrors that need attention.
- `frontend-base`: icon controls, icon display, and update problems.

## Impact

- **Code**: `mirror_core.py`, `server/main.py`, `server/git_ops.py`,
  `server/scheduler.py`, add/edit/table/scheduler components in `web/src`.
- **Data**: `payloads.json` is converted on first write; new `icons.json`; new
  local-only `hidden_icons.json`.
- **Dependencies**: Pillow (server); `bsdtar` from `libarchive-tools` in the
  Docker image and the GitHub Action (already part of macOS).
- **Deployment**: the running container must be stopped before the new code is
  pushed, see the migration plan in design.md.
