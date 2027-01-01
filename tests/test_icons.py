import base64
import io
import json
import random
import unittest

from PIL import Image

import mirror_core
from mirror_core import MirrorError
from mirror_icons import IconError, normalize_icon
from tests.support import MirrorTestCase

SVG = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'


def image_bytes(fmt, size=(300, 200), mode="RGB", noise=False):
    image = Image.new(mode, size, (200, 30, 60, 0)[: len(mode)])
    if noise:
        image = Image.frombytes(mode, size, random.Random(1).randbytes(size[0] * size[1] * len(mode)))
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def upload(data, mime="image/png"):
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def decode(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))


class NormalizeTest(MirrorTestCase):
    def check(self, uri, *kinds):
        self.assertTrue(uri.startswith(tuple(f"data:image/{k};base64," for k in kinds)), uri[:40])
        self.assertLessEqual(len(uri), 12_288)

    def test_raster_formats_are_scaled_and_converted(self):
        for fmt in ("PNG", "JPEG", "WEBP", "GIF"):
            with self.subTest(fmt):
                uri = normalize_icon(upload(image_bytes(fmt)))
                self.check(uri, "png", "jpeg")
                self.assertEqual(decode(uri).size, (128, 85))

    def test_hard_to_compress_images_fit(self):
        for mode in ("RGB", "RGBA"):
            with self.subTest(mode):
                self.check(normalize_icon(upload(image_bytes("PNG", (1024, 1024), mode, noise=True))), "png", "jpeg")

    def test_transparency_is_kept(self):
        uri = normalize_icon(upload(image_bytes("PNG", mode="RGBA")))
        self.assertEqual(decode(uri).convert("RGBA").getpixel((0, 0))[3], 0)

    def test_svg(self):
        self.assertEqual(normalize_icon(upload(SVG, "image/svg+xml")), upload(SVG, "image/svg+xml"))
        with self.assertRaisesRegex(IconError, "PNG"):
            normalize_icon(upload(SVG + b" " * 10_000, "image/svg+xml"))

    def test_urls(self):
        png = image_bytes("PNG")
        self.urls = {
            "https://example.test/i.png": png,
            "https://github.com/jamesst20.png": png,
            "https://raw.githubusercontent.com/o/r/main/a/i.png": png,
        }
        for source in ("https://example.test/i.png", "@jamesst20", "https://github.com/jamesst20",
                       "https://github.com/o/r/blob/main/a/i.png"):
            with self.subTest(source):
                self.check(normalize_icon(source), "png", "jpeg")

    def test_unusable_sources(self):
        self.urls = {"https://example.test/big": b"x" * (5 * 1024 * 1024 + 1),
                     "https://example.test/html": b"<html></html>"}
        for source in ("https://example.test/big", "https://example.test/html", "https://example.test/404",
                       "file:///etc/hosts", "icon.png", "data:image/png;base64,###",
                       upload(b"x" * (5 * 1024 * 1024 + 9))):
            with self.subTest(source[:40]), self.assertRaises(IconError):
                normalize_icon(source)


class StorageTest(MirrorTestCase):
    def setUp(self):
        super().setUp()
        for repo in ("o/a", "o/b"):
            self.releases[repo] = [self.release("v1", {f"{repo[2:]}.elf": b"1"})]
        self.icon = upload(SVG, "image/svg+xml")

    def read(self, path):
        return json.loads(path.read_text())

    def test_shared_icon_then_orphan(self):
        key = self.add("o/a", icon=self.icon)["icon_key"]
        self.assertEqual(self.add("o/b", icon=self.icon)["icon_key"], key)
        feed = self.read(mirror_core.JSON_FILE)
        self.assertEqual(feed["icons_url"], "icons.json")
        self.assertEqual([p["icon_key"] for p in feed["payloads"]], [key, key])
        self.assertEqual(self.read(mirror_core.ICONS_FILE), {"icons": {key: self.icon}})

        mirror_core.edit_payload("a", icon="")
        self.assertIn(key, self.read(mirror_core.ICONS_FILE)["icons"])
        mirror_core.remove_payload("b")
        self.assertEqual(self.read(mirror_core.ICONS_FILE), {"icons": {}})
        self.assertNotIn("icons_url", self.read(mirror_core.JSON_FILE))

    def test_hidden_icon_stays_private_and_returns(self):
        key = self.add("o/a", icon=self.icon)["icon_key"]
        mirror_core.set_hidden("a", True)
        self.assertEqual(self.read(mirror_core.ICONS_FILE), {"icons": {}})
        self.assertIn(key, self.read(mirror_core.HIDDEN_ICONS_FILE)["icons"])
        mirror_core.set_hidden("a", False)
        self.assertEqual(self.read(mirror_core.ICONS_FILE), {"icons": {key: self.icon}})
        self.assertEqual(self.read(mirror_core.HIDDEN_ICONS_FILE), {"icons": {}})

    def test_icon_survives_update_and_source_edit(self):
        key = self.add("o/a", icon=self.icon)["icon_key"]
        self.releases["o/a"].insert(0, self.release("v2", {"a.elf": b"2"}))
        self.assertEqual(self.update("a")["item"]["icon_key"], key)
        item = mirror_core.edit_payload("a", url="https://github.com/o/b/releases")
        self.assertEqual(item["icon_key"], key)

    def test_rejected_icon_changes_nothing(self):
        self.add("o/a")
        before = mirror_core.JSON_FILE.read_text()
        with self.assertRaisesRegex(MirrorError, "Icon"):
            mirror_core.edit_payload("a", title="X", icon="nope")
        self.assertEqual(mirror_core.JSON_FILE.read_text(), before)
        with self.assertRaises(MirrorError):
            self.add("o/b", icon="nope")
        self.assertEqual(self.files(), ["a_v1.elf"])

    def test_no_icon_file_is_created_without_icons(self):
        self.add("o/a")
        self.assertFalse(mirror_core.ICONS_FILE.exists())


if __name__ == "__main__":
    unittest.main()
