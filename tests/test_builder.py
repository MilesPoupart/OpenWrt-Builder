import os
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from plan import ROOT, plan, render, symbols, packages
from build import fingerprint
from install_policy import install
from sources import remote


class Builder(unittest.TestCase):
    def test_matrix(self):
        for scope, expected in {"primary":3,"lede-all":2,"immortal-all":2,"r2s-compare":2,"all":4}.items():
            self.assertEqual(len(plan(scope)),expected)
        groups=plan("all","variants")
        self.assertEqual(len({i["name"] for g in groups for i in g["images"]}),12)
        self.assertEqual(len(plan("all",split=True)),6)
        self.assertEqual([g["images"][0]["name"] for g in plan()],
                         ["lede-r2s-lite","immortal-r5c-full-docker","immortal-x86-full-docker"])
        for g in groups:
            config=symbols(render(g))
            self.assertEqual(config["IB_STANDALONE"],"y")
            if g["board"]=="rockchip":
                for d in ("r2s","r5c"):
                    self.assertEqual(config["TARGET_DEVICE_rockchip_armv8_DEVICE_friendlyarm_nanopi-"+d],"y")
            self.assertEqual(len(fingerprint(g)),64)

    def test_lite_union(self):
        from plan import DATA
        required = {"luci-app-"+a for a in DATA["base_apps"]} | set(DATA["base_packages"])
        self.assertTrue({"coreutils-base64", "dropbear", "openssh-sftp-server", "fdisk"} <= required)
        self.assertTrue({"luci-app-"+a for a in (
            "cifs-mount frpc frps irqbalance linkease lucky netdata nfs oaf openlist2 "
            "samba4 vlmcsd vsftpd wrtbwmon").split()} <= required)
        for g in plan("all","variants",docker="both",split=True):
            for image in g["images"]:
                self.assertTrue(required <= set(image["required"]))
                self.assertTrue(required <= set(packages(image,required)))
                self.assertNotIn("luci-app-dockerman",required)
            config = symbols(render(g))
            self.assertTrue(all(config.get("PACKAGE_"+p)=="y" for p in required))

    def test_luci_allowlist(self):
        from plan import DATA
        base={"luci-app-"+a for a in DATA["base_apps"]}
        self.assertIn("luci-app-quickfile",base)
        self.assertNotIn("luci-app-filetransfer",base)
        for g in plan("all","variants",docker="both"):
            pool={p for i in g["images"] for p in i["required"]}
            pool.update(["luci-app-filetransfer","luci-i18n-filetransfer-zh-cn",
                         "luci-app-wireguard","luci-i18n-wireguard-zh-cn","pandownload-fake-server",
                         "luci-app-unplanned","luci-i18n-unplanned-zh-cn",
                         "luci-app-dockerman","luci-i18n-dockerman-zh-cn",
                         "luci-i18n-base-zh-cn","luci-i18n-openclash-zh-cn",
                         "luci-i18n-wol-zh-cn","nlbwmon","wireguard-tools"])
            for i in g["images"]:
                chosen=set(packages(i,pool))
                self.assertFalse({"luci-app-filetransfer","luci-i18n-filetransfer-zh-cn"} & chosen)
                self.assertTrue({"luci-app-quickfile","openssh-sftp-server","openssh-sftp-client",
                                 "dropbear","fdisk"} <= chosen)
                self.assertFalse({"luci-app-wireguard","luci-i18n-wireguard-zh-cn","pandownload-fake-server"} & chosen)
                for pkg in ("luci-proto-wireguard","wireguard-tools"):
                    self.assertEqual(pkg in chosen,i["version"]=="full")
                self.assertNotIn("luci-i18n-unplanned-zh-cn",chosen)
                self.assertEqual("luci-i18n-dockerman-zh-cn" in chosen,i["docker"])
                self.assertNotIn("luci-i18n-wol-zh-cn",chosen)
                self.assertTrue({"nlbwmon","luci-i18n-base-zh-cn",
                                 "luci-i18n-openclash-zh-cn"} <= chosen)
                apps={p for p in chosen if p.startswith("luci-app-")}
                required=(base | ({"luci-app-cpufreq"} if g["board"]=="rockchip" else set()) | ({"luci-app-oui"} if g["distro"]=="lede" else set())) if i["version"]=="lite" else {
                    p for p in i["required"] if p.startswith("luci-app-")}
                self.assertEqual(apps,required | ({"luci-app-dockerman"} if i["docker"] else set()))

    def test_optional_dependencies(self):
        from plan import requested_packages
        lite, full = plan("custom","variants","immortal/x86")[0]["images"]
        extra = {"kmod-wireguard","owntone","libffmpeg-full","libQt6Xml","node127","rblibtorrent"}
        tools = {"fdisk","libfdisk1","dropbear","openssh-sftp-server","etherwake"}
        self.assertEqual(set(requested_packages(lite, extra|tools)),tools)
        self.assertEqual(set(requested_packages(full, extra|tools)),extra|tools)
        self.assertEqual(set(packages(lite, extra)),extra)

    def test_reviewed_images(self):
        from build import missing_libraries
        self.assertFalse(missing_libraries({"libfdisk1","libblkid1","libuuid1","libsmartcols1","libncurses6"}))
        self.assertIn("libfdisk",missing_libraries({"libfdisk-tools"}))
        for g in plan("all","variants",docker="both"):
            pool={p for i in g["images"] for p in i["required"]}
            pool.update("luci-i18n-oled-zh-cn luci-i18n-wol-zh-cn mwan3 filebrowser".split())
            for item in g["images"]:
                full=item["version"]=="full"
                names=set(packages(item,pool))
                self.assertTrue(set("fdisk dropbear openssh-sftp-server openssh-sftp-client etherwake "
                                    "miniupnpd-nftables bandix dufs homebox ookla-speedtest pptpd".split()) <= names)
                for app in "filebrowser filemanager guest-wifi mwan3 wol".split():
                    self.assertNotIn("luci-app-"+app,names)
                self.assertFalse({"filebrowser","mwan3","luci-i18n-wol-zh-cn"} & names)
                for pkg in ["luci-theme-design","luci-app-design-config"]:
                    self.assertEqual(pkg in names,full)
                for pkg in ["luci-app-oled","luci-i18n-oled-zh-cn"]:
                    self.assertEqual(pkg in names,full and item["device"]=="r2s")
                self.assertEqual("luci-app-nlbwmon" in names,full and g["board"]=="x86")
                self.assertEqual("luci-app-cpufreq" in names,g["board"]=="rockchip")

    def test_imagebuilder_defaults(self):
        from build import ib_exclusions, ib_defaults
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            info="Default Packages: base luci-app-wol\nAvailable Profiles:\nr2s:\n    Packages: extra\n"
            self.assertEqual(ib_defaults(path,info,"r2s"),["base","luci-app-wol","extra"])
            (path/"default-packages").write_text("base busybox")
            self.assertEqual(ib_defaults(path,info,"r2s"),["base","busybox"])
        item=plan("custom","lite","lede/r2s")[0]["images"][0]
        defaults=["luci-app-wol","luci-app-oui","luci-app-upnp","luci-app-test",
                  "luci-i18n-test-zh-cn","luci-app-firewall","busybox","-ignored"]
        excluded=set(ib_exclusions(item,{"luci-app-wolplus"},defaults))
        self.assertTrue({"luci-app-wol",
                         "luci-app-test","luci-i18n-test-zh-cn"} <= excluded)
        self.assertFalse({"luci-app-wolplus","luci-app-upnp","luci-app-oui","luci-app-firewall","busybox","-ignored"} & excluded)

    def test_shared_manifest(self):
        from build import outputs, inventory
        with tempfile.TemporaryDirectory() as d:
            tree=Path(d)
            dest=tree/"bin/targets/rockchip/armv8"
            dest.mkdir(parents=True)
            (dest/"test-imagebuilder.tar.zst").touch()
            manifest=dest/"common.manifest"
            manifest.write_text("kernel - 6.12\nsmartdns - 1\n")
            g=plan("immortal-all","variants")[0]
            self.assertEqual(outputs(g,tree)[3:],[manifest,manifest])
            self.assertEqual(inventory(manifest),{"kernel","smartdns"})
            manifest.write_text("-bad - 1\n")
            with self.assertRaises(ValueError):
                inventory(manifest)

    def test_pool(self):
        for g in plan("all","variants",docker="both"):
            full=next(x for x in plan("all","full",docker="enabled") if x["id"]==g["id"])
            self.assertEqual(fingerprint(g),fingerprint(full))

    def test_docker_independent(self):
        from build import check_supersets
        groups=plan("all","variants",docker="both")
        self.assertEqual(len({i["name"] for g in groups for i in g["images"]}),24)
        for g in groups:
            for i in g["images"]:
                self.assertEqual("dockerd" in i["omit"],not i["docker"])
                self.assertEqual("qbittorrent" in i["omit"],i["version"]=="lite")
                self.assertFalse(set(i["required"]) & set(i["omit"]))
                self.assertIn("luci-app-easytier",i["required"])
        with tempfile.TemporaryDirectory() as tmp:
            g=groups[0]
            for i in g["images"]:
                folder=Path(tmp)/i["name"]
                folder.mkdir()
                (folder/"installed.manifest").write_text("kernel - 1\na - 1\n")
            check_supersets(g,Path(tmp))
            (Path(tmp)/g["images"][0]["name"]/"installed.manifest").write_text("kernel - 1\nb - 1\n")
            with self.assertRaisesRegex(ValueError,"missing from full"):
                check_supersets(g,Path(tmp))
        with self.assertRaises(ValueError):
            plan(docker="invalid")

    def test_reject(self):
        for spec in ("", "lede/unknown", "lede/r2s,lede/r2s","$(false)"):
            with self.assertRaises(ValueError):
                plan("custom",custom=spec)
        with self.assertRaises(ValueError):
            symbols("CONFIG_A=y\n# CONFIG_A is not set")

    def test_image_variants_from_shared_pool(self):
        from plan import DATA, requested_packages
        for group in plan("all", "variants", docker="both"):
            pool = {p for item in group["images"] for p in item["required"]}
            pool.update(DATA["docker"] + DATA["full_packages"] + DATA["excluded_packages"])
            for device, config in group["devices"].items():
                names = pool | set(config["drivers"])
                images = {(i["version"], i["docker"]): set(requested_packages(i, names))
                          for i in group["images"] if i["device"] == device}
                for enabled in (False, True):
                    self.assertLess(images["lite", enabled], images["full", enabled])
                for version in DATA["versions"]:
                    base, docker = images[version, False], images[version, True]
                    self.assertTrue(set(config["drivers"]) <= base <= docker)
                    self.assertEqual(docker - base, set(DATA["docker"]))
                    self.assertFalse(docker & set(DATA["excluded_packages"]))

    def test_upstream_branches(self):
        self.assertEqual(remote("coolsnowwolf/lede")[1], "HEAD")
        self.assertEqual(remote("immortalwrt/packages@openwrt-25.12")[1],
                         "refs/heads/openwrt-25.12")
        with self.assertRaises(ValueError):
            remote("not-a-repository")

    def test_hook(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            f=root/"etc/openclash/custom/openclash_custom_overwrite.sh"
            f.parent.mkdir(parents=True)
            f.write_text("#!/bin/sh\n# keep\nexit 0\n")
            install(root)
            first=f.read_bytes()
            install(root)
            self.assertEqual(first,f.read_bytes())
            self.assertIn(b"# keep",first)

    @unittest.skipUnless(shutil.which("ruby"),"Ruby required")
    def test_policy(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"config.yaml"
            config={"dns":{"nameserver-policy":{"private.test":["127.0.0.1:6053"]}},
                    "proxy-groups":[{"name":"🚀 手动选择","proxies":["node"]}],
                    "rules":["RULE-SET,Custom_Proxy_Domain,Proxy","GEOIP,cn,🎯 全球直连,no-resolve",
                             "RULE-SET,Custom_Port_Direct,DIRECT","MATCH,Proxy"],
                    "proxy-providers":{"sub":{"type":"http","proxy":"DIRECT","url":"https://example.org/"}}}
            f.write_text(json.dumps(config,ensure_ascii=False),encoding="utf8")
            cmd=["ruby",ROOT/"data/openclash/policy.rb",f,"testUA","auto"]
            subprocess.run(cmd,check=True)
            self.assertNotIn("dns-query",f.read_text(encoding="utf8"))
            env=dict(os.environ, BUILDER_DNS="127.0.0.1:6153", BUILDER_CN="1", BUILDER_ZT="1", BUILDER_PLAY="1")
            subprocess.run(cmd,check=True,env=env)
            data=f.read_text(encoding="utf8")
            self.assertIn("testUA",data)
            self.assertIn("private.test",data)
            self.assertIn("direct-nameserver-follow-policy: false",data)
            self.assertNotIn("no-resolve",data)
            self.assertLess(data.index("google-play"),data.index("Custom_Proxy_Domain"))
            self.assertLess(data.index("9993"),data.index("Custom_Port_Direct"))
            subprocess.run(cmd,check=True,env=env)
            self.assertIn("127.0.0.1:6153",data)
            self.assertEqual(data,f.read_text(encoding="utf8"))
            config["proxy-groups"][0]["proxies"]=["DIRECT"]
            f.write_text(json.dumps(config,ensure_ascii=False),encoding="utf8")
            before=f.read_bytes()
            subprocess.run(cmd,check=True,env=env)
            self.assertNotIn("dns-query",f.read_text(encoding="utf8"))
            self.assertIn("9993",f.read_text(encoding="utf8"))
            f.write_text("[:invalid",encoding="utf8")
            before=f.read_bytes()
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(before,f.read_bytes())
