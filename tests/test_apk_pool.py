from pathlib import Path
import os
import re
import runpy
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

    @unittest.skipUnless(sys.platform=="linux", "GNU Make")
    def test_nginx_apk_bounds_and_conflicts(self):
        fix = runpy.run_path(str(build.ROOT/"patches/workarounds/nginx-apk.py"))["repair"]
        util = "nginx-ssl-util"
        for suffix in ("$(if $(CONFIG_NGINX_PCRE),,-nopcre)", ""):
            recipe = "  EXTRA_DEPENDS:=" + util + suffix + " (>=1.5-1) (<2)\n"
            conflict = "  CONFLICTS:=nginx-ssl-util-nopcre,\n"
            repaired = fix("nginx", recipe)
            self.assertEqual(fix("nginx", repaired), repaired)
            newer = recipe.replace("(>=1.5-1) (<2)", "(>=1.5-r1)")
            self.assertEqual(fix("nginx", newer), newer)
            source = ("comma:=,\ndefine Package/test\n" + repaired + fix("nginx-util", conflict)
                      + "endef\n$(eval $(Package/test))\n$(info $(EXTRA_DEPENDS)|$(CONFLICTS))\nall: ;\n")
            for pcre in ("", "y"):
                name = util + ("-nopcre" if suffix and not pcre else "")
                for apk in ("", "y"):
                    result = subprocess.check_output(
                        ["make", "-s", "-f", "-", "CONFIG_USE_APK="+apk, "CONFIG_NGINX_PCRE="+pcre],
                        input=source, text=True).strip()
                    bounds = name + " (>=1.5-1)" + (", "+name if apk else "") + " (<2)"
                    self.assertEqual(result, bounds+"|"+util+"-nopcre"+("" if apk else ","))

    def test_arm_apk_probe(self):
        recipe = "ARCH_HEXCODE=aa64\nPKG_SOURCE_VERSION:=$(ARCH_HEXCODE)\n"
        with patch.object(upstream, "read", side_effect=["[0-9a-f]{7,}"]+[recipe]*3):
            self.assertEqual(upstream.arm_apk("lede")[0], upstream.ACTIVE)
        with patch.object(upstream, "read", return_value="unknown"):
            self.assertEqual(upstream.arm_apk("lede")[0], upstream.REVIEW)
        self.assertEqual(upstream.LEDE_APK["repair"](recipe+"PKG_APK_VERSION:=1.0-r1"),
                         recipe+"PKG_APK_VERSION:=1.0-r1")

    @unittest.skipUnless(sys.platform=="linux", "GNU Make")
    def test_arm_apk_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp).resolve()
            name = "ddnsto"
            recipe = tree/"package/community"/name/"Makefile"
            recipe.parent.mkdir(parents=True)
            original = ("PKG_SOURCE_DATE:=4.2.9\nPKG_RELEASE:=2\nARCH_HEXCODE=aa64\n"
                        "PKG_SOURCE_VERSION:=$(ARCH_HEXCODE)\n"
                        "APK_VERSION_ddnsto:=$(or $(PKG_APK_VERSION),original)\n")
            repair = upstream.LEDE_APK["repair"]
            recipe.write_text(repair(original))
            self.assertEqual(repair(recipe.read_text()), recipe.read_text())
            for arch, apk, expected in [("aa64","y","4.2.9~aa64-r2"),("aa64","","original"),
                                        ("8664","y","original")]:
                with patch.dict(os.environ, CONFIG_USE_APK=apk):
                    recipe.write_text(repair(original).replace("ARCH_HEXCODE=aa64", "ARCH_HEXCODE="+arch))
                    self.assertEqual(list(build.verify_config.dynamic_versions(tree, {"PACKAGE_ddnsto":"y"})),
                                     [(name, expected)])
            self.assertEqual(list(build.verify_config.dynamic_versions(tree, {})), [])

    @unittest.skipUnless(sys.platform=="linux", "GNU Make")
    def test_dynamic_linkease_before_make(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree/"tmp").mkdir()
            (tree/"scripts").mkdir()
            (tree/"scripts/apk-version.sh").write_text("cat\n")
            (tree/"tmp/.packageinfo").write_text("Package: ddnsto\nVersion: 2\n")
            (tree/".config").write_text("CONFIG_USE_APK=y\nCONFIG_TARGET_rockchip=y\nCONFIG_PACKAGE_ddnsto=y\n")
            apk = tree/"apk"
            apk.write_text('#!/bin/sh\necho "$3"\nexit 1\n')
            apk.chmod(0o755)
            with patch("verify_config.dynamic_versions", return_value=[("ddnsto","4.2.9-aa64-r2")]):
                with self.assertRaisesRegex(ValueError,"4.2.9-aa64-r2: ddnsto"):
                    apk_versions(tree, apk)

    @unittest.skipUnless(sys.platform=="linux", "GNU Make")
    def test_luci_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp).resolve()
            feed = tree/"customfeeds/luci"
            app = feed/"applications/a"
            app.mkdir(parents=True)
            (tree/"alias").symlink_to(app)
            mk = feed/"luci.mk"
            mk.write_text("define findrev\nfallback\nendef\nPKG_PO_VERSION?=$(call findrev)\n")
            origins = {"customfeeds/luci": ("feed","a"), "customfeeds/luci/applications/a": ("app","b")}
            with patch.object(build.sources, "luci_revision", side_effect=lambda key,sha:key):
                build.customize.luci_versions(tree, origins)
            for cwd, expected in [(feed,"feed"),(tree/"alias","app"),(tree,"fallback")]:
                out = subprocess.check_output(["make","-sn","-f",str(mk),"-f","-","TOPDIR="+str(tree),"probe"],
                    input="probe:\n\t$(info VERSION=$(PKG_PO_VERSION))\n\t@:\n",cwd=cwd,text=True)
                self.assertIn("VERSION="+expected, out)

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
            self.assertFalse(build.stages.compatible(old, new))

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
                       OWRT_SPLIT="false", OWRT_PHASE="packages", OWRT_STAGE="all", OWRT_GROUP="group",
                       OWRT_SCOPE="all", OWRT_PAIRS="", OWRT_PRESET="lite", OWRT_DOCKER_MODE="both", OWRT_MODE="incremental")
            script.write_text('import os\nassert "GITHUB_STEP_SUMMARY" not in os.environ\n')
            subprocess.run(["bash",runner],cwd=work,env=env,check=True)
            self.assertFalse(summary.exists())
            script.write_text('print("ERROR: package/community/demo failed to build")\nexit(1)\n')
            result = subprocess.run(["bash",runner],cwd=work,env=env,capture_output=True)
            self.assertEqual(result.returncode,1)
            self.assertIn("package/community/demo",summary.read_text())
            self.assertIn(b"::error::ERROR: package/community/demo failed to build", result.stdout)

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
