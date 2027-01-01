import csv
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
sys.path.insert(0, str(ROOT/"patches/workarounds"))
import build
import kconfig
from check_matrix import cases
from plan import plan, render
from verify_config import check_log, compare


class Configuration(unittest.TestCase):
    def test_fail_closed(self):
        check_log("warning: override")
        for line in ["error: unexpected symbol", "recursive dependency detected!"]:
            with self.assertRaises(ValueError):
                check_log(line)
        with self.assertRaisesRegex(ValueError, "PACKAGE_strongswan-mod-kdf"):
            compare("# CONFIG_PACKAGE_strongswan-mod-kdf is not set\n",
                    "CONFIG_PACKAGE_strongswan-mod-kdf=y\n")

    def test_patch_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp).resolve() / "Makefile"
            f.write_bytes(b"one")
            args = (f, hashlib.sha256(b"one").hexdigest(), [("one","two")])
            kconfig.rewrite(*args)
            kconfig.rewrite(*args)
            self.assertEqual(f.read_bytes(), b"two")
            f.write_bytes(b"two modified")
            with self.assertRaises(ValueError):
                kconfig.rewrite(*args)
            self.assertEqual(f.read_bytes(), b"two modified")
            with self.assertRaises(ValueError):
                kconfig.apply(f.parent, "lede", "qualcommax")

    def test_matrix_coverage(self):
        entries = [entry for g in plan("all") for entry in cases(g["id"])]
        self.assertEqual(len(entries), 48)
        counts = {group["id"]: len({render(g) for g, _ in cases(group["id"])})
                  for group in plan("all")}
        self.assertEqual(counts, {"lede-rockchip":12, "lede-x86":4,
                                  "immortal-rockchip":12, "immortal-x86":4})
        self.assertEqual(len({(g["distro"], tuple(g["devices"])) for g, _ in entries}), 8)

    @patch("build.assets.install")
    def test_irqbalance_overlay(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree/"files").mkdir()
            cfg = tree/"customfeeds/packages/utils/irqbalance/files/irqbalance.config"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("config irqbalance 'irqbalance'\n\toption enabled '0'\n")
            for g in plan("all"):
                for device in g["devices"]:
                    overlay = tree/(g["id"]+"-"+device)
                    build.overlay(g,device,tree,overlay)
                    dest = overlay/"etc/config/irqbalance"
                    if device == "r2s":
                        self.assertIn("option enabled '1'",dest.read_text())
                    else:
                        self.assertFalse(dest.exists())
            self.assertIn("option enabled '0'",cfg.read_text())

    def test_legacy_index(self):
        def rows(name):
            with (ROOT/"docs"/name).open(encoding="utf-8-sig") as f:
                return list(csv.DictReader(f))
        src = {(r["profile"],r["file"]):r["LF_sha256_prefix"] for r in rows("files.csv")}
        mapping = rows("legacy-files.csv")
        self.assertEqual(len(src),len(mapping))
        for r in mapping:
            role = "x86" if r["来源"] == "x86" else "r2" if r["分支"] == "LuCI-25.12" else "r5"
            self.assertEqual(src.pop((role,r["原文件"])),r["LF_SHA256前12位"])
            self.assertTrue(r["判断依据"])
            for name in filter(None, r["新仓路径"].split("|")):
                self.assertTrue((ROOT/name).is_file(), name)
        self.assertFalse(src)
