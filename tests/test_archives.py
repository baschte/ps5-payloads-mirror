import shutil
import unittest
from unittest import mock

import mirror_core
from mirror_core import AmbiguousAssetError, DuplicateError, MirrorError
from tests.support import MirrorTestCase, make_rar, make_zip

needs_bsdtar = unittest.skipUnless(shutil.which("bsdtar"), "bsdtar is not installed")


class ArchiveTest(MirrorTestCase):
    def add_archive(self, name, data, **kwargs):
        self.releases["o/r"] = [self.release("v1", {name: data})]
        return self.add("o/r", **kwargs)

    def check_extracts(self, name, make):
        item = self.add_archive(name, make({"dir/tool.elf": b"payload", "readme.txt": b"x"}))
        self.assertEqual(item["extract_file"], "dir/tool.elf")
        self.assertEqual((mirror_core.PAYLOADS_DIR / "r_v1.elf").read_bytes(), b"payload")
        self.assertEqual(self.files(), ["r_v1.elf"])

    def test_zip(self):
        self.check_extracts("a.zip", make_zip)

    @needs_bsdtar
    def test_rar(self):
        self.check_extracts("a.rar", make_rar)

    @needs_bsdtar
    def test_rar_with_several_members_asks(self):
        data = make_rar({"a.elf": b"1", "b.bin": b"2"})
        with self.assertRaises(AmbiguousAssetError) as ctx:
            self.add_archive("a.rar", data)
        self.assertEqual([c["member_name"] for c in ctx.exception.candidates], ["a.elf", "b.bin"])
        item = self.add_archive("a.rar", data, asset_name="a.rar", extract_file="b.bin")
        self.assertEqual(item["filename"], "r_v1.bin")

    @needs_bsdtar
    def test_rar_member_name_is_not_a_pattern(self):
        item = self.add_archive(
            "a.rar", make_rar({"tool1.elf": b"wrong", "tool[1].elf": b"right", "x*.elf": b"y"}),
            asset_name="a.rar", extract_file="tool[1].elf")
        self.assertEqual((mirror_core.PAYLOADS_DIR / item["filename"]).read_bytes(), b"right")

    @needs_bsdtar
    def test_rar_is_updated(self):
        item = self.add_archive("a.rar", make_rar({"t.elf": b"1"}))
        self.releases["o/r"].insert(0, self.release("v2", {"a.rar": make_rar({"t.elf": b"2"})}))
        self.assertEqual(self.update(item["name"])["status"], "updated")
        self.assertEqual((mirror_core.PAYLOADS_DIR / "r_v2.elf").read_bytes(), b"2")

    def test_damaged_archive(self):
        for name in ("a.zip", "a.rar"):
            with self.subTest(name), self.assertRaisesRegex(MirrorError, name):
                self.add_archive(name, b"not an archive")
        self.assertEqual(mirror_core.load_payloads(), [])

    def test_missing_tool(self):
        with mock.patch.object(mirror_core.subprocess, "Popen", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(MirrorError, "bsdtar"):
                self.add_archive("a.rar", make_rar({"t.elf": b"1"}))

    def test_size_limit_leaves_no_file(self):
        self.patch(mirror_core, "MAX_MEMBER_BYTES", 3)
        with self.assertRaisesRegex(MirrorError, "larger"):
            self.add_archive("a.zip", make_zip({"t.elf": b"1234"}))
        self.assertEqual(self.files(), [])

    def test_second_repo_of_the_same_name_needs_a_title(self):
        for owner in ("EchoStretch", "zefie"):
            self.releases[f"{owner}/ps5-app-dumper"] = [
                self.release("v1", {"ps5-app-dumper.elf": owner.encode()})]
        self.add("EchoStretch/ps5-app-dumper")
        with self.assertRaisesRegex(DuplicateError, "title"):
            self.add("zefie/ps5-app-dumper")
        item = self.add("zefie/ps5-app-dumper", title="PS5 App Dumper (zefie)")
        self.assertEqual(item["name"], "ps5-app-dumper-zefie")
        self.assertEqual(len(mirror_core.load_payloads()), 2)


if __name__ == "__main__":
    unittest.main()
