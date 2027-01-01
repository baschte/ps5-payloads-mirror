"""Core, non-interactive logic for the PS5 payloads mirror.

This module holds the reusable building blocks that were previously baked into
the interactive CLI scripts (``add_payload.py`` / ``update_payloads.py``).

Functions here never call ``input()`` and never ``sys.exit()``. They return
values and raise :class:`MirrorError` (or a subclass) on failure so they can be
driven from both the CLI wrappers and the FastAPI backend.

All paths are resolved relative to this file's directory so the logic works
regardless of the current working directory.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
import zlib
from contextlib import contextmanager
from pathlib import Path

# Serializes read-modify-write operations on payloads.json so that a scheduled
# update and a manual one (or two API calls) can never clobber each other.
# Acquire it around any mutating operation at the call site.
DATA_LOCK = threading.Lock()

# Callbacks invoked after every successful write of payloads.json (any path:
# manual API edit, scheduled update, title change). The server registers one to
# trigger auto-publishing; the CLI/GitHub Action register none, so they stay
# decoupled. Hooks run under DATA_LOCK and must be non-blocking and cheap.
_POST_WRITE_HOOKS = []


def register_post_write_hook(fn):
    """Register ``fn()`` to be called after each successful payloads.json write."""
    _POST_WRITE_HOOKS.append(fn)

BASE_DIR = Path(__file__).resolve().parent
JSON_FILE = BASE_DIR / "payloads.json"
# Local-only storage for hidden mirrors. Never git-tracked, never committed or
# pushed by server/git_ops.py — see that module's COMMIT_FILES for why it must
# stay excluded.
HIDDEN_JSON_FILE = BASE_DIR / "hidden_payloads.json"
# Published icon catalog (referenced by payloads.json) and its local-only
# counterpart for icons used solely by hidden mirrors. The latter must never be
# committed either.
ICONS_FILE = BASE_DIR / "icons.json"
HIDDEN_ICONS_FILE = BASE_DIR / "hidden_icons.json"
PAYLOADS_DIR = BASE_DIR / "payloads"
README_FILE = BASE_DIR / "README.md"
BASE_URL = "https://github.com/baschte/ps5-payloads-mirror/releases/download/payloads-mirror"

MIRROR_OWNER = "baschte"
MIRROR_REPO = "ps5-payloads-mirror"

# Fallback title used only when payloads.json has no name (e.g. a freshly
# migrated legacy file). A name already stored in the file always wins, so the
# UI/Action keep whatever was set. Configure once via the MIRROR_TITLE env var
# and you never have to re-enter it.
DEFAULT_TITLE = os.environ.get("MIRROR_TITLE") or "PS5 Payloads Mirror"

ARCHIVE_EXTS = (".zip", ".rar")
PAYLOAD_EXTS = (".elf", ".bin")
# Payload Manager refuses larger downloads, so there is no point extracting more.
MAX_MEMBER_BYTES = 512 * 1024 * 1024
ARCHIVE_TIMEOUT_SECONDS = 120
# Without a limit, one hanging server would block every operation behind DATA_LOCK.
NETWORK_TIMEOUT_SECONDS = 60

# How many recent releases to search when the latest one lacks a mirror's file,
# and how many archives to download at most while doing so.
RELEASE_SEARCH_LIMIT = 30
ARCHIVE_SEARCH_LIMIT = 3

FIELD_ORDER = [
    "id", "name", "filename", "url", "source", "source_direct",
    "asset_pattern", "extract_file", "description", "category",
    "last_update", "version", "checksum", "icon_key", "sort_order", "hidden",
]


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class MirrorError(Exception):
    """Base error for mirror operations (maps to HTTP 400 by default)."""


class DuplicateError(MirrorError):
    """A payload from the given source already exists (HTTP 409)."""


class NotFoundError(MirrorError):
    """Requested payload does not exist (HTTP 404)."""


class ZipExtractNeeded(MirrorError):
    """A ZIP asset contains multiple .elf files; caller must pick one (HTTP 422).

    ``candidates`` lists the selectable internal paths.
    """

    def __init__(self, candidates):
        self.candidates = candidates
        super().__init__(
            "ZIP archive contains multiple .elf files; specify extract_file. "
            f"Candidates: {', '.join(candidates)}"
        )


class AmbiguousAssetError(MirrorError):
    """A release has more than one plausible asset/file; caller must pick one (HTTP 422).

    ``candidates`` is a flattened list of dicts, each shaped like::

        {"asset_name": "<top-level asset filename>", "member_name": "<in-zip path or None>",
         "label": "<human-readable choice>"}

    One entry per plausible top-level asset, plus one entry per plausible
    .elf/.bin member for every top-level asset that is a ZIP.
    """

    def __init__(self, candidates):
        self.candidates = candidates
        labels = ", ".join(c["label"] for c in candidates)
        super().__init__(
            f"Release has multiple candidate files; specify which one to use. "
            f"Candidates: {labels}"
        )


# --------------------------------------------------------------------------- #
# Generic helpers (ported verbatim in behaviour from the original scripts)
# --------------------------------------------------------------------------- #
def get_repo_info(url):
    """Extract (domain, owner, repo) from a Git release URL."""
    match = re.search(r"https?://([^/]+)/([^/]+)/([^/]+)", url)
    if match:
        domain = match.group(1)
        owner = match.group(2)
        repo = match.group(3).rstrip("/")
        if repo.endswith(".git"):
            repo = repo[:-4]
        if repo == "releases":
            parts = url.split("/")
            try:
                idx = parts.index(domain)
                owner = parts[idx + 1]
                repo = parts[idx + 2]
            except (ValueError, IndexError):
                pass
        return domain, owner, repo
    return None, None, None


def _newest_release(releases):
    """Pick the newest non-draft release from a /releases listing.

    The listing is newest-first, so the first non-draft wins — this includes
    pre-releases, so repos that only publish pre-releases still resolve.
    """
    for rel in releases:
        if not rel.get("draft"):
            return rel
    return None


def _fetch_release_api(domain, owner, repo, path, limit_param=None):
    """GET a release API path on github.com (via gh) or a Gitea host.

    Returns the parsed JSON, or ``None`` if the host has no such resource.
    """
    if domain == "github.com":
        query = f"?per_page={limit_param}" if limit_param else ""
        result = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo}/{path}{query}"],
            capture_output=True, text=True, timeout=NETWORK_TIMEOUT_SECONDS,
        )
        return json.loads(result.stdout) if result.returncode == 0 else None

    query = f"?limit={limit_param}" if limit_param else ""
    url = f"https://{domain}/api/v1/repos/{owner}/{repo}/{path}{query}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=NETWORK_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def get_latest_release(domain, owner, repo):
    """Fetch the latest release JSON for github.com (via gh) or a Gitea host.

    Prefers the stable "latest" release; if there is none (e.g. the repo only
    publishes pre-releases), falls back to the newest non-draft release.
    """
    try:
        latest = _fetch_release_api(domain, owner, repo, "releases/latest")
        if latest:
            return latest
        return _newest_release(_fetch_release_api(domain, owner, repo, "releases") or [])
    except Exception as e:
        print(f"Error fetching {domain}/{owner}/{repo}: {e}")
        return None


def list_recent_releases(domain, owner, repo):
    """Recent non-draft releases, newest first.

    Pre-releases are only included when there is no stable release, matching
    :func:`get_latest_release`.
    """
    try:
        releases = _fetch_release_api(
            domain, owner, repo, "releases", limit_param=RELEASE_SEARCH_LIMIT
        ) or []
    except Exception as e:
        print(f"Error fetching releases of {domain}/{owner}/{repo}: {e}")
        return []
    releases = [r for r in releases if not r.get("draft")]
    stable = [r for r in releases if not r.get("prerelease")]
    return sorted(stable or releases, key=lambda r: r.get("published_at") or "", reverse=True)


def download_file(url, filename):
    """Download ``url`` into ``PAYLOADS_DIR/filename``. Returns True on success."""
    PAYLOADS_DIR.mkdir(parents=True, exist_ok=True)
    filepath = PAYLOADS_DIR / filename
    print(f"  Downloading {filename}...")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=NETWORK_TIMEOUT_SECONDS) as response, open(filepath, "wb") as f:
            f.write(response.read())
        return True
    except Exception as e:
        print(f"  Error downloading {filename}: {e}")
        return False


def calculate_checksum(filepath):
    """SHA256 of a file, or None on error."""
    sha256 = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()
    except Exception as e:
        print(f"  Error calculating checksum: {e}")
        return None


def reorder_item(item):
    """Return ``item`` with keys in canonical order."""
    new_item = {key: item[key] for key in FIELD_ORDER if key in item}
    for key in item:
        if key not in new_item:
            new_item[key] = item[key]
    return new_item


# --------------------------------------------------------------------------- #
# JSON persistence
#
# payloads.json is published as-is and follows PS5 Payload Manager's format:
# {"name": "<collection title>", "icons_url": ..., "payloads": [ ... ]}, where an
# item's "id" is its permanent identifier and "name" its display name.
#   https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md
#
# In memory (and in the API) the same two values are called "name" (identifier)
# and "title" (display name, None if it equals the identifier). _from_document()
# and _to_document() are the only places that translate between the two.
#
# Older files had no "id", or were a bare list; load_data() transparently
# migrates them, and the next save writes the current form.
#
# hidden_payloads.json holds the same shape, but its "name" is unused — it
# exists purely as a container for hidden items' "payloads" list, is never
# git-tracked, and must never be added to server/git_ops.py's COMMIT_FILES.
#
# Ordering is driven entirely by each item's "sort_order" (an int); items
# missing one (pre-existing data from before this field existed) are backfilled
# based on their current position the first time they're loaded.
# --------------------------------------------------------------------------- #
def _read_json_document(path):
    """Return ``(name, payloads)`` from a payloads-shaped JSON file, or
    ``(None, [])`` if the file is missing. Tolerates the legacy bare-list form."""
    try:
        with open(path, "r") as f:
            raw = json.load(f)
    except FileNotFoundError:
        return None, []

    if isinstance(raw, list):  # legacy bare-list form
        return None, raw
    if isinstance(raw, dict):
        return raw.get("name"), (raw.get("payloads") or [])
    return None, []


def payload_id(text):
    """Port of Payload Manager's ``slot_slug()``: the id it assigns to an entry
    that has none. Used for legacy entries so installed copies stay linked."""
    out = []
    last_dash = True
    for byte in (text or "").encode("utf-8"):
        if len(out) >= 127:
            break
        c = chr(byte)
        if byte < 128 and c.isalnum():
            out.append(c.lower())
            last_dash = False
        elif c in "._" and out and out[-1] != ".":
            out.append(c)
            last_dash = False
        elif not last_dash:
            out.append("-")
            last_dash = True
    while out and out[-1] in "-._":
        out.pop()
    return "".join(out) or "payload"


def _from_document(raw):
    """Translate a stored item (current or legacy form) to the in-memory form."""
    item = dict(raw)
    if "id" in item:
        name = item.pop("id")
        display = item.get("name")
    else:
        name = payload_id(item.get("name"))
        display = item.get("title") or item.get("name")
    item["name"] = name
    item["title"] = display if display and display != name else None
    return item


def _to_document(item):
    """Translate an in-memory item to the stored/published form."""
    doc = {k: v for k, v in item.items() if k != "title"}
    doc["id"] = item["name"]
    doc["name"] = item.get("title") or item["name"]
    for key in ("description", "category", "icon_key"):
        if not doc.get(key):
            doc.pop(key, None)
    return reorder_item(doc)


def _ensure_unique_names(payloads):
    """Give any item whose identifier is already taken a numbered one, so a
    damaged or hand-edited file can't make two mirrors indistinguishable."""
    seen = set()
    for item in payloads:
        base, n = item["name"], 2
        while item["name"] in seen:
            item["name"] = f"{base}-{n}"
            n += 1
        if item["name"] != base:
            print(f"Duplicate payload id {base!r}; using {item['name']!r}.")
        seen.add(item["name"])


def _backfill_sort_order(payloads):
    """Assign a ``sort_order`` to any item missing one, based on its current
    position, so pre-existing data keeps its prior visual order as the
    baseline instead of being scrambled by the introduction of this field."""
    next_order = max((p["sort_order"] for p in payloads if "sort_order" in p), default=-1) + 1
    for item in payloads:
        if "sort_order" not in item:
            item["sort_order"] = next_order
            next_order += 1


def load_data():
    """Return the merged document as ``{"name": str, "payloads": list}``.

    ``payloads`` combines the visible file (``payloads.json``) and the hidden
    file (``hidden_payloads.json``, if present), each item tagged with
    ``hidden`` (``False``/``True`` respectively unless already set), sorted by
    ``sort_order`` (backfilled for any item missing one).
    """
    visible_name, visible = _read_json_document(JSON_FILE)
    _, hidden = _read_json_document(HIDDEN_JSON_FILE)

    visible = [_from_document(p) for p in visible]
    hidden = [_from_document(p) for p in hidden]
    for item in visible:
        item.setdefault("hidden", False)
    for item in hidden:
        item["hidden"] = True

    payloads = visible + hidden
    _ensure_unique_names(payloads)
    _backfill_sort_order(payloads)
    payloads.sort(key=lambda x: x["sort_order"])

    return {"name": (visible_name or DEFAULT_TITLE), "payloads": payloads}


def load_payloads():
    """Load the merged payload list (empty if both files are missing)."""
    return load_data()["payloads"]


def get_title():
    """The collection title shown in the UI / README / feed."""
    return load_data()["name"]


def _read_icons(path):
    try:
        with open(path, "r") as f:
            return json.load(f).get("icons") or {}
    except FileNotFoundError:
        return {}


def load_icons():
    """All known icons (published and local-only) as ``{icon_key: data URI}``."""
    return {**_read_icons(HIDDEN_ICONS_FILE), **_read_icons(ICONS_FILE)}


def _write_icons(visible, hidden, new_icons):
    """Persist exactly the icons still referenced, keeping those used only by
    hidden mirrors out of the published file. Returns whether any are published.
    """
    known = {**load_icons(), **(new_icons or {})}
    visible_keys = {p["icon_key"] for p in visible if p.get("icon_key")}
    hidden_keys = {p["icon_key"] for p in hidden if p.get("icon_key")} - visible_keys
    for key in sorted((visible_keys | hidden_keys) - known.keys()):
        print(f"Icon data for key {key} is missing.")

    for path, keys in ((ICONS_FILE, visible_keys), (HIDDEN_ICONS_FILE, hidden_keys)):
        icons = {k: known[k] for k in sorted(keys) if k in known}
        if icons != _read_icons(path):
            _write_json_document(path, {"icons": icons})
    return any(k in known for k in visible_keys)


def _write_json_document(path, document):
    """Atomically persist ``document`` as JSON to ``path``.

    Prefers an atomic write (temp file + ``os.replace``) so a concurrent reader
    never sees a half-written file. When the target is a Docker bind-mounted
    *file*, renaming onto it fails (``EBUSY``/``EXDEV`` — it's a mount point), so
    we fall back to an in-place write.
    """
    data = json.dumps(document, indent=2)

    fd, tmp_path = tempfile.mkstemp(dir=str(BASE_DIR), suffix=".json.tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
        try:
            os.replace(tmp_path, path)
        except OSError:
            # Bind-mounted file: can't rename onto a mount point — write in place.
            with open(path, "w") as f:
                f.write(data)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def _write_data(name, payloads, new_icons=None):
    """Sort, reorder, split by ``hidden`` and persist both documents and their
    icons (``new_icons`` adds ``{icon_key: data URI}`` entries), then regenerate the README from the visible subset. Writers are serialized by
    ``DATA_LOCK``.
    """
    payloads.sort(key=lambda x: x.get("sort_order", 0))
    payloads = [reorder_item(p) for p in payloads]

    visible = [p for p in payloads if not p.get("hidden")]
    hidden = [p for p in payloads if p.get("hidden")]

    # Icons first, so the catalog never references one that isn't there yet.
    has_icons = _write_icons(visible, hidden, new_icons)
    document = {"name": name}
    if has_icons:
        document["icons_url"] = ICONS_FILE.name
    document["payloads"] = [_to_document(p) for p in visible]
    _write_json_document(JSON_FILE, document)
    _write_json_document(
        HIDDEN_JSON_FILE, {"name": name, "payloads": [_to_document(p) for p in hidden]}
    )

    update_readme()
    for hook in _POST_WRITE_HOOKS:
        try:
            hook()
        except Exception:
            # A misbehaving hook must never break persistence.
            pass
    return payloads


def save_payloads(payloads, new_icons=None):
    """Persist the payload list, preserving the current collection title."""
    return _write_data(get_title(), payloads, new_icons)


def set_title(name):
    """Set the collection title; returns the stored (trimmed) value."""
    name = (name or "").strip() or DEFAULT_TITLE
    _write_data(name, load_data()["payloads"])
    return name


# --------------------------------------------------------------------------- #
# README generation
# --------------------------------------------------------------------------- #
def update_readme():
    """Regenerate the payload table inside README.md from payloads.json.

    Only visible mirrors are included — hidden ones are excluded from the
    published README, matching the public payloads.json feed.
    """
    data = load_data()
    title = data["name"]
    payloads = [p for p in data["payloads"] if not p.get("hidden")]

    table_rows = [
        "| Payload | Version | Description | Last Updated | Source | Download |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in payloads:
        name = item.get("title") or item.get("name", "Unknown")
        version = item.get("version", "Unknown")
        description = item.get("description") or "No description provided."
        last_update = item.get("last_update", "Unknown")
        source = item.get("source", "#")
        url = item.get("url", "#")
        table_rows.append(
            f"| **{name}** | `{version}` | {description} | `{last_update}` | "
            f"[Source]({source}) | [Download]({url}) |"
        )
    table_content = "\n".join(table_rows)

    template = f"""# {title}

This repository contains an automated mirror of useful payloads for the PlayStation 5.

## Available Payloads

<!-- PAYLOADS_START -->
{table_content}
<!-- PAYLOADS_END -->

## Support & Suggestions

If you have suggestions for a new payload to be added or if there's an important issue with some payload, please report them in the [Issues section](https://github.com/baschte/ps5-payloads-mirror/issues/new).
"""

    start_marker = "<!-- PAYLOADS_START -->"
    end_marker = "<!-- PAYLOADS_END -->"

    if not README_FILE.exists():
        print(f"Creating {README_FILE.name}...")
        README_FILE.write_text(template)
        return

    print(f"Updating {README_FILE.name}...")
    content = README_FILE.read_text()
    if start_marker in content and end_marker in content:
        pattern = re.compile(f"{start_marker}.*?{end_marker}", re.DOTALL)
        new_content = pattern.sub(
            f"{start_marker}\n{table_content}\n{end_marker}", content
        )
        README_FILE.write_text(new_content)
    else:
        print("Markers not found in README.md. Appending table at the end.")
        with open(README_FILE, "a") as f:
            f.write(
                f"\n## Available Payloads\n\n{start_marker}\n"
                f"{table_content}\n{end_marker}\n"
            )


# --------------------------------------------------------------------------- #
# Mirror release assets
# --------------------------------------------------------------------------- #
def get_mirror_assets():
    """Names of assets currently attached to the published mirror release."""
    try:
        cmd = ["gh", "api", f"repos/{MIRROR_OWNER}/{MIRROR_REPO}/releases/tags/payloads-mirror"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=NETWORK_TIMEOUT_SECONDS)
        if result.returncode == 0:
            release_info = json.loads(result.stdout)
            return {asset["name"] for asset in release_info.get("assets", [])}
    except Exception as e:
        print(f"Error fetching mirror assets: {e}")
    return set()


def cleanup_release_assets():
    """Delete published release assets that no longer appear in payloads.json."""
    print("\nChecking for stale release assets to clean up...")
    try:
        payloads = load_payloads()
        expected_files = {p["filename"] for p in payloads if "filename" in p}

        cmd = ["gh", "api", f"repos/{MIRROR_OWNER}/{MIRROR_REPO}/releases/tags/payloads-mirror"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        release_info = json.loads(result.stdout)

        deleted_count = 0
        for asset in release_info.get("assets", []):
            if asset["name"] not in expected_files:
                print(f"  Removing stale asset: {asset['name']} (ID: {asset['id']})...")
                del_cmd = [
                    "gh", "api", "-X", "DELETE",
                    f"repos/{MIRROR_OWNER}/{MIRROR_REPO}/releases/assets/{asset['id']}",
                ]
                subprocess.run(del_cmd, check=True)
                print(f"  Successfully removed {asset['name']}.")
                deleted_count += 1

        print("  No stale assets to remove." if deleted_count == 0
              else f"  Removed {deleted_count} stale assets.")
    except Exception as e:
        print(f"Error cleaning up release assets: {e}")


# --------------------------------------------------------------------------- #
# Asset selection
# --------------------------------------------------------------------------- #
def _is_archive(name):
    return name.lower().endswith(ARCHIVE_EXTS)


@contextmanager
def _downloaded_archive(asset):
    """Download an archive asset to a temporary file and yield its path."""
    with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
        tmp_path = tmp_file.name
    try:
        req = urllib.request.Request(
            asset["browser_download_url"], headers={"User-Agent": "Mozilla/5.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=NETWORK_TIMEOUT_SECONDS) as response, open(tmp_path, "wb") as f:
                shutil.copyfileobj(response, f)
        except OSError as e:
            raise MirrorError(f"Could not download {asset['name']}: {e}") from e
        yield tmp_path
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def _start_bsdtar(args):
    # bsdtar needs a UTF-8 locale to print non-ASCII member names unescaped.
    locale = "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"
    try:
        return subprocess.Popen(
            ["bsdtar", *args], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={**os.environ, "LC_ALL": locale},
        )
    except FileNotFoundError as e:
        raise MirrorError(
            "RAR support needs the 'bsdtar' command (Debian/Ubuntu: libarchive-tools)."
        ) from e


def _read_members(path, archive_name):
    """All member names of the ZIP/RAR archive at ``path``."""
    error = MirrorError(f"Could not read {archive_name}: damaged, encrypted or unsupported.")
    if archive_name.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path) as z:
                return z.namelist()
        except (OSError, zipfile.BadZipFile) as e:
            raise error from e

    proc = _start_bsdtar(["-tf", path])
    try:
        out, _ = proc.communicate(timeout=ARCHIVE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as e:
        proc.kill()
        proc.communicate()
        raise error from e
    if proc.returncode != 0:
        raise error
    return out.decode("utf-8", "surrogateescape").splitlines()


def _copy_limited(src, dst):
    written = 0
    while chunk := src.read(1024 * 1024):
        written += len(chunk)
        if written > MAX_MEMBER_BYTES:
            raise MirrorError("The extracted file is larger than 512 MiB.")
        dst.write(chunk)


def _extract_member(path, archive_name, member, dest):
    """Extract a single ``member`` of the archive at ``path`` to ``dest``.

    The member is streamed into a file we name ourselves, so paths inside the
    archive never reach the filesystem. ``dest`` only appears on success.
    """
    partial = dest.with_name(dest.name + ".part")
    error = MirrorError(
        f"Could not extract {member} from {archive_name}: damaged, encrypted or unsupported."
    )
    try:
        with open(partial, "wb") as out:
            if archive_name.lower().endswith(".zip"):
                try:
                    with zipfile.ZipFile(path) as z, z.open(member) as src:
                        _copy_limited(src, out)
                except (OSError, RuntimeError, KeyError, NotImplementedError,
                        zipfile.BadZipFile, zlib.error) as e:
                    raise error from e
            else:
                # bsdtar treats the argument as a glob pattern.
                pattern = re.sub(r"([\\*?\[\]])", r"\\\1", member)
                proc = _start_bsdtar(["-xOf", path, "--", pattern])
                watchdog = threading.Timer(ARCHIVE_TIMEOUT_SECONDS, proc.kill)
                watchdog.start()
                try:
                    _copy_limited(proc.stdout, out)
                    if proc.wait() != 0:
                        raise error
                finally:
                    watchdog.cancel()
                    proc.stdout.close()
                    proc.kill()
                    proc.wait()
        os.replace(partial, dest)
    finally:
        partial.unlink(missing_ok=True)


def _list_archive_payloads(asset):
    """Download an archive asset and return its plausible .elf/.bin members."""
    with _downloaded_archive(asset) as path:
        members = _read_members(path, asset["name"])
    return [m for m in members if m.lower().endswith(PAYLOAD_EXTS)]


def _fetch_payload(asset, member_name, filename):
    """Store an asset (or one member of an archive asset) as ``filename``."""
    if not _is_archive(asset["name"]):
        if not download_file(asset["browser_download_url"], filename):
            raise MirrorError("Failed to download the payload asset.")
        return
    PAYLOADS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"  Extracting {filename} from {asset['name']}...")
    with _downloaded_archive(asset) as path:
        _extract_member(path, asset["name"], member_name, PAYLOADS_DIR / filename)


def _payload_filename(stem, version, asset_name, member_name):
    """``<stem>_<version>.<ext>``, with the extension of the actual payload."""
    source = member_name if _is_archive(asset_name) else asset_name
    ext = source.rsplit(".", 1)[1] if source and "." in source else "bin"
    return f"{stem}_{version}.{ext}"


def _filename_stem(item):
    """The part of an item's filename before ``_<version>.<ext>``.

    Kept for the lifetime of a mirror, so its files are never renamed.
    """
    base = (item.get("filename") or "").rsplit(".", 1)[0]
    suffix = f"_{item.get('version')}"
    if item.get("version") and base.endswith(suffix) and len(base) > len(suffix):
        return base[:-len(suffix)]
    return item["name"]


def list_candidates(assets):
    """Build the flattened candidate list for a release's assets.

    One entry per plausible top-level asset (.elf/.bin), plus one entry per
    plausible .elf/.bin member inside every .zip/.rar asset. Archives are not
    probed when a single direct asset already makes the release unambiguous.

    Returns a list of dicts: {"asset_name", "member_name", "label"}.
    """
    plausible = [a for a in assets if a["name"].lower().endswith(PAYLOAD_EXTS + ARCHIVE_EXTS)]
    direct = [a for a in plausible if not _is_archive(a["name"])]
    archives = [a for a in plausible if _is_archive(a["name"])]

    # Fast path: a single direct asset and nothing else plausible — no need
    # to probe any archive contents at all.
    if len(direct) == 1 and not archives:
        a = direct[0]
        return [{"asset_name": a["name"], "member_name": None, "label": a["name"]}]
    if len(plausible) == 1:
        a = plausible[0]
        if _is_archive(a["name"]):
            members = _list_archive_payloads(a)
            if len(members) == 1:
                return [{
                    "asset_name": a["name"], "member_name": members[0],
                    "label": f"{a['name']} → {members[0]}",
                }]
            return [
                {"asset_name": a["name"], "member_name": m, "label": f"{a['name']} → {m}"}
                for m in members
            ]
        return [{"asset_name": a["name"], "member_name": None, "label": a["name"]}]

    candidates = []
    for a in direct:
        candidates.append({"asset_name": a["name"], "member_name": None, "label": a["name"]})
    for a in archives:
        members = _list_archive_payloads(a)
        for m in members:
            candidates.append({
                "asset_name": a["name"], "member_name": m, "label": f"{a['name']} → {m}",
            })
    return candidates


def resolve_candidate(assets, asset_name=None, member_name=None):
    """Resolve a release's assets down to exactly one candidate.

    If ``asset_name`` (and, for an archive, ``member_name``) is given, that exact
    candidate is used (after validating it still exists). Otherwise, builds
    the flattened list via :func:`list_candidates`: exactly one candidate is
    auto-selected, more than one raises :class:`AmbiguousAssetError`.

    Returns a dict: {"asset": <asset dict>, "member_name": str | None}.
    """
    if asset_name:
        asset = next((a for a in assets if a["name"] == asset_name), None)
        if not asset:
            raise MirrorError(f"Asset {asset_name!r} not found in the latest release.")
        if _is_archive(asset["name"]):
            members = _list_archive_payloads(asset)
            if member_name:
                if member_name not in members:
                    raise MirrorError(f"{member_name!r} not found in {asset_name!r}.")
                return {"asset": asset, "member_name": member_name}
            if len(members) == 1:
                return {"asset": asset, "member_name": members[0]}
            if not members:
                raise MirrorError(f"No .elf or .bin files found in {asset_name!r}.")
            raise AmbiguousAssetError([
                {"asset_name": asset["name"], "member_name": m, "label": f"{asset['name']} → {m}"}
                for m in members
            ])
        return {"asset": asset, "member_name": None}

    candidates = list_candidates(assets)
    if not candidates:
        raise MirrorError("Could not find a suitable .elf, .bin, .zip or .rar asset in the latest release.")
    if len(candidates) > 1:
        raise AmbiguousAssetError(candidates)
    chosen = candidates[0]
    asset = next(a for a in assets if a["name"] == chosen["asset_name"])
    return {"asset": asset, "member_name": chosen["member_name"]}


def asset_signature(filename, version):
    """What identifies a release file across versions.

    Drops the release tag, version numbers and build hashes from ``filename``
    and normalises separators and case, e.g. ``Menu-v0.8.1-f03d22a82-base.elf``
    -> ``menu-base.elf``. Everything else, such as a variant suffix and the
    extension, stays significant.
    """
    stem, _, ext = filename.lower().rpartition(".")
    tag = (version or "").lower()
    for literal in (tag, tag.removeprefix("v")):
        if re.search(r"\d", literal):
            # Not inside a longer number: tag "v1" must not hit the 1s of "1.0.1".
            stem = re.sub(
                rf"(?<![a-z0-9])(?<!\d\.)v?{re.escape(literal)}(?![a-z0-9]|\.\d)", " ", stem
            )
    # Dotted versions, optionally with a pre-release suffix: 1.06.5, v2.0-beta3, 1.7b
    stem = re.sub(
        r"(?<![a-z0-9])v?\d+(?:\.\d+)+(?:[-_.]?(?:alpha|beta|rc)[.\d]*)?[a-z]?(?![a-z0-9])",
        " ", stem,
    )
    # Commit hashes and build/date numbers.
    stem = re.sub(r"(?<![a-z0-9])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![a-z0-9])", " ", stem)
    return "-".join(re.findall(r"[a-z0-9]+", stem)) + "." + ext


def _match_name(names, new_version, stored_name, stored_version):
    """Find ``stored_name`` among ``names`` of another release.

    An exact match wins, otherwise the signatures must match exactly once.
    Returns ``None`` if there is no match; raises if there are several.
    """
    if stored_name in names:
        return stored_name
    wanted = asset_signature(stored_name, stored_version)
    matches = [n for n in names if asset_signature(n, new_version) == wanted]
    if len(matches) > 1:
        raise MirrorError(
            f"Several files in {new_version} could be the new {stored_name}: "
            f"{', '.join(matches)}. Choose one via Edit."
        )
    return matches[0] if matches else None


def _match_asset(release, item):
    """The asset of ``release`` corresponding to the item's stored choice, or None."""
    assets = release.get("assets") or []
    name = _match_name(
        [a["name"] for a in assets], release["tag_name"],
        item["asset_pattern"], item.get("version"),
    )
    return next((a for a in assets if a["name"] == name), None)


def _match_member(asset, release, item):
    """The member of an archive ``asset`` corresponding to the stored choice, or None."""
    members = _list_archive_payloads(asset)
    if item.get("extract_file"):
        return _match_name(
            members, release["tag_name"], item["extract_file"], item.get("version")
        )
    if len(members) > 1:
        raise MirrorError(f"{asset['name']} contains several files. Choose one via Edit.")
    return members[0] if members else None


def select_update_asset(release, item):
    """Resolve the file to use for an automatic update of an *existing* payload.

    Deterministic: looks for the item's stored ``asset_pattern`` (and, for an
    archive, ``extract_file``), ignoring version and build-hash differences —
    no scoring, no prompting. Returns ``{"asset": dict, "member_name": str |
    None}`` or ``None`` if this release doesn't contain it.

    For legacy items with no stored ``asset_pattern`` (created before this
    function existed), falls back to the original scoring heuristic exactly
    once so a candidate can still be picked and then persisted going forward
    by the caller.
    """
    if not item.get("asset_pattern"):
        return _legacy_score_asset(release.get("assets") or [], item)
    asset = _match_asset(release, item)
    if not asset:
        return None
    if not _is_archive(asset["name"]):
        return {"asset": asset, "member_name": None}
    member_name = _match_member(asset, release, item)
    return {"asset": asset, "member_name": member_name} if member_name else None


def _leading_version(tag):
    """The first version number in a tag as a comparable tuple, e.g. (0, 8, 1)."""
    match = re.search(r"\d+(?:\.\d+)+", tag) or re.search(r"\d+", tag)
    parts = [int(n) for n in match.group(0).split(".")] if match else []
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _resolve_update(domain, owner, repo, item):
    """Find the release and file an existing payload should be on.

    Returns ``(release, resolved, warning)``; ``warning`` is a message when the
    mirror can be resolved but seems to be left behind by upstream. Raises
    :class:`MirrorError` if its file cannot be identified.
    """
    latest = get_latest_release(domain, owner, repo)
    if not latest:
        raise MirrorError("Could not fetch releases from the source.")
    resolved = select_update_asset(latest, item)
    if resolved:
        return latest, resolved, None

    missing = (
        f"{item.get('extract_file') or item.get('asset_pattern') or 'A suitable file'} "
        f"was not found in {latest['tag_name']}"
    )
    if not item.get("asset_pattern"):
        raise MirrorError(f"{missing}.")

    # The latest release may be another variant; look for ours in recent ones.
    archives_checked = 0
    for release in list_recent_releases(domain, owner, repo):
        if release["tag_name"] == latest["tag_name"]:
            continue
        asset = _match_asset(release, item)
        if not asset:
            continue
        if (release.get("published_at") or "")[:10] < (item.get("last_update") or ""):
            break
        if _is_archive(asset["name"]):
            archives_checked += 1
            if archives_checked > ARCHIVE_SEARCH_LIMIT:
                break
        resolved = select_update_asset(release, item)
        if resolved:
            behind = _leading_version(latest["tag_name"]) > _leading_version(release["tag_name"])
            return release, resolved, (
                f"{missing}; using {release['tag_name']}. Check the file via Edit."
                if behind else None
            )
    raise MirrorError(f"{missing} or any other newer release. Choose the file via Edit.")


def _legacy_score_asset(assets, item):
    """Original scoring heuristic, kept only as a one-time fallback for
    payloads that predate stored asset_pattern/extract_file selections."""
    repo_name = item.get("name", "")
    has_extract = "extract_file" in item
    preferred_ext = ".bin" if "etaHEN" in repo_name else ".elf"

    def score_asset(name):
        name_lower = name.lower()
        if has_extract and _is_archive(name):
            return 20
        if not (name.endswith(".elf") or name.endswith(".bin")
                or (has_extract and _is_archive(name))):
            if not name.endswith(preferred_ext):
                return -1
        score = 0
        if name.endswith(preferred_ext):
            score += 5
        if "ps5" in name_lower:
            score += 10
        if "ps4" in name_lower:
            score -= 10
        if "install" in name_lower:
            score -= 5
        score -= len(name) / 100.0
        return score

    selected, best = None, -2
    for asset in assets:
        s = score_asset(asset["name"])
        if s > best:
            best, selected = s, asset
    if not (selected and best > -1):
        return None

    member_name = None
    if _is_archive(selected["name"]):
        member_name = item.get("extract_file")
        if not member_name:
            members = _list_archive_payloads(selected)
            if len(members) != 1:
                return None
            member_name = members[0]
    return {"asset": selected, "member_name": member_name}


# --------------------------------------------------------------------------- #
# Public operations
# --------------------------------------------------------------------------- #
def _slugify(title):
    """Derive a mirror ``name`` from a ``title``: lowercase, collapse every
    run of non-alphanumeric characters to a single ``-``, strip leading and
    trailing ``-``. E.g. ``"PS5 Bar Tool - All"`` -> ``"ps5-bar-tool-all"``.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", title.strip().lower())
    return slug.strip("-")


def _find_duplicate_candidate(payloads, source_url, asset_name, member_name):
    """Find an existing payload mirroring the same source AND the same
    resolved candidate (asset name + extracted member, if any). Different
    assets/files from the same source are not duplicates of each other."""
    return next(
        (p for p in payloads
         if p.get("source") == source_url
         and p.get("asset_pattern") == asset_name
         and p.get("extract_file") == member_name),
        None,
    )


def _duplicate_candidate_message(source_url, asset_name, member_name):
    suffix = f" ({member_name})" if member_name else ""
    return f"A payload from {source_url} using {asset_name}{suffix} already exists."


def _resolve_release_and_asset(url, asset_name=None, extract_file=None):
    """Shared resolution used by both add_payload and edit_payload.

    Parses ``url`` into (domain, owner, repo), fetches the latest release,
    and resolves exactly one candidate asset/member — either the caller's
    explicit ``asset_name``/``extract_file`` choice, or (if the URL itself
    points at a specific asset filename and no explicit choice was made)
    that exact filename, or via the flattened candidate list.

    Returns ``(domain, owner, repo, release, asset, member_name)``.
    Raises :class:`MirrorError` / :class:`AmbiguousAssetError`.
    """
    domain, owner, repo = get_repo_info(url)
    if not owner:
        raise MirrorError("Could not parse Git domain/owner/repo from URL.")

    release = get_latest_release(domain, owner, repo)
    if not release:
        raise MirrorError(f"Could not fetch latest release for {owner}/{repo} on {domain}.")

    assets = release.get("assets", [])

    if not asset_name:
        filename_match = re.search(r"/([^/]+\.(elf|bin|zip|rar))$", url)
        if filename_match and any(a["name"] == filename_match.group(1) for a in assets):
            asset_name = filename_match.group(1)

    resolved = resolve_candidate(assets, asset_name=asset_name, member_name=extract_file)
    return domain, owner, repo, release, resolved["asset"], resolved["member_name"]


def add_payload(url, description="", extract_file=None, asset_name=None, title=None, category=None, icon=None):
    """Add a new mirror from a release ``url``. Returns the new payload dict.

    ``asset_name``/``extract_file`` pin an explicit candidate (as returned by
    a prior :class:`AmbiguousAssetError`); otherwise the release's assets are
    resolved via the flattened candidate list, auto-selecting when there's
    exactly one plausible candidate.

    ``title``, if given, is stored as the mirror's display title, and its
    slug (see :func:`_slugify`) is used as the permanent ``name``. Otherwise
    both are derived from the repo name.

    ``category``, if given, is stored as the mirror's single free-text
    category. ``icon``, if given, is any source accepted by
    :func:`mirror_icons.normalize_icon`.

    Raises :class:`MirrorError` / :class:`DuplicateError` / :class:`AmbiguousAssetError`.
    """
    url = (url or "").strip()
    if not url:
        raise MirrorError("URL is required.")

    domain, owner, repo, release, selected_asset, member_name = _resolve_release_and_asset(
        url, asset_name=asset_name, extract_file=extract_file
    )

    payloads = load_payloads()
    source_url = f"https://{domain}/{owner}/{repo}/releases"
    if _find_duplicate_candidate(payloads, source_url, selected_asset["name"], member_name):
        raise DuplicateError(
            _duplicate_candidate_message(source_url, selected_asset["name"], member_name)
        )

    title = (title or "").strip() or repo
    item_name = _slugify(title) or payload_id(repo)
    taken = {p["name"] for p in payloads} | {_filename_stem(p).lower() for p in payloads}
    if item_name in taken:
        raise DuplicateError(
            f"A payload named {item_name!r} already exists. Set a different title."
        )
    icon_key, new_icons = _prepare_icon(icon)

    new_item = _download_and_build_item(
        item_name, item_name, source_url, release, selected_asset, member_name, description,
        title=title, category=category,
    )
    if icon_key:
        new_item["icon_key"] = icon_key
    new_item["sort_order"] = max(
        (p.get("sort_order", -1) for p in payloads), default=-1
    ) + 1
    new_item["hidden"] = False

    payloads.append(new_item)
    save_payloads(payloads, new_icons)
    return reorder_item(new_item)


def _prepare_icon(icon):
    """Normalise an icon source. Returns ``(icon_key, {icon_key: data URI})``,
    or ``(None, {})`` for an empty source."""
    if not icon or not icon.strip():
        return None, {}
    # Imported on demand: it needs Pillow, which the GitHub Action doesn't have.
    import mirror_icons

    try:
        data_uri = mirror_icons.normalize_icon(icon)
    except mirror_icons.IconError as e:
        raise MirrorError(f"Icon: {e}") from e
    key = hashlib.sha256(data_uri.encode("ascii")).hexdigest()
    return key, {key: data_uri}


def _download_and_build_item(name, stem, source_url, release, selected_asset, member_name, description, title=None, category=None):
    """Download the resolved asset (extracting ``member_name`` if it's an
    archive) and build the payload dict. Shared by add_payload and edit_payload."""
    new_version = release["tag_name"]
    filename = _payload_filename(stem, new_version, selected_asset["name"], member_name)
    _fetch_payload(selected_asset, member_name, filename)

    title = (title or "").strip()
    new_item = {
        "name": name,
        "filename": filename,
        "title": title if title and title != name else None,
        "url": f"{BASE_URL}/{filename}",
        "source": source_url,
        "source_direct": selected_asset["browser_download_url"],
        "asset_pattern": selected_asset["name"],
        "description": (description or "").strip(),
        "category": (category or "").strip() or None,
        "last_update": release["published_at"][:10],
        "version": new_version,
        "checksum": calculate_checksum(PAYLOADS_DIR / filename),
    }
    if member_name:
        new_item["extract_file"] = member_name
    return new_item


def _remove_replaced_file(old_item, new_item):
    """Delete the file ``old_item`` pointed to, unless it's still the current one."""
    old = old_item.get("filename")
    if old and old != new_item.get("filename"):
        (PAYLOADS_DIR / old).unlink(missing_ok=True)


def list_candidates_for_payload(name):
    """Read-only: fetch the latest release for an existing mirror's current
    source and return its flattened candidate list (see list_candidates),
    without persisting anything. Used by the edit UI to let the user switch
    assets/files even when the source URL itself isn't changing.

    Returns a list of dicts: {"asset_name", "member_name", "label"}.
    Raises :class:`NotFoundError` / :class:`MirrorError`.
    """
    payloads = load_payloads()
    item = next((p for p in payloads if p.get("name") == name), None)
    if item is None:
        raise NotFoundError(f"No payload named {name!r}.")

    source = item.get("source")
    if not source:
        raise MirrorError("This mirror has no source URL to resolve.")

    domain, owner, repo = get_repo_info(source)
    if not owner:
        raise MirrorError("Could not parse Git domain/owner/repo from source URL.")

    release = get_latest_release(domain, owner, repo)
    if not release:
        raise MirrorError(f"Could not fetch latest release for {owner}/{repo} on {domain}.")

    assets = release.get("assets", [])
    candidates = list_candidates(assets)
    if not candidates:
        raise MirrorError("Could not find a suitable .elf, .bin, .zip or .rar asset in the latest release.")
    return candidates


def edit_payload(name, url=None, description=None, extract_file=None, asset_name=None, title=None, category=None, icon=None):
    """Edit an existing mirror in place. Returns the updated payload dict.

    - A mirror's ``name`` and filename stem never change: ``name`` is published
      as its permanent id, which Payload Manager ties favorites and autoload to.
    - ``description``, ``title``, ``category`` and ``icon`` are patched with no
      contact to the release source. Omitted (``None``) leaves a field
      unchanged, an empty string clears it, any other value replaces it.
    - If ``url`` is omitted or unchanged and ``asset_name`` and/or
      ``extract_file`` name a different candidate than currently stored, the
      source's latest release is re-fetched and that candidate is used.
    - If ``url`` is new, the release is re-resolved exactly like add_payload
      (using ``asset_name``/``extract_file`` as an explicit pick when given).
    - The duplicate-source check excludes the item being edited itself.

    Raises :class:`MirrorError` / :class:`DuplicateError` /
    :class:`NotFoundError` / :class:`AmbiguousAssetError`.
    """
    payloads = load_payloads()
    index = next((i for i, p in enumerate(payloads) if p.get("name") == name), None)
    if index is None:
        raise NotFoundError(f"No payload named {name!r}.")
    item = payloads[index]

    # dict(item) keeps everything an edit must not reset: sort_order, hidden, ...
    updated = dict(item)
    if description is not None:
        updated["description"] = description.strip()
    if category is not None:
        updated["category"] = category.strip() or None
    if title is not None:
        title = title.strip()
        updated["title"] = title if title and title != name else None

    url = url.strip() if url else None
    if url and url != item.get("source"):
        domain, owner, repo, release, asset, member_name = _resolve_release_and_asset(
            url, asset_name=asset_name, extract_file=extract_file
        )
        source_url = f"https://{domain}/{owner}/{repo}/releases"
        others = payloads[:index] + payloads[index + 1:]
        if _find_duplicate_candidate(others, source_url, asset["name"], member_name):
            raise DuplicateError(
                _duplicate_candidate_message(source_url, asset["name"], member_name)
            )
        needs_fetch = True
    else:
        needs_fetch = (
            (asset_name is not None and asset_name != item.get("asset_pattern"))
            or (extract_file is not None and extract_file != item.get("extract_file"))
        )
        if needs_fetch:
            source_url = item["source"]
            domain, owner, repo = get_repo_info(source_url)
            release = get_latest_release(domain, owner, repo)
            if not release:
                raise MirrorError(f"Could not fetch latest release for {owner}/{repo} on {domain}.")
            resolved = resolve_candidate(
                release.get("assets", []),
                asset_name=asset_name or item.get("asset_pattern"),
                member_name=extract_file,
            )
            asset, member_name = resolved["asset"], resolved["member_name"]

    new_icons = {}
    if icon is not None:
        updated["icon_key"], new_icons = _prepare_icon(icon)

    if needs_fetch:
        rebuilt = _download_and_build_item(
            name, _filename_stem(item), source_url, release, asset, member_name,
            updated.get("description"), title=updated.get("title"),
            category=updated.get("category"),
        )
        updated.pop("extract_file", None)
        updated.update(rebuilt)
        _remove_replaced_file(item, updated)

    payloads[index] = updated
    save_payloads(payloads, new_icons)
    return reorder_item(updated)


def _update_result(status, item, message, updated=False):
    return {"updated": updated, "status": status, "item": reorder_item(item), "message": message}


def update_one(name, payloads=None, mirror_assets=None, persist=True):
    """Check a single payload for a newer release and download it if needed.

    Returns ``{"updated": bool, "status": str, "item": dict, "message": str}``.
    ``status`` is ``"updated"``, ``"current"``, or ``"attention"`` when the
    mirror's file could not be identified or fetched, or seems left behind.
    """
    own_list = payloads is None
    if own_list:
        payloads = load_payloads()
    if mirror_assets is None:
        mirror_assets = get_mirror_assets()

    item = next((p for p in payloads if p.get("name") == name), None)
    if item is None:
        raise NotFoundError(f"No payload named {name!r}.")

    source = item.get("source")
    if not source:
        return _update_result("current", item, "No source to check.")

    domain, owner, repo_name = get_repo_info(source)
    if not owner:
        return _update_result("attention", item, "Could not parse source URL.")

    try:
        release, resolved, warning = _resolve_update(domain, owner, repo_name, item)
    except MirrorError as e:
        return _update_result("attention", item, str(e))

    asset, member_name = resolved["asset"], resolved["member_name"]
    new_version = release["tag_name"]
    new_filename = _payload_filename(
        _filename_stem(item), new_version, asset["name"], member_name
    )

    needs_download = (
        item.get("version") != new_version
        or item.get("filename") != new_filename
        or new_filename not in mirror_assets
    )
    # Recorded even without a download, so the next check starts from the file
    # as it is called in this release.
    choice_changed = (
        item.get("asset_pattern") != asset["name"]
        or item.get("extract_file") != member_name
    )
    if needs_download:
        try:
            _fetch_payload(asset, member_name, new_filename)
        except MirrorError as e:
            return _update_result("attention", item, f"Update skipped: {e}")
        _remove_replaced_file(item, {"filename": new_filename})
        item["version"] = new_version
        item["filename"] = new_filename
        item["url"] = f"{BASE_URL}/{new_filename}"
        item["source_direct"] = asset["browser_download_url"]
        item["last_update"] = release["published_at"][:10]
        item["checksum"] = calculate_checksum(PAYLOADS_DIR / new_filename)

    if needs_download or choice_changed:
        item["asset_pattern"] = asset["name"]
        item.pop("extract_file", None)
        if member_name:
            item["extract_file"] = member_name
        if own_list and persist:
            save_payloads(payloads)

    message = f"Updated to {new_version}." if needs_download else f"Already up to date ({new_version})."
    if warning:
        return _update_result("attention", item, warning, updated=needs_download)
    return _update_result("updated" if needs_download else "current", item, message, needs_download)


def update_all(cleanup=False):
    """Check every payload for updates. Returns a list of per-payload results."""
    payloads = load_payloads()
    mirror_assets = get_mirror_assets()
    results = []
    for item in list(payloads):
        name = item.get("name")
        try:
            res = update_one(name, payloads=payloads, mirror_assets=mirror_assets)
        except MirrorError as e:
            res = _update_result("attention", item, str(e))
        results.append({"name": name, **res})

    # Refresh URLs to keep them in sync with filenames (as the original did).
    for item in payloads:
        if item.get("filename"):
            item["url"] = f"{BASE_URL}/{item['filename']}"

    save_payloads(payloads)
    if cleanup:
        cleanup_release_assets()
    return results


def remove_payload(name):
    """Remove a payload from the JSON and delete its local file (local only)."""
    payloads = load_payloads()
    item = next((p for p in payloads if p.get("name") == name), None)
    if item is None:
        raise NotFoundError(f"No payload named {name!r}.")

    filename = item.get("filename")
    if filename:
        path = PAYLOADS_DIR / filename
        if path.exists():
            print(f"Removing local file {filename}...")
            path.unlink()

    payloads = [p for p in payloads if p.get("name") != name]
    save_payloads(payloads)
    return {"removed": name}


def reorder_payloads(names_in_order):
    """Persist a new manual ordering for every known mirror (visible + hidden).

    ``names_in_order`` must contain exactly the current set of mirror names,
    each exactly once, in the desired order. Assigns sort_order in step
    increments and persists in one write. Returns the updated merged list.

    Raises :class:`MirrorError` if the given names don't exactly match the
    current set of known mirrors.
    """
    payloads = load_payloads()
    current_names = {p.get("name") for p in payloads}
    given_names = list(names_in_order)

    if len(given_names) != len(set(given_names)):
        raise MirrorError("Reorder list contains duplicate names.")
    if set(given_names) != current_names:
        raise MirrorError(
            "Reorder list must contain exactly the current set of mirror names."
        )

    order_index = {name: i for i, name in enumerate(given_names)}
    for item in payloads:
        item["sort_order"] = (order_index[item.get("name")] + 1) * 10

    save_payloads(payloads)
    return load_payloads()


def set_hidden(name, hidden):
    """Set a mirror's hidden status (moves it between payloads.json and
    hidden_payloads.json on the next write). Returns the updated item.

    Raises :class:`NotFoundError` if no mirror with that name exists.
    """
    payloads = load_payloads()
    item = next((p for p in payloads if p.get("name") == name), None)
    if item is None:
        raise NotFoundError(f"No payload named {name!r}.")

    item["hidden"] = bool(hidden)
    save_payloads(payloads)
    return reorder_item(item)
