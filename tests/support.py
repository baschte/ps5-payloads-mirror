"""Shared test setup: temporary data files and a fake release source."""

import contextlib
import io
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

import mirror_core

_PATHS = {
    "JSON_FILE": "payloads.json",
    "HIDDEN_JSON_FILE": "hidden_payloads.json",
    "ICONS_FILE": "icons.json",
    "HIDDEN_ICONS_FILE": "hidden_icons.json",
    "README_FILE": "README.md",
    "PAYLOADS_DIR": "payloads",
}


def _vint(n):
    out = bytearray()
    while True:
        out.append((n & 0x7F) | (0x80 if n > 0x7F else 0))
        n >>= 7
        if not n:
            return bytes(out)


def make_rar(members):
    """A minimal RAR5 archive with uncompressed members."""
    def block(body, data=b""):
        header = _vint(len(body)) + body
        return zlib.crc32(header).to_bytes(4, "little") + header + data

    out = b"Rar!\x1a\x07\x01\x00" + block(_vint(1) + _vint(0) + _vint(0))
    for name, data in members.items():
        raw = name.encode()
        out += block(
            _vint(2) + _vint(2) + _vint(len(data)) + _vint(4) + _vint(len(data)) + _vint(0o100644)
            + zlib.crc32(data).to_bytes(4, "little") + _vint(0) + _vint(1) + _vint(len(raw)) + raw,
            data,
        )
    return out + block(_vint(5) + _vint(0) + _vint(0))


def make_zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buffer.getvalue()


class MirrorTestCase(unittest.TestCase):
    """Redirects all data files to a temp dir and all network access to fakes.

    ``self.releases`` maps ``"owner/repo"`` to releases made by :meth:`release`,
    newest first; the first stable one acts as the "latest" release.
    """

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.releases = {}
        self.urls = {}
        self.mirror_assets = set()

        for attr, filename in _PATHS.items():
            self.patch(mirror_core, attr, self.dir / filename)
        self.patch(mirror_core, "BASE_DIR", self.dir)
        self.patch(mirror_core, "_POST_WRITE_HOOKS", [])
        self.patch(mirror_core, "_fetch_release_api", self._fetch_release_api)
        self.patch(mirror_core, "get_mirror_assets", lambda: self.mirror_assets)
        self.patch(mirror_core.urllib.request, "urlopen", self._urlopen)
        stdout = contextlib.redirect_stdout(io.StringIO())
        stdout.__enter__()
        self.addCleanup(stdout.__exit__, None, None, None)

    def patch(self, target, attr, value):
        patcher = mock.patch.object(target, attr, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _fetch_release_api(self, domain, owner, repo, path, limit_param=None):
        releases = self.releases.get(f"{owner}/{repo}")
        if releases is None:
            return None
        if path == "releases":
            return releases
        return next((r for r in releases if not r["prerelease"]), None)

    def _urlopen(self, request, timeout=None):
        url = getattr(request, "full_url", request)
        if url not in self.urls:
            raise OSError(f"not reachable: {url}")
        return io.BytesIO(self.urls[url])

    def release(self, tag, files, date="2026-12-31", prerelease=False):
        """A release; ``files`` maps asset names to content."""
        assets = []
        for name, data in files.items():
            url = f"https://example.test/{tag}/{name}"
            self.urls[url] = data
            assets.append({"name": name, "browser_download_url": url})
        return {
            "tag_name": tag, "published_at": f"{date}T00:00:00Z",
            "prerelease": prerelease, "draft": False, "assets": assets,
        }

    def add(self, repo, **kwargs):
        return mirror_core.add_payload(f"https://github.com/{repo}/releases", **kwargs)

    def update(self, name):
        return mirror_core.update_one(name)

    def files(self):
        return sorted(p.name for p in mirror_core.PAYLOADS_DIR.iterdir())
