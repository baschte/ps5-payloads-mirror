import asyncio
import unittest

import mirror_core
from mirror_core import asset_signature
from server import scheduler
from tests.support import MirrorTestCase, make_zip

MENU = "jamesst20/OpenLeonidaMenu"


class SignatureTest(unittest.TestCase):
    def assertSame(self, a, b):
        self.assertEqual(asset_signature(*a), asset_signature(*b))

    def assertDifferent(self, a, b):
        self.assertNotEqual(asset_signature(*a), asset_signature(*b))

    def test_same_file_across_versions(self):
        for old, new in [
            (("OpenLeonidaMenu-v0.8.0-7f296527.elf", "v0.8.0-menu"),
             ("OpenLeonidaMenu-v0.8.1-f03d22a82.elf", "v0.8.1-menu")),
            (("OpenLeonidaMenu-v0.8.0-186f5bf9-base.elf", "v0.8.0"),
             ("OpenLeonidaMenu-v0.8.1-dd0eaef1b-base.elf", "v0.8.1")),
            (("ps5debug-NG_v1.3.4.elf", "1.3.4"), ("ps5debug-NG_v1.3.5.elf", "1.3.5")),
            (("ShadowMountPlus_1.7beta1.zip", "1.7beta1"),
             ("ShadowMountPlus_1.17beta13b.zip", "1.17beta13b")),
            (("kstuff-ng-p2k-1.06.4.elf", "v1.06-p2k.4"),
             ("kstuff-ng-p2k-1.06.5.elf", "v1.06-p2k.5")),
            (("ps5-app-dumper.elf", "v1.11"), ("ps5-app-dumper_v2.00.elf", "v2.00")),
            (("a-1.0.1.elf", "v1"), ("a-2.0.3.elf", "v2")),
            (("ps5upload-14.0.24.elf", "v14.0.24"), ("ps5upload-14.0.25.elf", "v14.0.25")),
        ]:
            with self.subTest(new=new):
                self.assertSame(old, new)

    def test_variants_stay_different(self):
        for a, b in [
            (("OpenLeonidaMenu-v0.8.1-f03d22a82.elf", "v0.8.1-menu"),
             ("OpenLeonidaMenu-v0.8.1-dd0eaef1b-base.elf", "v0.8.1")),
            (("ps5-fg-ng-1.0.1-lsfg4.elf", "v1.0.1"), ("ps5-fg-ng-1.0.1.elf", "v1.0.1")),
            (("kstuff-14xx.elf", "v1.06"), ("kstuff.elf", "v1.06")),
            (("shadowmountplus.elf", "1.7"), ("ShadowMountPlus_1.7.zip", "1.7")),
        ]:
            with self.subTest(a=a):
                self.assertDifferent(a, b)


class UpdateTest(MirrorTestCase):
    def menu(self, version, sha, **kw):
        return self.release(f"v{version}-menu", {f"OpenLeonidaMenu-v{version}-{sha}.elf": b"menu" + sha.encode()}, **kw)

    def base(self, version, sha, **kw):
        return self.release(f"v{version}", {f"OpenLeonidaMenu-v{version}-{sha}-base.elf": b"base" + sha.encode()}, **kw)

    def test_renamed_file_is_updated(self):
        self.releases[MENU] = [self.menu("0.8.0", "7f296527", date="2026-12-30")]
        item = self.add(MENU)
        self.releases[MENU].insert(0, self.menu("0.8.1", "f03d22a82"))
        res = self.update(item["name"])
        self.assertEqual(res["status"], "updated")
        self.assertEqual(res["item"]["asset_pattern"], "OpenLeonidaMenu-v0.8.1-f03d22a82.elf")
        self.assertEqual(self.files(), ["openleonidamenu_v0.8.1-menu.elf"])
        saved = mirror_core.load_payloads()[0]
        self.assertEqual(saved["version"], "v0.8.1-menu")
        self.assertEqual(saved["checksum"], mirror_core.calculate_checksum(
            mirror_core.PAYLOADS_DIR / saved["filename"]))

    def test_current_mirror_is_left_alone(self):
        self.releases[MENU] = [self.menu("0.8.0", "7f296527")]
        item = self.add(MENU)
        self.mirror_assets = {item["filename"]}
        res = self.update(item["name"])
        self.assertEqual((res["status"], res["updated"]), ("current", False))

    def test_other_variant_as_latest_falls_back(self):
        self.releases[MENU] = [self.base("0.8.0", "186f5bf9", date="2026-12-30")]
        item = self.add(MENU)
        self.releases[MENU][:0] = [self.menu("0.8.1", "f03d22a82"), self.base("0.8.1", "dd0eaef1b")]
        res = self.update(item["name"])
        self.assertEqual(res["status"], "updated")
        self.assertEqual(res["item"]["version"], "v0.8.1")
        self.assertTrue(res["item"]["asset_pattern"].endswith("-base.elf"))

    def test_older_release_is_never_installed(self):
        self.releases["o/r"] = [self.release("v2", {"a.elf": b"2"}, date="2026-12-20")]
        item = self.add("o/r")
        self.releases["o/r"] = [
            self.release("v3", {"b.elf": b"3"}, date="2026-12-31"),
            self.release("v1", {"a.elf": b"1"}, date="2026-12-01"),
        ]
        res = self.update(item["name"])
        self.assertEqual((res["status"], res["updated"]), ("attention", False))
        self.assertEqual(mirror_core.load_payloads()[0]["version"], "v2")
        self.assertEqual(self.files(), ["r_v2.elf"])

    def test_file_missing_from_newer_version_is_reported(self):
        self.releases["o/r"] = [self.release("v1.0", {"a.elf": b"1"}, date="2026-12-20")]
        item = self.add("o/r")
        self.mirror_assets = {item["filename"]}
        self.releases["o/r"].insert(0, self.release("v1.1", {"renamed.elf": b"2"}))
        res = self.update(item["name"])
        self.assertEqual((res["status"], res["updated"]), ("attention", False))
        self.assertIn("v1.1", res["message"])

    def test_several_matches_are_not_guessed(self):
        self.releases["o/r"] = [self.release("v1", {"a-1.0.1.elf": b"1"}, date="2026-12-20")]
        item = self.add("o/r")
        self.releases["o/r"].insert(0, self.release("v2", {"a-2.0.1.elf": b"2", "a-2.0.2.elf": b"3"}))
        res = self.update(item["name"])
        self.assertEqual(res["status"], "attention")
        self.assertIn("a-2.0.1.elf, a-2.0.2.elf", res["message"])

    def test_archive_member_with_version_is_followed(self):
        self.releases["o/r"] = [self.release(
            "v1.0", {"pack_1.0.zip": make_zip({"pack_1.0/x-1.0.elf": b"1", "pack_1.0/y.elf": b"y"})},
            date="2026-12-20")]
        item = self.add("o/r", asset_name="pack_1.0.zip", extract_file="pack_1.0/x-1.0.elf")
        self.releases["o/r"].insert(0, self.release(
            "v1.1", {"pack_1.1.zip": make_zip({"pack_1.1/x-1.1.elf": b"2", "pack_1.1/y.elf": b"y"})}))
        res = self.update(item["name"])
        self.assertEqual(res["status"], "updated")
        self.assertEqual(res["item"]["extract_file"], "pack_1.1/x-1.1.elf")
        self.assertEqual((mirror_core.PAYLOADS_DIR / "r_v1.1.elf").read_bytes(), b"2")

    def test_failed_download_keeps_the_old_file(self):
        self.releases["o/r"] = [self.release("v1", {"a.elf": b"1"}, date="2026-12-20")]
        item = self.add("o/r")
        self.releases["o/r"].insert(0, self.release("v2", {"a.elf": b"2"}))
        del self.urls["https://example.test/v2/a.elf"]
        self.assertEqual(self.update(item["name"])["status"], "attention")
        self.assertEqual(self.files(), ["r_v1.elf"])

    def test_unreachable_source_does_not_block_others(self):
        for repo in ("o/gone", "o/ok"):
            self.releases[repo] = [self.release("v1", {"a.elf": b"1"}, date="2026-12-20")]
            self.add(repo)
        del self.releases["o/gone"]
        self.releases["o/ok"].insert(0, self.release("v2", {"a.elf": b"2"}))
        statuses = {r["name"]: r["status"] for r in mirror_core.update_all()}
        self.assertEqual(statuses, {"gone": "attention", "ok": "updated"})

    def test_scheduler_lists_and_clears_problems(self):
        self.patch(scheduler, "CONFIG_FILE", self.dir / "scheduler.json")
        self.releases["o/r"] = [self.release("v1", {"a.elf": b"1"})]
        self.add("o/r")
        releases = self.releases.pop("o/r")
        s = scheduler.Scheduler()
        asyncio.run(s._do_update())
        self.assertEqual([a["name"] for a in s.status()["attention"]], ["r"])
        self.assertIn("1 needs attention", s.status()["last_summary"])
        self.releases["o/r"] = releases
        asyncio.run(s._do_update())
        self.assertEqual(s.status()["attention"], [])


if __name__ == "__main__":
    unittest.main()
