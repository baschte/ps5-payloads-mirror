import json
import unittest

import mirror_core
from tests.support import MirrorTestCase


class FeedTest(MirrorTestCase):
    def write(self, payloads, path=None):
        (path or mirror_core.JSON_FILE).write_text(json.dumps({"name": "T", "payloads": payloads}))

    def feed(self):
        return json.loads(mirror_core.JSON_FILE.read_text())

    def resave(self):
        mirror_core.save_payloads(mirror_core.load_payloads())

    def test_payload_id_matches_payload_manager(self):
        for text, expected in {
            "onionHEN": "onionhen", "PS5 Bar Tool - All": "ps5-bar-tool-all",
            "a..b_c": "a.-b_c", "_x_": "x", "Ünï": "n", "": "payload",
        }.items():
            self.assertEqual(mirror_core.payload_id(text), expected, text)

    def test_legacy_file_is_converted_once(self):
        self.write([
            {"name": "onionHEN", "title": None, "filename": "onionHEN_v1.1.0.elf", "version": "v1.1.0",
             "category": None, "url": "u"},
            {"name": "ps5-bar-tool-all", "title": "PS5 Bar Tool - All", "version": "v1"},
        ])
        self.resave()
        first = mirror_core.JSON_FILE.read_text()
        a, b = self.feed()["payloads"]
        self.assertEqual((a["id"], a["name"], a["filename"]), ("onionhen", "onionHEN", "onionHEN_v1.1.0.elf"))
        self.assertNotIn("category", a)
        self.assertEqual((b["id"], b["name"]), ("ps5-bar-tool-all", "PS5 Bar Tool - All"))
        self.assertNotIn("title", b)
        self.assertNotIn("icons_url", self.feed())
        self.resave()
        self.assertEqual(mirror_core.JSON_FILE.read_text(), first)
        self.assertEqual(mirror_core.load_payloads()[0]["title"], "onionHEN")

    def test_duplicate_ids_are_separated(self):
        self.write([{"name": "Tool"}])
        self.write([{"name": "tool"}], mirror_core.HIDDEN_JSON_FILE)
        self.assertEqual([p["name"] for p in mirror_core.load_payloads()], ["tool", "tool-2"])

    def test_legacy_filename_stem_survives_an_update(self):
        self.releases["a/onionHEN"] = [self.release("v1", {"OnionHEN.elf": b"1"}, date="2026-12-20")]
        self.write([{"name": "onionHEN", "filename": "onionHEN_v1.elf", "version": "v1",
                     "asset_pattern": "OnionHEN.elf", "source": "https://github.com/a/onionHEN/releases"}])
        self.releases["a/onionHEN"].insert(0, self.release("v2", {"OnionHEN.elf": b"2"}))
        self.assertEqual(self.update("onionhen")["item"]["filename"], "onionHEN_v2.elf")

    def test_add_without_title_shows_the_repo_name(self):
        self.releases["o/My-Tool"] = [self.release("v1", {"a.elf": b"1"})]
        self.add("o/My-Tool")
        entry = self.feed()["payloads"][0]
        self.assertEqual((entry["id"], entry["name"]), ("my-tool", "My-Tool"))

    def test_edits_keep_id_and_file(self):
        self.releases["o/r"] = [self.release("v1", {"a.elf": b"1", "b.elf": b"2"})]
        self.add("o/r", asset_name="a.elf", title="Old", category="C")
        url = mirror_core.load_payloads()[0]["url"]
        del self.releases["o/r"]  # a title edit must not need the source
        item = mirror_core.edit_payload("old", title="New Title", description="d")
        self.assertEqual((item["name"], item["title"], item["filename"], item["url"]),
                         ("old", "New Title", "old_v1.elf", url))
        self.assertEqual(self.files(), ["old_v1.elf"])

        self.releases["x/other"] = [self.release("v9", {"z.bin": b"9"})]
        item = mirror_core.edit_payload("old", url="https://github.com/x/other/releases")
        self.assertEqual((item["name"], item["title"], item["filename"], item["category"]),
                         ("old", "New Title", "old_v9.bin", "C"))
        self.assertEqual(self.files(), ["old_v9.bin"])

        self.assertIsNone(mirror_core.edit_payload("old", title="")["title"])
        self.assertEqual(self.feed()["payloads"][0]["name"], "old")

    def test_readme_shows_display_names(self):
        self.write([{"id": "a", "name": "Tool A"}, {"id": "b", "name": "b"}])
        self.resave()
        readme = mirror_core.README_FILE.read_text()
        self.assertIn("| **Tool A** |", readme)
        self.assertIn("| **b** |", readme)


if __name__ == "__main__":
    unittest.main()
