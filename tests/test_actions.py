import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
sys.path.insert(0, str(ROOT/"patches/workarounds"))
import build
import feeds


class Actions(unittest.TestCase):
    def test_recipe_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            recipe = Path(tmp).resolve()/"Makefile"
            data = b"DEPENDS:=+msd_lite +luci-app-xupnpd +rtp2httpd"
            recipe.write_bytes(data)
            args = recipe, b" +luci-app-xupnpd", b""
            feeds.checked(*args)
            feeds.checked(*args)
            self.assertEqual(recipe.read_bytes(), b"DEPENDS:=+msd_lite +rtp2httpd")
            recipe.write_bytes(b"LUCI_DEPENDS:=+msd_lite +rtp2httpd +luci-app-xupnpd\r\n")
            feeds.checked(*args)
            self.assertEqual(recipe.read_bytes(), b"LUCI_DEPENDS:=+msd_lite +rtp2httpd\r\n")
            recipe.write_bytes(data+b" +luci-app-xupnpd +other")
            with self.assertRaises(ValueError):
                feeds.checked(*args)
            self.assertEqual(recipe.read_bytes(), data+b" +luci-app-xupnpd +other")

    def test_restored_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = root/"customfeeds/luci/applications/luci-app-xupnpd/Makefile"
            recipe.parent.mkdir(parents=True)
            recipe.touch()
            with patch.object(feeds, "checked") as check:
                feeds.apply(root, "lede")
                check.assert_not_called()

    def test_failed_verification_reports_and_cleans(self):
        def fail(group, tree):
            (tree.parent/"openwrt-defconfig.log").write_text("dependency does not exist")
            raise ValueError("failed prepare")

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work/"out").mkdir()
            output = work/"output"
            with patch.dict(os.environ, GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=""), \
                 patch.object(build, "capacity"), patch.object(build, "fingerprint", return_value="test"), \
                 patch.object(build, "prepare", side_effect=fail):
                with self.assertRaisesRegex(ValueError, "failed prepare"):
                    build.verify_group({"id": "lede-rockchip"}, work)
            out = Path(output.read_text().strip().split("=", 1)[1])
            report = json.loads((out/"verification.json").read_text())
            self.assertFalse(report["passed"])
            self.assertEqual(report["dependency_warnings"], 1)
            self.assertTrue((out/"defconfig.log").exists())
            self.assertFalse(list(work.glob("verify-*")))
