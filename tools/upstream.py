"""Read-only upstream probes. Run separately from the self-hosted build."""
import base64
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import json
import os
import runpy
import tempfile
from pathlib import Path
import re
import urllib.error
import urllib.request
from urllib.parse import quote
from plan import DATA, ROOT, core_source
from sources import LEDE_RECIPES

APK = runpy.run_path(str(ROOT/"patches/workarounds/luci-apk-version.py"))
LEDE_APK = runpy.run_path(str(ROOT/"patches/workarounds/lede_apk.py"))
GO = runpy.run_path(str(ROOT/"patches/workarounds/feeds.py"))["GO"]
KCONFIG = runpy.run_path(str(ROOT/"patches/workarounds/kconfig.py"))
TUIC = runpy.run_path(str(ROOT/"patches/workarounds/tuic-client.py"))
SOURCE, OBSOLETE = TUIC["SOURCE"], TUIC["OBSOLETE"]
FIXES = ("2a3a757d8c6f74070d486d385ddbe9bacfb207be",
         "422ec082ea360bd048d1751f55ab44b9cfe9e19a")
CURRENT = ("两套源码","ImmortalWrt","LEDE")
ACTIVE = "仍命中"
CANDIDATE = "可复核撤补丁"
REVIEW = "需人工复核"
UNKNOWN = "未能核验"
MERGED = "已包含修复提交"


@lru_cache(maxsize=None)
def api(path):
    headers = {"User-Agent":"OpenWrt-Builder","Accept":"application/vnd.github+json"}
    if os.getenv("GH_TOKEN"):
        headers["Authorization"]="Bearer "+os.environ["GH_TOKEN"]
    request=urllib.request.Request("https://api.github.com/repos/"+path, headers=headers)
    with urllib.request.urlopen(request,timeout=15) as response:
        return json.load(response)


def read(repo, path, optional=False):
    name, _, branch = repo.partition("@")
    try:
        info = api(name+"/contents/"+path+"?ref="+quote(branch or "HEAD",safe=""))
    except urllib.error.HTTPError as exc:
        if optional and exc.code==404:
            return None
        raise
    if info.get("encoding")!="base64":
        raise ValueError("Unknown encoding")
    return base64.b64decode(info["content"]).decode()


def fw4(repo):
    text=read(repo,"package/network/config/firewall4/Makefile")
    rev=re.search(r"(?m)^PKG_SOURCE_VERSION\s*:?=\s*([a-f0-9]{40})\s*$",text)[1]
    status=[]
    for fix in FIXES:
        comparison=api(f"openwrt/firewall4/compare/{fix}...{rev}?per_page=1")
        status.append(comparison["status"] in ("ahead","identical"))
    hits=sum(status)
    note=f"\x60{rev[:10]}\x60 · {hits}/2"
    if hits==2:
        return MERGED,note+"，待验证重拨、状态文件和转发规则"
    return "跟踪中",note+"，未确认等效回移"


def check(text, old, fixed=None):
    if old in text:
        return ACTIVE,"原触发条件仍存在"
    if fixed is not None and fixed not in text:
        return REVIEW,"上游结构已变化"
    return CANDIDATE,"已无旧条件，需回归验证"


def tuic():
    repo="fw876/helloworld"
    recipe=read(repo,"tuic-client/Makefile")
    patch=read(repo,"tuic-client/patches/001-Fix-rust-stable-build.patch",True)
    if patch is None:
        return CANDIDATE,"上游已删除旧 Rust 补丁"
    if not re.search(r"(?m)^PKG_VERSION:=2\.1\.0$",recipe):
        return REVIEW,"版本已变，旧修复不适用"
    if hashlib.sha256(patch.encode()).hexdigest()!=OBSOLETE or "PKG_HASH:="+SOURCE not in recipe:
        return REVIEW,"补丁或源码已变"
    return ACTIVE,"TUIC 2.1.0 仍带旧 Rust 补丁"


def apk_version(name):
    recipe = read(*APK["RECIPES"][name])
    if APK["repair"](name, recipe) != recipe:
        return ACTIVE, "上游仍使用旧版本格式"
    if name == "luci-theme-design":
        valid = re.search(r"(?m)^PKG_VERSION\s*:?=\s*\d+(?:\.\d+)+(?:-r\d+)?$", recipe)
    else:
        valid = ("PKG_PO_VERSION" not in recipe or
                 "PKG_PO_VERSION:=$(PKG_VERSION)-r$(PKG_RELEASE)" in recipe)
    return (CANDIDATE, "请验证上游 APK") if valid else (REVIEW, "版本声明已变化")


def imagebuilder(core):
    rule = runpy.run_path(str(ROOT/"patches/workarounds/imagebuilder/prepare.py"))
    makefile = read(core, "target/imagebuilder/files/Makefile")
    rootfs = read(core, "include/rootfs.mk")
    if rule["affected"](makefile, rootfs):
        return ACTIVE, "IB=1 会在根文件系统脚本中留下空命令"
    if "prepare_rootfs" not in rootfs or "prepare_rootfs" not in makefile:
        return REVIEW, "上游制镜像流程已变化"
    return CANDIDATE, "旧条件已消失，需验证两种文件系统"


def arm_apk(core):
    # Do not run remote shell code in a probe. Changed syntax warrants review.
    converter = read(core, "scripts/apk-version.sh", True)
    if not converter or "[0-9a-f]{7,}" not in converter:
        return REVIEW, "LEDE 版本转换已变，请验证四位架构码"
    hit = [name for name in LEDE_APK["PACKAGES"] if LEDE_APK["affected"](
        read("linkease/nas-packages", "network/services/"+name+"/Makefile"))]
    if not hit:
        return CANDIDATE, "旧架构码写法已消失，请验证 ARM64 APK"
    return ACTIVE, "仍使用四位架构码的包　"+"、".join(hit)


def checks():
    for name in APK["RECIPES"]:
        yield "两套源码",name,lambda n=name:apk_version(n)
    lede=dict(DATA["distros"]["lede"], core=core_source("lede"))
    immortal=dict(DATA["distros"]["immortal"], core=core_source("immortal"))
    yield "两套源码","TUIC",tuic
    yield "两套源码","OpenVPN 配置",lambda:check(read("Lienol/openwrt-package@main",
        "luci-app-openvpn-server/Makefile"),"/etc/config/luci-app-openvpn\n","/etc/config/luci-app-openvpn-server\n")
    yield "两套源码","IPsec 循环依赖",lambda:check(read("Lienol/openwrt-package@main",
        "luci-app-ipsec-server/Makefile"),"PACKAGE_strongswan-mod-kdf||PACKAGE_strongswan-mod-openssl")
    for label,spec in (("LEDE",lede),("ImmortalWrt",immortal)):
        yield label,"fw4",lambda spec=spec:fw4(spec["core"])
    core=lede["core"]
    yield "LEDE","ImageBuilder",lambda:imagebuilder(core)
    yield "LEDE","ARM64 APK 版本",lambda:arm_apk(core)
    yield "LEDE","ext4 位图",lambda:check(read(core,"tools/make-ext4fs/Makefile"),
        "PKG_SOURCE_VERSION:=5c201be7d72aff735da27e17c29852e0cefe3e52", "PKG_SOURCE_VERSION:=")
    yield "LEDE","ext4 根分区",lambda:ext4(core)
    yield "LEDE","mt76",lambda:mt76(core)
    for name,(source,path) in LEDE_RECIPES.items():
        yield "LEDE",name,lambda s=source,p=path:recipe(lede["packages"],s,p)
    yield "LEDE","GN 宿主编译器",lambda:check(read("fw876/helloworld","gn/Makefile"),
        "\t$(PYTHON) $(HOST_BUILD_DIR)/build/gen.py","$(HOSTCXX)")
    yield "LEDE","netspeedtest",lambda:check(read("sirpdboy/netspeedtest",
        "luci-app-netspeedtest/Makefile"),"+python3-pkg-resources")
    yield "LEDE","msd_lite",lambda:msd(lede["luci"])
    yield "LEDE","dockerd",lambda:check(read("sbwml/packages_utils_dockerd","Makefile"),
        "+uci-firewall","+firewall4")
    yield "LEDE","QCA ECM",lambda:check(read(core,"package/qca/qca-nss-ecm/Makefile"),"DEPENDS:=@TARGET_qualcommax ")
    for app in GO:
        yield "ImmortalWrt","Go · "+app.split("/")[1],lambda app=app:go(immortal["packages"],app)
    for app in ("mihomo","xray-core","upx"):
        yield "ImmortalWrt","UPX · "+app,lambda app=app:check(read("fw876/helloworld",app+"/Makefile"),
            "$(STAGING_DIR_HOST)/bin"+("" if app=="upx" else "/upx"),
            "$(HOST_BUILD_PREFIX)/bin" if app=="upx" else "$(STAGING_DIR_HOSTPKG)/bin/upx")
    yield "ImmortalWrt","Kconfig 生成器",lambda:generator(immortal["core"])
    yield "OpenWrt main","fw4",lambda:fw4("openwrt/openwrt@main")
    yield "OpenWrt 25.12","fw4",lambda:fw4("openwrt/openwrt@openwrt-25.12")
    yield "OpenWrt main","Kconfig 生成器",lambda:generator("openwrt/openwrt@main")
    yield "OpenWrt 25.12","Kconfig 生成器",lambda:generator("openwrt/openwrt@openwrt-25.12")
    for app in GO:
        yield "ImmortalWrt packages master","Go · "+app.split("/")[1],lambda app=app:go("immortalwrt/packages@master",app)
    for label,key in (("ImmortalWrt 25.12","immortalwrt/immortalwrt@openwrt-25.12"),
                      ("OpenWrt 25.12","openwrt/openwrt@openwrt-25.12")):
        yield label,"ARM64 XOR",lambda key=key:xor_rule(key)


def xor_rule(repo):
    text=read(repo,"package/kernel/linux/modules/lib.mk")
    if "xor-neon*.ko" in text:
        return CANDIDATE,"已匹配新旧模块名，复核内核同步提交"
    return check(text,"xor-neon.ko","xor-neon-arm64.ko")


def ext4(repo):
    text=read(repo,"package/base-files/files/lib/preinit/80_mount_root")
    if "remount,rw" in text:
        return CANDIDATE,"已出现重挂载逻辑，需实机检查恢复配置"
    if "[ -f /sysupgrade.tgz -o -f /tmp/sysupgrade.tar ]" not in text:
        return REVIEW,"恢复配置入口变化"
    return ACTIVE,"未发现重挂载逻辑"


def mt76(repo):
    text=read(repo,"package/kernel/mt76/Makefile")
    if "disable_usb_sg=1" in text:
        return CANDIDATE,"上游已设置 USB 参数"
    return check(text,"mt7662u_rom_patch.bin","disable_usb_sg=1")


def recipe(repo, source, path):
    parent, folder = path.rsplit("/",1)
    def directory(key):
        name,_,branch=key.partition("@")
        entries=api(name+"/contents/"+parent+"?ref="+quote(branch or "HEAD",safe=""))
        return next(x["sha"] for x in entries if x["name"]==folder and x["type"]=="dir")
    if directory(repo)==directory(source):
        return CANDIDATE,"配方和补丁目录已与 "+source+" 一致"
    return ACTIVE,"目录不同，采用 "+source


def msd(repo):
    text=read(repo,"applications/luci-app-msd_lite/Makefile")
    if read(repo,"applications/luci-app-xupnpd/Makefile",True):
        return CANDIDATE,"xupnpd 已恢复"
    return check(text,"+luci-app-xupnpd")


def go(repo,app):
    text=read(repo,app+"/Makefile")
    if "PKG_BUILD_DEPENDS:=golang1.27/host" not in text:
        return check(text,"golang1.27/host","PKG_BUILD_DEPENDS:=golang/host")
    if read(repo,"lang/golang1.27/golang/Makefile",True):
        return CANDIDATE,"已发现版本化 Go 提供者"
    return ACTIVE,"仍依赖 golang1.27/host，未发现对应提供者"


def generator(repo):
    text=read(repo,"scripts/package-metadata.pl")
    with tempfile.TemporaryDirectory() as tmp:
        tree=Path(tmp)
        (tree/"scripts").mkdir()
        (tree/"scripts/package-metadata.pl").write_text(text)
        state=KCONFIG["rank_state"](tree)
    if state=="present":
        return CANDIDATE,"已包含 #26444 的依赖生成逻辑，Mihomo 冲突须独立验证"
    if state=="needed":
        return ACTIVE,"仍可应用 OpenWrt #26444"
    return REVIEW,"生成器已变化，需复核 #26444"


def probe(row):
    scope,name,fn=row
    try:
        state,detail=fn()
    except urllib.error.HTTPError as exc:
        state,detail=UNKNOWN,f"GitHub HTTP {exc.code}"
    except Exception as exc:
        state,detail=UNKNOWN,type(exc).__name__
    return scope,name,state,detail


def summary(rows):
    rows=list(rows)
    current=[r for r in rows if r[0] in CURRENT]
    references=[r for r in rows if r not in current]
    attention=[r for r in current if r[2] in (CANDIDATE,MERGED)]
    lines=["## 临时修复 · 上游检查","",
           "当前检查两套源码的上游分支。命中条件仅供筛查，不能代替撤补丁编译或实机验证。",""]
    counts=[f"{state} {sum(r[2]==state for r in current)}" for state in
            (MERGED,CANDIDATE,ACTIVE,"跟踪中",REVIEW,UNKNOWN)]
    lines+=[" · ".join(counts),""]
    if attention:
        lines+=["**优先复核**　"+"、".join(r[0]+" "+r[1] for r in attention),""]
    for title,subset in (("当前构建来源",current),("上游参考分支（不计入撤补丁候选）",references)):
        if subset:
            lines += [f"<details><summary>{title}（{len(subset)} 项）</summary>", "",
                      "| 范围 | 项目 | 上游状态 | 依据 |","| --- | --- | --- | --- |"]
            for scope,name,state,detail in subset:
                if subset is references and state in (CANDIDATE,MERGED):
                    state="参考分支已有对应改动"
                cells = (s.replace("|", r"\|").replace("\n", " ") for s in (scope,name,state,detail))
                lines.append("| " + " | ".join(cells) + " |")
            lines.extend(["", "</details>", ""])
    lines+=["","fw4 逐项检查 "+"、".join(f"[{s[:7]}](https://github.com/openwrt/firewall4/commit/{s})" for s in FIXES)+"。不修改源码版本。"]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    with ThreadPoolExecutor(4) as workers:
        results=list(workers.map(probe,checks()))
    report=summary(results)
    for scope,name,state,_ in results:
        if state in (MERGED,CANDIDATE) and scope in CURRENT:
            print(f"::notice title=临时修复复核::{scope} {name} · {state}")
        elif state==UNKNOWN:
            print(f"::warning title=未能检查上游::{scope} {name}")
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf8") as out:
            out.write(report)
