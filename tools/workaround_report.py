"""Report only observed source changes, package selection and build evidence."""
from contextlib import nullcontext
import sys
import hashlib
import json
import os
from plan import symbols
from sources import LEDE_RECIPES

COMMUNITY = "package/community/"
HELLO = COMMUNITY + "helloworld/"
PACKAGES = "customfeeds/packages/"
COMMON = {
    "luci-i18n-aliyundrive-webdav-zh-cn": COMMUNITY+"luci-app-aliyundrive-webdav/Makefile",
    "luci-theme-design": COMMUNITY+"luci-theme-design/Makefile",
    "tuic-client": HELLO+"tuic-client/patches/001-Fix-rust-stable-build.patch",
    "luci-app-openvpn-server": COMMUNITY+"luci-app-openvpn-server/Makefile",
    "luci-app-ipsec-server": COMMUNITY+"luci-app-ipsec-server/Makefile",
}
LEDE = {
    "nginx-ssl": PACKAGES+"net/nginx/Makefile",
    "nginx-ssl-util": PACKAGES+"net/nginx-util/Makefile",
    **{name: COMMUNITY+name+"/Makefile" for name in ("ddnsto","linkease","linkease-common-bin")},
    "base-files": "package/base-files/files/lib/preinit/80_mount_root",
    "kmod-mt76-usb": "package/kernel/mt76/Makefile",
    **{pkg: PACKAGES+path for pkg, (_,path) in LEDE_RECIPES.items()},
    "gn": HELLO+"gn/Makefile",
    "luci-app-netspeedtest": COMMUNITY+"netspeedtest/luci-app-netspeedtest/Makefile",
    "luci-app-msd_lite": "customfeeds/luci/applications/luci-app-msd_lite/Makefile",
    "dockerd": PACKAGES+"utils/dockerd/Makefile",
    "QCA ECM 隔离": "package/qca/qca-nss-ecm/Makefile",
}
IMMORTAL = {
    **{app: PACKAGES+"net/"+app+"/Makefile" for app in ("adguardhome","cloudflared","tailscale")},
    "telegraf": PACKAGES+"utils/telegraf/Makefile",
    **{app: HELLO+app+"/Makefile" for app in ("mihomo","xray-core","upx")},
    "Kconfig 生成器": "scripts/package-metadata.pl",
}
SPECIAL = {"QCA ECM 隔离","Kconfig 生成器"}


def snapshot(tree, distro):
    def digest(path):
        if path.is_dir():
            return {str(f.relative_to(path)):digest(f) for f in path.rglob("*") if f.is_file()}
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    paths = COMMON | (LEDE if distro=="lede" else IMMORTAL)
    return {name:digest(tree/path) for name,path in paths.items()}


def record(tree, distro, before):
    after = snapshot(tree,distro)
    changed = sorted(k for k in before if before[k] != after[k])
    (tree.parent/"workarounds.json").write_text(json.dumps(changed))


def artifacts(tree):
    return {p: p.stat().st_mtime_ns for p in (tree/"bin").rglob("*.apk")}


def summary(tree, group, prior=None, phase="imagebuilder"):
    dest = os.getenv("GITHUB_STEP_SUMMARY")
    log = tree.parent/"workarounds.json"
    if not log.exists():
        return
    changes = json.loads(log.read_text())
    config = symbols((tree/".config").read_text())
    selected = sorted(pkg for pkg in changes if pkg not in SPECIAL
                      if config.get("PACKAGE_"+pkg) in ("y","m"))
    def names(values):
        return "、".join(values) or "无"

    with (open(dest,"a",encoding="utf8") if dest else nullcontext(sys.stdout)) as out:
        if prior is None:
            print(f"\n### {group} 临时修复\n",file=out)
            print(f"- 当前源码树中有改动的项目　{names(changes)}",file=out)
            print(f"- 其中包池选中的目标包（y 或 m）　{names(selected)}",file=out)
            print("- 宿主工具、依赖解析和目标隔离可能在目标包未选中时生效。",file=out)
        else:
            changed = [p.name for p,mtime in artifacts(tree).items() if prior.get(p)!=mtime]
            found = [pkg for pkg in selected if any(
                f.startswith(pkg+"-") and f[len(pkg)+1:][:1].isdigit() for f in changed)]
            print(f"\n本阶段 {phase} 新增或更新的关联 APK　{names(found)}。未更新的包可能已复用。\n",file=out)
