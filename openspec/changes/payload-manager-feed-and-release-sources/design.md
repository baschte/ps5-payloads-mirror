# Design

## Context

See proposal.md for motivation. What shapes the approach:

- `mirror_core.py` is shared by the FastAPI server, the CLI and the GitHub
  Action. The Action runs plain `python update_payloads.py` with no `pip
  install`, so the update path must stay standard-library only.
- `name` is the key everywhere internally: API routes, reorder, UI state,
  filenames. `title` is the display text. The Payload Manager format calls these
  `id` and `name`.
- `payloads.json` is both our database and the public feed. Hidden mirrors live
  in the git-ignored `hidden_payloads.json`.
- The container and the Action both write `payloads.json`; the container's
  publish step rebases with `-X theirs`.
- The repo has no automated tests yet.

## Goals / Non-Goals

**Goals:**
- Fix stuck mirrors without user action or a data migration step.
- Keep the internal model and API routes stable, and convert only at the file
  boundary.

**Non-Goals:**
- Publishing `author`, `details_url` or `release_notes`.
- A second, legacy-format catalog for Payload Manager versions before 0.6.0.
- Encrypted or multi-part RAR archives.
- Telling apart two upstream release lines whose asset names are identical.

## Decisions

### 1. Match assets by a derived signature
A signature is computed from a filename and its release tag: lowercase; remove
the literal tag, dotted version numbers (with alpha/beta/rc suffix) and
standalone 7-40 digit hex tokens containing a digit; join the remaining
alphanumeric parts with `-`; keep the extension.

| Asset | Signature |
|---|---|
| `OpenLeonidaMenu-v0.8.1-f03d22a82.elf` | `openleonidamenu.elf` |
| `OpenLeonidaMenu-v0.8.1-dd0eaef1b-base.elf` | `openleonidamenu-base.elf` |
| `kstuff-ng-p2k-1.06.5.elf` (tag `v1.06-p2k.5`) | `kstuff-ng-p2k.elf` |
| `ps5-app-dumper.elf`, `ps5-app-dumper_v2.00.elf` | `ps5-app-dumper.elf` |

An exact filename match wins; otherwise exactly one signature match is required.
Archive members use the same rule on their path. The stored signature is derived
from the existing `asset_pattern` and `version`, so no new field is needed, and
`asset_pattern` is refreshed on each update as it is today.

A prototype of this rule was run against up to 30 releases of each GitHub source
currently published: no two assets in one release collided, and every mirror
resolved to its file in the newest stable release.

*Alternatives*: a user-written glob or regex (manual work, error-prone); fuzzy
similarity scoring (can silently pick the wrong variant).

### 2. Search recent releases if the latest has no match
The latest stable release is tried first. Without a match, up to 30 recent
non-draft releases are searched newest first. Pre-releases count only if the repo
has no stable release, as today. A release published before the mirror's stored
`last_update` is never applied.

If the fallback result leaves the mirror on a lower leading version number than
the latest release, it is reported as needing attention: upstream probably
renamed the file. `v0.8.1` next to `v0.8.1-menu` has the same number and is not
reported.

### 3. RAR through `bsdtar`
One archive helper offers "list members" and "extract one member" for ZIP
(`zipfile`) and RAR (`bsdtar` subprocess). `bsdtar` is on macOS and is one apt
package on Debian and Ubuntu. Extraction streams a single member to a file we
name ourselves, so archive paths never reach the filesystem. Glob characters in
member names are escaped because `bsdtar` treats the argument as a pattern. Calls
have a timeout and output is capped at 512 MiB, Payload Manager's own download
limit. A missing tool yields a clear error for that mirror only.

*Alternatives*: the `rarfile` package (needs a pip install in the Action and
still an external tool); `unrar` (non-free). Verified with
`ps5-app-dumper.rar` v2.10.6 (RAR5, sole member `ps5-app-dumper.elf`): libarchive
3.7.4 on macOS and in `python:3.12-slim` extract identical content.

The output extension follows the chosen member (`.elf` or `.bin`); today it is
always `.elf`.

### 4. Convert to the Payload Manager format at the file boundary

```
 internal / API            payloads.json
 name  = ps5-bar-tool-all  <->  id
 title = PS5 Bar Tool - All <-> name   (falls back to id)
 icon_key                  <->  icon_key
```

On read, an item with `id` is in the new format; one without is legacy and its id
is derived from its old `name`. That derivation ports Payload Manager's own slug
rule, as in the official mirror's `catalog.py`, because that is the id it already
assigned to installed copies (`onionHEN` becomes `onionhen`). Hidden storage uses
the same format. Extra fields such as `source_direct` stay in the feed, as in the
official one.

*Alternative*: rename the fields throughout API and UI. Much larger change with
no visible benefit.

### 5. Ids and file stems are frozen
The id is set once, on add, from the title or else the repo name, which then also
serves as the title. Edits never
change it. The filename stem is taken from the existing filename, so legacy files
keep their stem; new mirrors use the id.

### 6. Content-addressed icons, split by visibility
Icons are keyed by the SHA-256 of their data URI, as in the official mirror.
`icons.json` holds only icons referenced by visible mirrors; the rest go to the
git-ignored `hidden_icons.json`. Both are regenerated from the referenced keys on
each write, which also removes orphans. Icons are written before the catalog so a
published key always resolves. A key with no data is kept and logged, never
dropped. `icons_url` is emitted only when `icons.json` has entries.

### 7. Icon normalisation on the server with Pillow
The add and edit requests carry one `icon` string: a data URI (uploads are read
in the browser), an image URL, a GitHub file link or `@user`. Omitted means
unchanged and empty means remove, as for `category`. PNG, JPEG, WebP and GIF are
scaled to at most 128x128 and re-encoded as PNG or JPEG in decreasing sizes until
the data URI is at most 12,000 characters. SVG is kept if it fits and otherwise
rejected. Input is capped at 5 MiB and by pixel count. Only HTTP(S) URLs are
fetched, with a timeout. Pillow is imported only when an icon is set, so the
Action does not need it. The UI shows icons only through `<img>`, where SVG
scripts do not run.

### 8. Make problems visible
Each update result carries a `status` of `updated`, `current` or `attention`.
The scheduler keeps the last run's attention list in memory and returns it with
its status. It is not persisted: the next run recreates it.

## Risks / Trade-offs

- [Signature picks a wrong file in an unusual naming scheme] -> exact match
  first, uniqueness required, no guessing; the real names above become tests.
- [Upstream changes the extension, e.g. `.zip` to `.rar`] -> reported as needing
  attention; the user picks once.
- [`bsdtar` cannot read some RAR variants] -> only that mirror reports an error.
- [An old server process reads the new file format] -> it would treat display
  names as keys; avoided by the deployment order below.
- [Payload Manager older than 0.6.0 matches by filename] -> stems are frozen, so
  installed copies still match.
- [Icon URLs make the server fetch arbitrary addresses] -> same exposure as the
  existing release URL field and behind the same login.

## Migration Plan

1. Stop the container, so no old code runs against the new format.
2. Pull the latest `main`; the local checkout lacks only data commits.
3. Push the change. The Action converts `payloads.json` on its next run.
4. Pull the result and start the container with `docker compose up -d --build`.

**Rollback**: stop the container, revert the code commit and restore
`payloads.json` from the last commit before the change. Old code ignores
`icons.json`.
