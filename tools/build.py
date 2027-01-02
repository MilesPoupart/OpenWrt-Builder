#!/usr/bin/env python3
"""OpenWrt-Builder: run from any directory, on Linux for actual builds."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from plan import ROOT, DATA, SCOPES, PRESETS, DOCKER_MODES, plan, render, symbols, packages, requested_packages
import sources
from build_env import upstream_env
import customize
import workaround_report
import resume
import release
import stages
import assets
import image_verify
import verify_config

import disk_budget as budget
from disk_budget import check as capacity


def run(cwd, *cmd, capture=False):
    print("+", *[str(s)[:110] for s in cmd], file=sys.stderr, flush=True)
    watch = budget.ACTIVE.get()
    if watch and not capture and cmd[0] == "make":
        return watch.run(cwd,cmd)
    env = upstream_env() if cmd[0] in ("make", "./scripts/feeds") else None
    return subprocess.run(cmd,cwd=cwd,text=True,check=True,env=env,
                          stdout=subprocess.PIPE if capture else None).stdout


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


IB_FIXES = ROOT/"patches/workarounds/imagebuilder"


def fingerprint(g):
    h = hashlib.sha256(render(g).encode())
    # render() covers the selected seeds and package set. Other boards'
    # settings and image-only downloads do not invalidate this pool.
    distro = g["distro"]
    h.update(json.dumps(dict(DATA["distros"][distro], core=g["core"]),sort_keys=True).encode())
    other = "immortal" if distro=="lede" else "lede"
    skip = {ROOT/"tools/image_verify.py", ROOT/"tools/disk_budget.py", ROOT/"tools/assets.py", sources.ROLLBACK, ROOT/"tools/release.py", ROOT/"tools/relay.py", ROOT/"tools/upstream.py",
            ROOT/f"patches/workarounds/{other}.sh"}
    if distro=="lede":
        skip.add(ROOT/"patches/workarounds/immortal-kconfig.patch")
    if distro!="lede":
        skip.update(ROOT/"patches/workarounds"/name for name in (
            "nginx-apk.py", "lede-packages.json", "ext4.py", "fix-python-package-compat.py"))
    if (distro, g["board"]) != ("lede", "rockchip"):
        skip.add(ROOT/"patches/workarounds/lede_apk.py")
    folders = ["tools","scripts","patches","data/openclash","data/"+distro]
    for section in ("common",distro):
        h.update(digest(ROOT/"profiles/sources"/(section+".txt")).encode())
    if distro=="lede":
        if "r2s" in g["devices"]:
            folders.extend(f.relative_to(ROOT) for f in sorted((ROOT/"data").glob("patches-*")))
    h.update(digest(ROOT/"data"/("x86.jpg" if g["board"]=="x86" else "bg1.jpg")).encode())
    for folder in folders:
        for f in sorted((ROOT/folder).rglob("*")):
            if IB_FIXES not in f.parents and f not in skip and f.is_file() and "__pycache__" not in f.parts:
                h.update(f.relative_to(ROOT).as_posix().encode()+digest(f).encode())
    h.update(json.dumps(sorted(g["devices"])).encode())
    return h.hexdigest()


def assemble(g, tree):
    distro, board = g["distro"],g["board"]
    spec = DATA["distros"][distro]
    sources.export(g["core"],tree,core=True)
    stages.install_goals(tree)
    target = tree/"target/linux"/board
    feeds = {k:spec[k] for k in ("packages","luci")}
    if distro=="immortal":
        feeds.update({k:"openwrt/"+k+"@openwrt-25.12" for k in ("routing","telephony","video")})
    else:
        feeds.update(routing="coolsnowwolf/routing",telephony="coolsnowwolf/telephony",video="coolsnowwolf/video")
    for name, key in feeds.items():
        source = sources.export(key, tree/"customfeeds"/name)
        if name == "luci":
            luci_source = source
    def script(name):
        run(tree,"bash",ROOT/"scripts"/(name+".sh"))
    if distro=="lede":
        if "r2s" in g["devices"]:
            series = re.search(r"^KERNEL_PATCHVER\s*:?=\s*(\d+\.\d+)\s*$",
                               (target/"Makefile").read_text(),re.M)
            if not series:
                raise ValueError("Cannot identify R2S kernel series")
            folder = "patches-"+series[1]
            patches = list((ROOT/"data"/folder).glob("*.patch"))
            if not patches:
                print("Skipping R2S CPU customization: no matching",folder,flush=True)
            for p in patches:
                shutil.copy2(p,target/folder/p.name)
    # Pre-link for legacy package replacements. Only index the final feeds.
    (tree/"feeds").mkdir(exist_ok=True)
    for name in feeds:
        (tree/"feeds"/name).symlink_to(tree/"customfeeds"/name)
    before = customize.customize(g,tree,luci_source)
    run(tree,"bash",ROOT/"patches/workarounds"/(distro+".sh"))
    run(tree,sys.executable,ROOT/"patches/workarounds/luci-apk-version.py",tree)
    run(tree,sys.executable,ROOT/"patches/workarounds/tuic-client.py",tree)
    if distro=="lede":
        run(tree,sys.executable,ROOT/"patches/workarounds/nginx-apk.py",tree)
        if board == "rockchip":
            run(tree,sys.executable,ROOT/"patches/workarounds/lede_apk.py",tree)
        run(tree,sys.executable,ROOT/"patches/workarounds/fix-python-package-compat.py")
    run(tree,sys.executable,ROOT/"patches/workarounds/feeds.py",tree,distro)
    if distro=="immortal" and board=="x86":
        p=target/"base-files/etc/board.d/02_network"
        s=p.read_text()
        if "default-string-default-string" not in s:
            if s.count("roqos-roqos-core-rc10)")!=1:
                raise ValueError("Review x86 board.d/02_network")
            p.write_text(s.replace("roqos-roqos-core-rc10)","roqos-roqos-core-rc10|default-string-default-string)"))
    run(tree,sys.executable,ROOT/"patches/workarounds/kconfig.py",tree,distro,board)
    workaround_report.record(tree,distro,before)
    for name in feeds:
        (tree/"feeds"/name).unlink()
    script("preset-terminal-tools")


def index_tree(g, tree):
    run(tree,"bash",ROOT/"scripts/feeds_settings.sh")
    for action in ("update", "install"):
        run(tree, "./scripts/feeds", action, "-a")
    configure(g,tree)


def prepare(g, tree):
    assemble(g,tree)
    index_tree(g,tree)


def refresh(g, tree, ref):
    # Apply customizations to pristine sources, never twice to the live pool.
    if tree.name != "openwrt" or not tree.parent.name.startswith("pool-"):
        raise ValueError("Invalid pool directory")
    with tempfile.TemporaryDirectory(dir=tree.parent) as temp:
        fresh = Path(temp)/"openwrt"
        os.environ["OWRT_TREE"] = str(fresh)
        try:
            assemble(g, fresh)
        finally:
            os.environ["OWRT_TREE"] = str(tree)
        # Only synchronize source paths. Keep timestamps on identical files
        # and preserve build_dir, staging_dir, signing keys and downloads.
        owned = (".git .github .gitignore .gitattributes LICENSES LICENSE COPYING doc README.md README_EN.md README_JA.md "
                 "BSDmakefile Makefile Config.in rules.mk feeds.conf.default "
                 "config include package scripts target toolchain tools customfeeds files feeds")
        # Retain a recovery pointer even if synchronization or re-indexing fails.
        if ref.suffix==".json":
            ref.replace(ref.with_suffix(".pending"))
        run(tree, "rsync", "-rlpc", "--delete",
            *("--include=/"+name for name in owned.split()), "--exclude=/*",
            str(fresh)+"/", str(tree)+"/")
        (fresh.parent/"inputs.jsonl").replace(tree.parent/"inputs.jsonl")
        (fresh.parent/"workarounds.json").replace(tree.parent/"workarounds.json")
        if (tree/"tmp").is_dir():
            (tree/"tmp").rename(Path(temp)/"old-index")
        index_tree(g,tree)
        dest = tree/"bin/targets"/g["board"]/g["sub"]
        for pattern in ("*imagebuilder*.tar.*", "*.manifest"):
            for old in dest.glob(pattern):
                old.rename(Path(temp)/old.name)


def configure(g,tree):
    (tree/".config").write_text(render(g))
    with (tree.parent/(tree.name+"-defconfig.log")).open("w") as log:
        subprocess.run(["make","defconfig"],cwd=tree,stdout=log,stderr=subprocess.STDOUT,check=True,
                       env=upstream_env(LC_ALL="C"))
    report=tree.parent/(tree.name+"-defconfig.log")
    content=report.read_text(errors="replace")
    verify_config.check_log(content)
    diagnostics=[s for s in content.splitlines()
                 if "does not exist" in s]
    if diagnostics:
        print(f"Review {len(diagnostics)} Kconfig diagnostics in {report}",file=sys.stderr)
        print("\n".join(diagnostics[:20]),file=sys.stderr)
    check_config(g,tree)
    verify_config.lite_pool(g, symbols((tree/".config").read_text()))


def check_menus(g, tree):
    required = {pkg for item in g["images"] for pkg in item["required"]}
    community = tree / "package/community"
    for pkg, root, prefix, views in (
        ("luci-app-taskplan", community / "luci-app-taskplan/luci-app-taskplan",
         "admin/system/taskplan", ("scheduled", "startup", "log")),
        ("luci-app-nlbwmon", tree / "customfeeds/luci/applications/luci-app-nlbwmon",
         "admin/services/nlbw", ("display",)),
    ):
        if pkg not in required:
            continue
        menu = json.loads((root / "root/usr/share/luci/menu.d" / (pkg+".json")).read_text())
        parent = menu[prefix]["action"]
        if parent["type"] == "alias" and parent["path"] not in menu:
            raise ValueError("Broken menu alias: " + prefix)
        for leaf in views:
            action = menu[prefix+"/"+leaf]["action"]
            view = root / "htdocs/luci-static/resources/view" / (action["path"]+".js")
            if action["type"] != "view" or not view.is_file():
                raise ValueError("Missing LuCI view: " + str(view))
    if "luci-app-openvpn-server" in required:
        app = community / "luci-app-openvpn-server"
        config = "/etc/config/luci-app-openvpn-server"
        if (config not in (app/"Makefile").read_text().splitlines() or
                config not in (app/"luasrc/controller/openvpn-server.lua").read_text() or
                "option enabled '0'" not in (app/("root"+config)).read_text()):
            raise ValueError("OpenVPN Server menu and disabled defaults must agree")


def check_config(g, tree):
    check_menus(g,tree)
    verify_config.verify(tree)
    check_symbols(g, symbols((tree/".config").read_text()))


def app_backends(item):
    links = {
        "cpufreq": {"cpufreq"},
        "nlbwmon": {"nlbwmon", "luci-lib-chartjs"},
        "openvpn-server": {"openvpn-easy-rsa", "openvpn-openssl", "kmod-tun"},
        "wolplus": {"etherwake"},
    }
    return {p for app, deps in links.items() if "luci-app-"+app in item["required"] for p in deps}


def check_symbols(g, c):
    required=["USE_APK","IB","IB_STANDALONE","TARGET_ROOTFS_EXT4FS","TARGET_ROOTFS_SQUASHFS",
              "PACKAGE_luci-app-openclash","PACKAGE_smartdns","PACKAGE_zsh"]
    required.extend(["DROPBEAR_SCP", "DROPBEAR_SFTPSERVER"])
    required.extend("PACKAGE_"+pkg for pkg in DATA["required_backends"] + DATA["abi_libraries"])
    required.extend("PACKAGE_"+pkg for item in g["images"] for pkg in item["required"])
    required.extend("PACKAGE_"+pkg for item in g["images"] for pkg in app_backends(item))
    if any(i["docker"] for i in g["images"]):
        required.extend(["PACKAGE_dockerd","PACKAGE_docker-compose"])
    if len(g["devices"])>1:
        required.extend(["TARGET_MULTI_PROFILE","TARGET_PER_DEVICE_ROOTFS"])
    if g["board"]=="x86":
        required.append("GRUB_EFI_IMAGES")
    required.extend(k for k in symbols(render(g)) if "_DEVICE_" in k and k.endswith(tuple(d["profile"] for d in g["devices"].values())))
    required.append("PACKAGE_firewall4")
    if c.get("PACKAGE_strongswan-minimal")=="y":
        required.append("PACKAGE_strongswan-mod-"+("kdf" if g["distro"]=="lede" else "openssl"))
    if c.get("PACKAGE_luci-app-vssr")=="y":
        required.append("PACKAGE_shadowsocksr-libev-ssr-check")
    if c.get("PACKAGE_mihomo-meta")==c.get("PACKAGE_mihomo-alpha")=="y":
        raise ValueError("Conflicting Mihomo variants")
    # On x86 this option defaults to y even when the parent is off.
    if (g["distro"]=="immortal" and c.get("PACKAGE_luci-app-ssr-plus")=="y"
            and c.get("PACKAGE_luci-app-ssr-plus_INCLUDE_Mihomo")=="y"):
        required.append("PACKAGE_mihomo-meta")
    missing=[k for k in required if c.get(k)!="y"]
    for dev in g["devices"].values():
        for pkg in dev["drivers"]:
            if c.get("PACKAGE_"+pkg) not in ("y","m"):
                missing.append(pkg)
    if missing:
        raise ValueError("Lost Kconfig selections: "+str(missing))


def inventory(path):
    names=set()
    for line in path.read_text().splitlines():
        name=line.split(" - ",1)[0]
        if not re.fullmatch(r"[a-zA-Z0-9_+.-]+",name) or name.startswith("-"):
            raise ValueError("Unexpected manifest entry")
        names.add(name)
    if "kernel" not in names:
        raise ValueError("Missing kernel")
    return names


def outputs(g, tree):
    dest=tree/"bin/targets"/g["board"]/g["sub"]
    ib, = dest.glob("*imagebuilder*.tar.*")
    files=[ib,dest/"config.buildinfo",tree/".config"]
    for d in g["devices"].values():
        matches=list(dest.glob("*-"+d["profile"]+".manifest"))
        if not matches:  # a multi-profile world build may have one common manifest
            matches=list(dest.glob("*.manifest"))
        manifest, = matches
        files.append(manifest)
    return files


def overlay(g, device, tree, root):
    d=g["devices"][device]
    shutil.copytree(tree/"files",root,symlinks=True)
    # Image-only settings, applied to both filesystems. The boot guard rejects SquashFS.
    shutil.copytree(ROOT/"data/firmware",root,dirs_exist_ok=True)
    for path in ("usr/libexec/builder","etc/init.d/builder-grow"):
        (root/path).chmod(0o755)
    link=root/"etc/rc.d/S14builder-grow"
    link.parent.mkdir(exist_ok=True,parents=True)
    link.symlink_to("../init.d/builder-grow")
    if os.environ.get("OWRT_STARTUP","").endswith("grow"):
        (root/"etc/builder-grow.once").write_text("first-boot\n")
    if os.environ.get("OWRT_STARTUP","").startswith("enhanced"):
        settings=root/"etc/config/firmware"
        text=settings.read_text().replace("dns 'original'","dns 'smartdns'")
        for flag in ("play","zerotier","geoip"):
            text=text.replace(f"option {flag} '0'",f"option {flag} '1'")
        settings.write_text(text)
    if d.get("irqbalance"):
        # Per-image defaults keep the shared package and other devices unchanged.
        cfg=(tree/"customfeeds/packages/utils/irqbalance/files/irqbalance.config").read_text()
        cfg,n=re.subn(r"(?m)^(\s*option enabled )'[01]'$", r"\g<1>'1'", cfg)
        if n!=1:
            raise ValueError("Review irqbalance defaults")
        path=root/"etc/config/irqbalance"
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(cfg)
    defaults=root/"etc/uci-defaults/99-builder"
    defaults.parent.mkdir(parents=True,exist_ok=True)
    # Preserve custom LAN addresses and hostnames during sysupgrade.
    defaults.write_text(f"""#!/bin/sh
[ ! -f /sysupgrade.tgz ] && [ ! -f /tmp/sysupgrade.tar ] || exit 0
case "$(uci -q get network.lan.ipaddr)" in
    192.168.1.1|192.168.1.1/24) uci set network.lan.ipaddr='{d["ip"]}' ;;
esac
case "$(uci -q get system.@system[0].hostname)" in
    OpenWrt|ImmortalWrt|LEDE) uci set system.@system[0].hostname='{d["host"]}' ;;
esac
case "$(uci -q get luci.main.mediaurlbase)" in
    ''|/luci-static/bootstrap) [ ! -d /www/luci-static/argon ] || uci set luci.main.mediaurlbase='/luci-static/argon' ;;
esac
exit 0
""")
    defaults.chmod(0o755)
    (root/"etc/banner").write_text(d["host"]+" / "+device+"\n")
    assets.install(root,"amd64-v2" if device=="x86" else "arm64",device)


def ib_defaults(ib, info, profile):
    # LEDE standalone uses the APK list. ImmortalWrt expands make variables.
    path=ib/"default-packages"
    if path.is_file():
        return path.read_text().split()
    base=re.search(r"(?m)^Default Packages:[ \t]*(.*)$",info)
    if not base:
        raise ValueError("Missing ImageBuilder default packages")
    part=info.partition("\n"+profile+":\n")[2]
    extra=re.search(r"(?m)^[ \t]+Packages:[ \t]*(.*)$",part.split("\n\n",1)[0])
    return base[1].split() + (extra[1].split() if extra else [])


def ib_exclusions(item, names, defaults):
    # Standalone APK ImageBuilder adds default-packages after our explicit list.
    candidates = set(names) | {p for p in defaults if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+_.-]*",p)}
    return sorted(set(item["omit"]) | (candidates - set(packages(item,candidates))))


def missing_libraries(names):
    # APK appends the ABI version to library names, Kconfig does not.
    return {lib for lib in DATA["abi_libraries"]
            if not any(re.fullmatch(re.escape(lib) + r"[0-9]*", p) for p in names)}


def enable_rootfs(ib):
    # Only the per-variant ImageBuilder knows the final packages and overlay.
    config = ib/".config"
    lines = [line for line in config.read_text().splitlines()
             if line not in {"# CONFIG_TARGET_ROOTFS_TARGZ is not set", "CONFIG_TARGET_ROOTFS_TARGZ=y"}]
    config.write_text("\n".join(lines + ["CONFIG_TARGET_ROOTFS_TARGZ=y", ""]))


def collect_rootfs(images, out):
    archives = list(images.glob("*-targz-rootfs.tar.gz")) or list(images.glob("*-rootfs.tar.gz"))
    if len(archives) != 1 or not archives[0].stat().st_size:
        raise ValueError("Expected one x86 rootfs archive")
    shutil.copy2(archives[0], out/"rootfs.tar.gz")


def image(g, item, tree, files, out):
    device=item["device"]
    d=g["devices"][device]
    base=files[3+list(g["devices"]).index(device)]
    names=inventory(base)
    chosen=requested_packages(item,names)
    # The IB already supplies its kernel, libc and base-files pins.
    args=[p for p in chosen if p not in ("kernel","base-files","libc")]
    args+=sorted(set(d["drivers"])-names)
    must=set(item["required"])|app_backends(item)|set(DATA["required_backends"])|set(d["drivers"])|{"luci-app-openclash","smartdns","firewall4","zsh"}
    if item["docker"]:
        must.update(["docker","dockerd","containerd","runc","docker-compose","luci-app-dockerman"])
    capacity(tree,15)
    with tempfile.TemporaryDirectory(dir=tree.parent) as tmp:
        tmp=Path(tmp)
        run(tmp,"tar","-xf",files[0])
        ib, = tmp.glob("*imagebuilder*")
        runpy.run_path(str(IB_FIXES/"prepare.py"))["apply"](ib, g["distro"], tree)
        if device == "x86":
            enable_rootfs(ib)
        info=run(ib,"make","info",capture=True)
        defaults=ib_defaults(ib,info,d["profile"])
        args+=["-"+p for p in ib_exclusions(item,names,defaults)]
        if d["profile"] not in info:
            raise ValueError("Profile not present in ImageBuilder")
        overlay(g,device,tree,tmp/"overlay")
        params=["PROFILE="+d["profile"],"PACKAGES="+" ".join(args)]
        expected=run(ib,"make","-s","manifest",*params,capture=True)
        (out/"expected.txt").write_text(expected)
        run(ib,"make","image",*params,"FILES="+str(tmp/"overlay"),
            "BIN_DIR="+str(tmp/"images"),"ROOTFS_PARTSIZE="+str(d["size"]))
        images=tmp/"images"
        manifest, = images.glob("*.manifest")
        actual=inventory(manifest)
        expected_names=inventory(out/"expected.txt")
        if expected_names!=actual:
            raise ValueError(f"Unexpected image contents: {expected_names ^ actual}")
        missing=((must|set(chosen))-actual) | missing_libraries(actual)
        forbidden=actual & set(item["omit"])
        forbidden.update(actual - set(packages(item,actual)))
        if missing or forbidden:
            raise ValueError(f"Missing {missing}, forbidden {forbidden}")
        shutil.copy2(manifest,out/"installed.manifest")
        for fs in ("ext4","squashfs"):
            kind="combined-efi" if device=="x86" else "sysupgrade"
            img, = images.glob(f"*-{fs}-{kind}.img.gz")
            image_verify.verify(img, tree/"staging_dir/host/bin/fwtool", d["profile"], d["target"])
            shutil.copy2(img,out/(item["name"]+"-"+fs+"-"+kind+".img.gz"))
        if device == "x86":
            collect_rootfs(images, out)
        shutil.copy2(files[1],out/"config.buildinfo")
        shutil.copy2(tree.parent/(tree.name+"-defconfig.log"),out/"defconfig.log")
        (out/"profile.json").write_text(json.dumps(item,indent=2))
        (out/"sha256sums").write_text("".join(digest(f)+"  "+f.name+"\n" for f in sorted(out.iterdir())))


def artifact_path(out):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as stream:
            print(f"images={out}",file=stream)


def verify_group(g, work):
    """Prepare once, check only requested images and release scratch space."""
    from check_matrix import replay
    capacity(work,15)
    out=Path(tempfile.mkdtemp(prefix="verify-"+g["id"]+"-",dir=work/"out"))
    artifact_path(out)
    report={"group":g["id"],"fingerprint":fingerprint(g),"passed":False,"checks":[]}
    path=out/"verification.json"
    path.write_text(json.dumps(report,indent=2))
    print("Report:",out,flush=True)
    with tempfile.TemporaryDirectory(dir=work,prefix="verify-") as scratch:
        root=Path(scratch)
        tree=root/"openwrt"
        os.environ["OWRT_TREE"]=str(tree)
        try:
            prepare(g,tree)
            workaround_report.summary(tree,g["id"])
            shutil.copy2(tree/".config",out/"pool.config")
            seen={}
            for item in g["images"]:
                pair=g["distro"]+"/"+item["device"]
                single=plan("custom",item["version"],pair,docker="enabled" if item["docker"] else "disabled")[0]
                seed=render(single)
                if seed not in seen:
                    seen[seed]=replay(single,tree,None,root)
                _,_,_,_,_,count,sha=seen[seed]
                report["checks"].append(dict(image=item["name"],config_sha256=sha,
                                             enabled_package_symbols=count))
            report["passed"]=True
        finally:
            log=root/"openwrt-defconfig.log"
            if log.exists():
                shutil.copy2(log,out/"defconfig.log")
                report["dependency_warnings"]=sum("does not exist" in line
                    for line in log.read_text(errors="replace").splitlines())
            path.write_text(json.dumps(report,indent=2))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:
            print("###",g["id"],file=f)
            print(f"Verified {len(report['checks'])} image selections. "
                  f"Dependency warnings: {report.get('dependency_warnings',0)}.",file=f)


def check_supersets(g, out):
    for device in g["devices"]:
        sets={(i["version"],i["docker"]):inventory(out/i["name"]/"installed.manifest")
              for i in g["images"] if i["device"]==device}
        for enabled in (False, True):
            lite=sets.get(("lite",enabled))
            full=sets.get(("full",enabled))
            if lite is not None and full is not None and not lite <= full:
                raise ValueError(f"{device} missing from full: {lite - full}")


def execute(g,a,work):
    if a.stage=="verify":
        return verify_group(g,work)
    if a.stage=="prepare":
        capacity(work,15)
        tree=Path(tempfile.mkdtemp(dir=work,prefix="check-"+g["id"]+"-"))/"openwrt"
        os.environ["OWRT_TREE"]=str(tree)
        prepare(g,tree)
        print("Prepared:",tree)
        return
    key=fingerprint(g)
    group=work/g["id"]
    group.mkdir(exist_ok=True)
    ref=group/(key+".json")
    run_id=resume.run_id()
    phase = getattr(a,"phase",None)
    if phase and not run_id:
        raise ValueError("Phased jobs require a persistent Actions run ID")
    if a.stage in ("all","image"):
        out=resume.output(work,g["id"],key)
        if (resume.complete(out, g, digest) and
                all(resume.valid(out/i["name"],i,digest) for i in g["images"])):
            check_supersets(g,out)
            artifact_path(out)
            return
    if phase=="upload":
        raise ValueError("Missing or damaged image pair. Re-run the firmware job.")
    if a.stage=="image" and not ref.exists():
        pairs=",".join(g["distro"]+"/"+d for d in g["devices"])
        for preset,mode in (("variants",a.docker),(a.preset,"both"),("variants","both")):
            larger=plan("custom",preset,pairs,docker=mode)[0]
            key=fingerprint(larger)
            ref=group/(key+".json")
            if ref.exists():
                break
    pending=ref.with_suffix(".pending")
    def belongs(file):
        return bool(run_id and file.exists() and json.loads(file.read_text()).get("run")==run_id)
    migrated = None
    continuing = a.stage!="image" and belongs(pending)
    completed = belongs(ref)
    if phase not in (None,"prepare") and a.stage!="image" and not (completed or continuing):
        raise ValueError("This group has no checkpoint for the current run. Re-run prepare.")
    if phase=="firmware" and a.stage=="all" and not completed:
        raise ValueError("ImageBuilder has not completed")
    compile_pool = continuing or (a.mode=="clean" and not completed) or not ref.exists()
    new_pool = compile_pool and not continuing
    if continuing:
        meta=json.loads(pending.read_text())
        tree=Path(meta["path"]).resolve()
        if group.resolve() not in tree.parents or meta["key"]!=key or tree.name!="openwrt":
            raise ValueError("Invalid interrupted pool")
        os.environ["OWRT_TREE"]=str(tree)
        check_config(g,tree)
        print("Resuming interrupted make:",tree)
    elif compile_pool:
        if a.stage=="image":
            raise SystemExit("No compatible successful pool")
        candidates = list(stages.candidates(group)) if a.mode=="incremental" else []
        minimum, reason = budget.estimate(work,g,a.stage,warm=bool(candidates))
        if os.environ.get("OWRT_FETCH_MODE") != "hosted" and not any((work/"downloads").glob("*")):
            minimum += 4
            reason += " · 本机下载"
        capacity(work,minimum,reason)
        if budget.ACTIVE.get():
            budget.ACTIVE.get().sample()
        tree=Path(tempfile.mkdtemp(dir=group,prefix="pool-"))/"openwrt"
        os.environ["OWRT_TREE"]=str(tree)
        prepare(g,tree)
        for old_ref,old,previous in candidates:
            # The first input is the core checkout. Never adopt an interrupted
            # build from the other fork just because its files currently match.
            if previous.get("inputs") and previous["inputs"][0][0] != g["core"]:
                continue
            if not stages.compatible(old,tree):
                continue
            budget.note(f"跨运行复用 {previous['run']} 的中断目录，更新源码后由 Make 复核依赖。")
            # Reassemble without any paths generated by defconfig in the temporary tree.
            fresh=tree
            tree=old
            os.environ["OWRT_TREE"]=str(tree)
            try:
                refresh(g,tree,old_ref)
            finally:
                shutil.rmtree(fresh.parent)
            migrated=old_ref
            new_pool=False
            break
        else:
            if candidates:
                budget.note("旧目录配置、依赖或工具链不兼容，保留原目录并按冷启动复核空间。")
                capacity(work,*budget.estimate(work,g,a.stage))
        meta={"path":str(tree),"key":key,"cold":new_pool}
    else:
        meta=json.loads(ref.read_text())
        tree=Path(meta["path"]).resolve()
        if group.resolve() not in tree.parents or meta["key"]!=key:
            raise ValueError("Invalid pool path")
        os.environ["OWRT_TREE"]=str(tree)
        check_config(g,tree)
        if any(digest(tree/f)!=h for f,h in meta["hashes"].items()):
            raise ValueError("Pool modified, use clean")
        if a.stage!="image" and not completed:
            compile_pool = not sources.unchanged(meta.get("inputs"))
            if compile_pool:
                capacity(work,*budget.estimate(work,g,a.stage,warm=True))
                refresh(g,tree,ref)
                if stages.stale_icu(tree, symbols((tree/".config").read_text())):
                    budget.note("Samba4 仍能探测到已取消的 ICU，保留旧目录，改用新包池。")
                    capacity(work,*budget.estimate(work,g,a.stage))
                    tree=Path(tempfile.mkdtemp(dir=group,prefix="pool-"))/"openwrt"
                    os.environ["OWRT_TREE"]=str(tree)
                    prepare(g,tree)
                    new_pool=True
                    meta={"path":str(tree),"key":key}
            else:
                print("Upstream inputs unchanged. Reusing successful pool.")
                if phase=="prepare":
                    meta["run"]=run_id
                    resume.save(ref,meta)
    if phase=="prepare" and not compile_pool:
        workaround_report.summary(tree,g["id"])
    if phase in stages.PHASES and not compile_pool:
        budget.note("软件包池已验证，本阶段无需编译。")
        return
    if phase in (None,"prepare") or a.stage=="image":
        workaround_report.summary(tree,g["id"])
    if compile_pool:
        if continuing:
            capacity(work,*budget.estimate(work,g,a.stage,warm=True))
            if meta.get("config") and digest(tree/".config")!=meta["config"]:
                raise ValueError("Checkpoint configuration changed")
        else:
            capacity(work,25,"准备完成")
            meta.pop("done",None)
            meta.pop("hashes",None)
            meta.pop("start_free",None)
            meta.pop("min_free",None)
            meta["cold"]=new_pool
            meta["inputs"]=[json.loads(row) for row in (tree.parent/"inputs.jsonl").read_text().splitlines()]
            meta["run"]=run_id
            meta["config"]=digest(tree/".config")
            resume.save(pending,meta)
            if migrated and migrated!=pending:
                migrated.unlink(missing_ok=True)

        def compile_step(step):
            if step=="prepare":
                shared=work/"downloads"
                shared.mkdir(exist_ok=True)
                dl=tree/"dl"
                if dl.is_dir() and not dl.is_symlink() and not any(dl.iterdir()):
                    dl.rmdir()
                if not dl.exists():
                    dl.symlink_to(shared)
                sources.retry(lambda: run(tree,"make","download","-j8"))
                return
            prior = workaround_report.artifacts(tree) if step in ("packages","imagebuilder") else None
            goal = "world" if step=="imagebuilder" else "builder-"+step
            flags = []
            if step == "packages":
                if (tree/"package/system/apk/Makefile").is_file() and not (tree/"staging_dir/host/bin/apk").is_file():
                    run(tree,"make","-j"+str(a.jobs),"BUILD_LOG=1","package/system/apk/host/compile")
                verify_config.apk_versions(tree)
                flags = ["BUILD_LOG=1"]
                print("单包日志保存在编译机", tree/"logs/package", flush=True)
            run(tree,"make","-j"+str(a.jobs),*flags,goal)
            if prior is not None:
                workaround_report.summary(tree,g["id"],prior=prior,phase=step)
            if step=="imagebuilder":
                run(tree,"make","diffconfig")
                check_config(g,tree)
                meta["hashes"]={str(f.relative_to(tree)):digest(f) for f in outputs(g,tree)}

        for step in stages.PHASES if not phase else (phase,):
            stages.run_phase(meta,pending,step,lambda:compile_step(step))
        if phase and phase!="imagebuilder":
            return
        resume.save(ref,meta)
        pending.unlink(missing_ok=True)
        if meta.get("cold") and budget.ACTIVE.get():
            budget.ACTIVE.get().record(g,tree)
    if a.stage=="pool" or phase=="imagebuilder":
        return
    # A different workflow may have refreshed this pool between attempts.
    pool=out/"pool.json"
    identity={"key":key,"hashes":meta["hashes"]}
    if pool.exists() and json.loads(pool.read_text())!=identity:
        with tempfile.TemporaryDirectory(dir=out.parent) as old:
            out.rename(Path(old)/"previous")
            out.mkdir()
    resume.save(pool,identity)
    for item in g["images"]:
        resume.render(out,item,digest,lambda folder: image(g,item,tree,outputs(g,tree),folder))
    check_supersets(g, out)
    server_hash = release.archive_feed(tree, g, out)
    resume.save(out/"complete.json",{"key":key,"group":g,"server_sha256":server_hash})
    artifact_path(out)
    print("Verified:",out)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["plan","config","prepare","verify","pool","image","all"],nargs="?",default="plan")
    p.add_argument("--scope",choices=SCOPES,default="primary")
    p.add_argument("--docker",choices=DOCKER_MODES,default="auto")
    p.add_argument("--preset",choices=PRESETS,default="published")
    p.add_argument("--custom",default="")
    p.add_argument("--mode",choices=["incremental","clean"],default="incremental")
    p.add_argument("--split",action="store_true")
    p.add_argument("--group")
    p.add_argument("--phase",choices=(*stages.PHASES,"firmware","upload","verify"))
    p.add_argument("--jobs",type=int,default=12)
    a=p.parse_args()
    groups=plan(a.scope,a.preset,a.custom,a.split,a.docker)
    if os.environ.get("OWRT_STARTUP","").endswith("grow"):
        for group in groups:
            for item in group["images"]:
                item["name"] += "-autogrow"
    if a.group:
        groups=[g for g in groups if g["id"]==a.group]
    if a.phase and (not a.group or a.phase not in {
            "all": (*stages.PHASES,"firmware","upload"), "pool": stages.PHASES,
            "verify": ("verify",), "image": ("firmware","upload")}.get(a.stage,())):
        p.error("Invalid group or phase")
    if not groups or a.jobs<1 or (a.stage=="image" and a.mode=="clean"):
        p.error("Invalid group, jobs or clean + image")
    if a.stage=="config":
        if len(groups)!=1:
            p.error("Select exactly one --group")
        print(render(groups[0]),end="")
        return
    if a.stage=="plan":
        print(json.dumps({"include":[{"group":g["id"],"images":[i["name"] for i in g["images"]],
                                      "key":fingerprint(g)} for g in groups]},indent=2))
        return
    import fcntl
    work=Path(os.environ.get("OWRT_WORK","~/owrt-build")).expanduser().resolve()
    if re.search(r"\s",str(work)) or str(work).startswith("/mnt/"):
        p.error("Choose a Linux native build path without whitespace")
    work.mkdir(parents=True,exist_ok=True)
    with (work/"build.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        os.environ.update(GIT_TERMINAL_PROMPT="0",OWRT_BUILDER=str(ROOT),OWRT_MIRRORS=str(work/"mirrors"))
        if os.environ.get("OWRT_FETCH_MODE")=="hosted" and a.stage in ("pool","all") and a.phase in (None,"prepare"):
            receipt=work/"transfers"/(resume.run_id()+".json")
            if not receipt.is_file():
                raise SystemExit("Missing hosted download receipt on this runner")
            os.environ["OWRT_RELAY"]=str(receipt)
        for folder in ("mirrors","out"):
            (work/folder).mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work,prefix="run-") as cache:
            os.environ["OWRT_RUN_CACHE"]=cache
            for g in groups:
                token = budget.ACTIVE.set(budget.Watch(work))
                try:
                    stages.measured(a.phase or a.stage,work,lambda:execute(g,a,work))
                finally:
                    budget.ACTIVE.reset(token)


if __name__=="__main__":
    import signal
    def cancel(signum, frame):
        raise SystemExit(128+signum)
    signal.signal(signal.SIGTERM,cancel)
    main()
