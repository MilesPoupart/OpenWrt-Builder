from pathlib import Path
import sys
import os
import json
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
sys.path.insert(0, str(ROOT/"patches/workarounds"))
import build
import kconfig
import workaround_report as report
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
            args = (f, [("one","two")])
            kconfig.rewrite(*args)
            kconfig.rewrite(*args)
            self.assertEqual(f.read_bytes(), b"two")
            f.write_bytes(b"one one")
            with self.assertRaises(ValueError):
                kconfig.rewrite(*args)
            self.assertEqual(f.read_bytes(), b"one one")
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

    def test_upstream_patch_drift(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"scripts").mkdir()
            f = root/"scripts/package-metadata.pl"
            f.write_text("unrecognised upstream")
            with self.assertRaisesRegex(ValueError,"26444"):
                kconfig.provider_rank(root)
            self.assertEqual(f.read_text(),"unrecognised upstream")

    def test_changed_selected_and_new_packages(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tree = root/"openwrt"
            summary = root/"summary"
            (tree/"bin").mkdir(parents=True)
            before = report.snapshot(tree,"immortal")
            for pkg in ("mihomo","xray-core","upx","tailscale"):
                f=tree/report.IMMORTAL[pkg]
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_text("new")
            report.record(tree,"immortal",before)
            self.assertEqual(len(json.loads((root/"workarounds.json").read_text())),4)
            (tree/".config").write_text("CONFIG_PACKAGE_mihomo-meta=y\nCONFIG_PACKAGE_xray-core=m\nCONFIG_PACKAGE_tailscale=y\n")
            with patch.dict(os.environ,GITHUB_STEP_SUMMARY=str(summary)):
                (tree/"bin/tailscale-1.0.apk").touch()
                prior=report.artifacts(tree)
                report.summary(tree,"test")
                (tree/"bin/xray-core-1.0.apk").touch()
                report.summary(tree,"test",prior)
            lines=summary.read_text(encoding="utf8").strip().splitlines()
            selected=next(line for line in lines if "包池选中" in line)
            self.assertIn("tailscale",selected)
            self.assertNotIn("mihomo",selected)
            self.assertIn("xray-core",lines[-1])
            self.assertNotIn("tailscale",lines[-1])
