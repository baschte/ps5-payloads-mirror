import json
import os
import subprocess
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import mirror_core
from server import auth, git_ops, main
from tests.support import MirrorTestCase
from tests.test_icons import SVG, image_bytes, upload

URL = "https://github.com/o/r/releases"


class ApiTest(MirrorTestCase):
    def setUp(self):
        super().setUp()
        self.releases["o/r"] = [self.release("v1", {"a.elf": b"1"})]
        self.client = TestClient(main.app)  # no "with": background jobs stay off

    def test_icon_lifecycle(self):
        icon = upload(SVG, "image/svg+xml")
        res = self.client.post("/api/payloads", json={"url": URL, "icon": icon})
        self.assertEqual((res.status_code, res.json()["icon"]), (201, icon))

        self.urls["https://example.test/i.webp"] = image_bytes("WEBP")
        res = self.client.put("/api/payloads/r", json={"icon": "https://example.test/i.webp"})
        by_url = res.json()["icon"]
        self.assertTrue(by_url.startswith("data:image/"))
        self.assertNotEqual(by_url, icon)

        res = self.client.put("/api/payloads/r", json={"title": "Tool"})
        self.assertEqual((res.json()["icon"], res.json()["name"]), (by_url, "r"))
        self.assertEqual(self.client.get("/api/payloads").json()[0]["icon"], by_url)
        self.assertEqual(list(self.client.get("/icons.json").json()["icons"].values()), [by_url])
        # The icon data itself must not leak into the catalog.
        self.assertNotIn("icon", self.client.get("/payloads.json").json()["payloads"][0])

        res = self.client.put("/api/payloads/r", json={"icon": "nope"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("http(s)", res.json()["detail"])

        self.assertIsNone(self.client.put("/api/payloads/r", json={"icon": ""}).json()["icon"])

    def test_icon_catalog_is_public(self):
        with mock.patch.object(auth, "AUTH_ENABLED", True):
            self.assertEqual(self.client.get("/api/payloads").status_code, 401)
            res = self.client.get("/icons.json")
        self.assertEqual((res.status_code, res.json()), (200, {"icons": {}}))
        self.assertEqual(res.headers["access-control-allow-origin"], "*")

    def test_update_reports_status(self):
        self.client.post("/api/payloads", json={"url": URL})
        self.releases["o/r"] = [self.release("v2", {"b.elf": b"2"})]
        self.assertEqual(self.client.post("/api/payloads/r/update").json()["status"], "attention")
        self.assertEqual(self.client.post("/api/payloads/update-all").json()[0]["status"], "attention")


class PublishTest(MirrorTestCase):
    def git(self, *args, cwd=None):
        return subprocess.run(
            ["git", *args], cwd=cwd or self.dir, check=True, capture_output=True, text=True).stdout

    def test_only_public_files_are_published(self):
        env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        self.enterContext(mock.patch.dict(os.environ, env))
        for key in ("GIT_USERNAME", "GIT_PASSWORD", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL"):
            self.patch(git_ops, key, "test")
        remote = self.dir / "remote.git"
        self.git("init", "-q", "--bare", "-b", "main", str(remote))
        self.git("init", "-q", "-b", "main")
        mirror_core.README_FILE.write_text("x")
        self.git("add", "README.md")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "init")
        self.git("push", "-q", str(remote), "main")
        self.patch(git_ops, "_https_remote", lambda: str(remote))

        def published():
            return self.git("ls-tree", "--name-only", "main", cwd=remote).split()

        self.releases["o/a"] = [self.release("v1", {"a.elf": b"1"})]
        self.releases["o/b"] = [self.release("v1", {"b.elf": b"1"})]
        self.add("o/a")
        self.assertTrue(git_ops.has_changes())
        self.assertTrue(git_ops.commit_and_push()["pushed"])
        self.assertEqual(published(), ["README.md", "payloads.json"])

        self.add("o/b", icon=upload(SVG, "image/svg+xml"))
        mirror_core.set_hidden("b", True)
        mirror_core.edit_payload("a", icon=upload(image_bytes("PNG")))
        self.assertTrue(git_ops.commit_and_push()["pushed"])
        self.assertEqual(published(), ["README.md", "icons.json", "payloads.json"])
        icons = json.loads(self.git("show", "main:icons.json", cwd=remote))["icons"]
        self.assertEqual(len(icons), 1)
        self.assertFalse(git_ops.has_changes())


if __name__ == "__main__":
    unittest.main()
