from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import build
import upstream
from plan import plan, render, symbols
from verify_config import apk_versions, lite_pool


class ApkPool(unittest.TestCase):
    def test_recipes(self):
        cases = [
            ("luci-app-aliyundrive-webdav", "PKG_PO_VERSION:=$(PKG_VERSION)-$(PKG_RELEASE)",
             "PKG_PO_VERSION:=$(PKG_VERSION)-r$(PKG_RELEASE)"),
            ("luci-theme-design", "PKG_VERSION:=5.8.0-20240106", "PKG_VERSION:=5.8.0.20240106"),
        ]
        untouched = ("# PKG_VERSION:=5.8.0-20240106\nPKG_VERSION:=2.0.0-r4\n"
                     "PKG_SOURCE_URL:=v$(PKG_VERSION)-$(PKG_RELEASE)\n"
                     "\tVersion: $(PKG_VERSION)-$(PKG_RELEASE)\n")
        for name, before, after in cases:
            with self.subTest(name=name):
                fix = upstream.APK["repair"]
                self.assertEqual(fix(name, untouched+before), untouched+after)
                self.assertEqual(fix(name, untouched+after), untouched+after)
                with patch.object(upstream, "read", return_value=before):
                    self.assertEqual(upstream.apk_version(name)[0], upstream.ACTIVE)
                with patch.object(upstream, "read", return_value=after):
                    self.assertEqual(upstream.apk_version(name)[0], upstream.CANDIDATE)

    def test_version_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree/"tmp").mkdir()
            names = ["bad","dyn","ipk","valid","kmod","off"]
            (tree/".config").write_text("CONFIG_USE_APK=y\n"+"".join(
                f"CONFIG_PACKAGE_{n}=y\n" for n in names[:-1]))
            (tree/"tmp/.packageinfo").write_text("".join(
                f"Package: {n}\nVersion: {v}\n" for n,v in zip(names,
                ["2.3.3-1","x-r5","v3.2.3","1.2-r3","<LINUX_VERSION>","1-2"])))
            with patch("verify_config.subprocess.run",return_value=subprocess.CompletedProcess(
                    [],1,"2.3.3-1\n","")) as run:
                with self.assertRaisesRegex(ValueError,"2.3.3-1: bad"):
                    apk_versions(tree)
                self.assertEqual(run.call_args.args[0][3:], ["1.2-r3","2.3.3-1"])

    def test_reject_changed_kernel(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp)/"old", Path(tmp)/"new"
            for tree, choice in ((old, "y"), (new, "m")):
                tree.mkdir()
                (tree/".config").write_text("CONFIG_KERNEL_DEBUG_INFO="+choice+"\n")
            self.assertFalse(build.stages.compatible(old, new, plan("all","lite")[0]))

    def test_pool_boundaries(self):
        for docker in ("disabled","enabled","both"):
            for lite, full, variants in zip(*(plan("all",v,split=True,docker=docker)
                    for v in ("lite","full","variants"))):
                self.assertEqual(build.fingerprint(full),build.fingerprint(variants))
                self.assertNotEqual(build.fingerprint(lite),build.fingerprint(full))
                cfg = symbols(render(lite))
                for p in ("luci-app-aliyundrive-webdav","luci-i18n-aliyundrive-webdav-zh-cn",
                          "aliyundrive-webdav","luci-theme-design","luci-app-ssr-plus",
                          "xray-core","sing-box","qbittorrent","adguardhome"):
                    self.assertEqual(cfg["PACKAGE_"+p],"n")
                for p in ("luci-app-openclash","openssh-sftp-server","fdisk","dropbear"):
                    self.assertEqual(cfg["PACKAGE_"+p],"y")
                self.assertEqual(cfg["PACKAGE_dockerd"],"n" if docker=="disabled" else "y")
                self.assertEqual(symbols(render(full))["PACKAGE_luci-theme-design"],"y")

    def test_multi_profile_forced_modules(self):
        group = plan("all","lite")[0]
        with self.assertRaisesRegex(ValueError, "luci-app-ssr-plus"):
            lite_pool(group, {"PACKAGE_luci-app-ssr-plus":"m"})
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            file = tree/"target/linux/rockchip/Makefile"
            file.parent.mkdir(parents=True)
            file.write_text("DEFAULT_PACKAGES += kmod-usb2 luci-app-ssr-plus\n$(eval $(call BuildTarget))\n")
            build.customize.rockchip_defaults(tree)
            build.customize.rockchip_defaults(tree)
            self.assertEqual(file.read_text().count("filter-out"), 1)

    def test_table_columns(self):
        md = upstream.summary([("两套源码","test",upstream.ACTIVE,"a|b\nc"),
                               ("OpenWrt main","test",upstream.UNKNOWN,"timeout")])
        rows = [r for r in md.splitlines() if r.startswith("|")]
        self.assertEqual(len(rows),6)
        for row in rows:
            self.assertEqual(len(re.findall(r"(?<!\\)\|",row)),5)
        self.assertEqual(md.count("<details>"),md.count("</details>"))

    @unittest.skipUnless(sys.platform=="linux", "Actions shell")
    def test_summary_only_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work/"tools").mkdir()
            script = work/"tools/build.py"
            runner = build.ROOT/".github/phase.sh"
            summary = work/"summary"
            env = dict(os.environ, RUNNER_TEMP=tmp, GITHUB_STEP_SUMMARY=str(summary),
                       SPLIT="false", PHASE="packages", STAGE="all", GROUP="group",
                       SCOPE="all", PAIRS="", PRESET="lite", DOCKER_MODE="both", MODE="incremental")
            script.write_text('import os\nassert "GITHUB_STEP_SUMMARY" not in os.environ\n')
            subprocess.run(["bash",runner],cwd=work,env=env,check=True)
            self.assertFalse(summary.exists())
            script.write_text('print("ERROR: package/community/demo failed to build")\nexit(1)\n')
            result = subprocess.run(["bash",runner],cwd=work,env=env,capture_output=True)
            self.assertEqual(result.returncode,1)
            self.assertIn("package/community/demo",summary.read_text())

    @unittest.skipUnless(sys.platform=="linux", "LEDE converter")
    def test_legacy_dump(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree/"tmp").mkdir()
            (tree/"scripts").mkdir()
            (tree/".config").write_text("CONFIG_USE_APK=y\nCONFIG_PACKAGE_luci-app-test=y\nCONFIG_PACKAGE_demo=y\n")
            (tree/"tmp/.packageinfo").write_text("Package: luci-app-test\nVersion: 1.0-1\nPackage: demo\nVersion: 2.0-1\n")
            (tree/"scripts/apk-version.sh").write_text("sed 's/-1$/-r1/'\n")
            apk = tree/"apk"
            apk.write_text('#!/bin/sh\ntest "$*" = "version --check 1.0-r1"\n')
            apk.chmod(0o755)
            apk_versions(tree,apk)
