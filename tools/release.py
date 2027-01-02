"""Assemble the package repository and publish validated firmware and attachments."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile
from plan import CORE_CHOICES, core_source

START = "<!-- builder:begin -->"
END = "<!-- builder:end -->"
PAIR = ("ext4", "squashfs")
NAME = r"(lede|immortal)-(r2s|r5c|x86)-(lite|full)(-docker)?"
ASSET = re.compile(rf"({NAME})-r([0-9]+)-(ext4|squashfs)-(sysupgrade|combined-efi)(?:-linux(\d+\.\d+\.\d+))?(?:-src-(MilesPoupart|immortalwrt))?\.img\.gz")
BASE = "repos/{owner}/{repo}/releases"
EXTRA = re.compile(rf"({NAME})-r([0-9]+)-(installed\.manifest|config\.buildinfo|rootfs\.tar\.gz|sha256sums)")
FEED_ZIP = "packages-server.zip"


def archive_feed(tree, group, out):
    """One deterministic repository per build group, shared by all its variants."""
    target = Path("targets") / group["board"] / group["sub"] / "packages"
    dest = out/FEED_ZIP
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp)/FEED_ZIP
        with zipfile.ZipFile(path, "w") as archive:
            for area in (Path("packages"), target):
                root = tree/"bin"/area
                if root.is_symlink() or not root.is_dir():
                    raise ValueError(f"Missing package repository: {area}")
                count = 0
                for src in sorted(root.rglob("*")):
                    if src.is_symlink():
                        raise ValueError(f"Unexpected repository link: {src}")
                    if src.is_dir():
                        continue
                    if src.suffix == ".apk":
                        index = src.parent/"packages.adb"
                        if not index.is_file() or not index.stat().st_size:
                            raise ValueError(f"Missing APK index: {index}")
                        count += 1
                    elif src.name != "packages.adb":
                        continue
                    if not src.is_file() or not src.stat().st_size:
                        raise ValueError(f"Invalid package or index: {src}")
                    name = "packages-server/web/snapshots/" + src.relative_to(tree/"bin").as_posix()
                    entry = zipfile.ZipInfo(name)
                    entry.external_attr = 0o100644 << 16
                    with src.open("rb") as stream, archive.open(entry, "w") as member:
                        shutil.copyfileobj(stream, member, 1024*1024)
                if not count:
                    raise ValueError(f"No APKs in {root}")
        path.replace(dest)
    return checksum(dest)


def server_name(group, run):
    return f"{group}-r{run}-{FEED_ZIP}"


def server_for(variant, run, available):
    distro, device, *_ = variant.split("-")
    group = distro + ("-x86" if device=="x86" else "-rockchip")
    for key in (group+"-"+device, group):
        name = server_name(key,run)
        if name in available:
            return name
    return None


def api(path, method="GET", **payload):
    cmd = ["gh","api","-X",method,path]
    if payload:
        cmd += ["--input","-"]
    return json.loads(subprocess.check_output(cmd, input=json.dumps(payload).encode() if payload else None) or "null")


def checksum(file):
    h = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def kernel_version(manifest):
    # Both APK (6.12.122~abi-r1) and opkg (6.18.65-1-abi) carry a package suffix.
    versions = re.findall(r"^kernel[ \t]+-\s+(\d+\.\d+\.\d+)(?=[~+\-\s]|$)",manifest,re.M)
    if len(versions)!=1:
        raise ValueError("Expected one kernel version in installed.manifest")
    return versions[0]


def artifact_dir(root, group, run, count):
    # download-artifact can flatten a single match even with merge-multiple=false.
    nested = root/f"firmware-{group}-{run}"
    if (root/"complete.json").is_file():
        if count != 1 or nested.exists():
            raise ValueError("Ambiguous firmware artifact layout")
        return root
    return nested


def verified(root, matrix, run):
    result = {}
    for group in matrix["include"]:
        directory = artifact_dir(root, group["group"], run, len(matrix["include"]))
        complete = json.loads((directory/"complete.json").read_text())
        if group.get("core") != complete["group"].get("core"):
            raise ValueError("Wrong artifact source")
        if complete["group"]["id"]!=group["group"]:
            raise ValueError("Wrong artifact group")
        planned = group["images"]
        actual = [image["name"] for image in complete["group"]["images"]]
        if not planned or sorted(planned) != sorted(actual):
            raise ValueError("Wrong artifact variants")
        server = directory/FEED_ZIP
        server_hash = complete.get("server_sha256")
        if group.get("attachments") or server_hash or server.exists():
            if not server_hash or checksum(server) != server_hash:
                raise ValueError("Missing or damaged package repository")
        for name in planned:
            match = re.fullmatch(NAME,name)
            if not match or name in result:
                raise ValueError(name)
            folder = directory/name
            sums = {f:h for h,f in (x.split("  ",1) for x in (folder/"sha256sums").read_text().splitlines())}
            kind = "combined-efi" if match[2]=="x86" else "sysupgrade"
            manifest = folder/"installed.manifest"
            if checksum(manifest)!=sums[manifest.name]:
                raise ValueError("Damaged installed.manifest")
            kernel = kernel_version(manifest.read_text())
            distro = match[1]
            default = CORE_CHOICES[distro][0]
            source = core_source(distro, group.get("core", default))
            suffix = "" if source == default else "-src-" + source.split("/")[0]
            result[name] = {}
            for fs in PAIR:
                file = folder/f"{name}-{fs}-{kind}.img.gz"
                if not file.stat().st_size or checksum(file)!=sums[file.name]:
                    raise ValueError(f"Damaged artifact: {file}")
                result[name][f"{name}-r{run}-{fs}-{kind}-linux{kernel}{suffix}.img.gz"] = (file,"sha256:"+sums[file.name])
            # Older artifacts have no server. Keep reruns of those runs usable.
            if server_hash:
                prefix = f"{name}-r{run}-"
                extra = {server_name(group["group"], run):(server,"sha256:"+server_hash)}
                names = ["installed.manifest","config.buildinfo"]
                if match[2] == "x86":
                    names.append("rootfs.tar.gz")
                for part in names:
                    file = folder/part
                    if not file.stat().st_size or (file != manifest and checksum(file)!=sums[part]):
                        raise ValueError("Damaged artifact: "+part)
                    extra[prefix+part] = (file,"sha256:"+sums[part])
                public = folder/"release-sha256sums"
                public.write_text("".join(h[7:]+"  "+n+"\n" for n,(_,h) in
                                          sorted({**extra, **result[name]}.items())))
                extra[prefix+"sha256sums"] = (public, "sha256:"+checksum(public))
                # Upload attachments first. The second image makes this run eligible.
                result[name] = {**extra, **result[name]}
    if not result:
        raise ValueError("No firmware")
    return result


def inventory(assets):
    versions = {}
    for a in assets:
        m = ASSET.fullmatch(a["name"])
        if not m or m[8]!=("combined-efi" if m[3]=="x86" else "sysupgrade"):
            continue
        if a["state"]=="uploaded" and re.fullmatch("sha256:[0-9a-f]{64}",a.get("digest") or ""):
            versions.setdefault(m[1],{}).setdefault(int(m[6]),{})[m[7]]=a
    winners = {}
    for name,runs in versions.items():
        for run,pair in runs.items():
            if len(pair)==2 and len({ASSET.fullmatch(a["name"]).groups()[8:] for a in pair.values()})==1:
                winners[name]=max(run,winners.get(name,0))
    return winners


def notes(old, assets, winners, repo, tag):
    lookup = {(m[1],int(m[6]),m[7]):a for a in assets
              if (m:=ASSET.fullmatch(a["name"])) and a["state"]=="uploaded"}
    rows = ["## 固件下载","", "按设备、源码和插件档位选择一行，再选文件系统。R2S 和 R5C 使用 sysupgrade 镜像，畅网 P2 使用 UEFI 镜像。",
            "", "Lite 为精简版，Full 包含 Lite 并增加扩展插件。Docker 单独可选，表中的“无”和“带”对应旧版 common 和 docker。LEDE 使用新版 LuCI。",
            "", "默认管理地址为 R2S `192.168.2.1`、R5C `192.168.3.1`、P2 `192.168.4.1`。首次登录使用 `root`，LEDE 密码为 `password`，ImmortalWrt 留空。保留配置升级沿用原设置。",
            "", f"[插件差异、默认地址与首次登录](https://github.com/{repo}#readme) · 刷写前请备份配置并核对下方 SHA256。","",
            "| 设备 | 源码 | Linux 内核 | 插件 | Docker | ext4 | SquashFS | 构建 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    available = {a["name"] for a in assets if a["state"]=="uploaded"}
    attachments = []
    hashes = []
    for name, run in sorted(winners.items(),key=lambda x:x[0].split("-")[1]):
        distro,device,tier,docker = re.fullmatch(NAME,name).groups()
        links = []
        for fs in PAIR:
            a = lookup[name,run,fs]
            filename = a["name"]
            kernel = ASSET.fullmatch(filename)[9] or "未记录"
            links.append(f"[{a['size']/1048576:.1f} MiB](https://github.com/{repo}/releases/download/{tag}/{filename})")
            hashes.append(a["digest"][7:]+"  "+filename)
        label = {"r2s":"R2S","r5c":"R5C","x86":"畅网 P2"}[device]
        src = "LEDE" if distro=="lede" else "ImmortalWrt"
        owner = ASSET.fullmatch(filename)[10]
        source = CORE_CHOICES[distro][bool(owner)]
        if owner and not source.startswith(owner+"/"):
            raise ValueError("Wrong release source for " + name)
        project,_,branch = source.partition("@")
        link = "https://github.com/"+project+("/tree/"+branch if branch else "")
        rows.append("| "+" | ".join([label,f"[{src} · {project}]({link})",kernel,tier,"带" if docker else "无",*links,
                    f"[记录](https://github.com/{repo}/actions/runs/{run})"])+" |")
        prefix = f"{name}-r{run}-"
        extra = [(prefix+"installed.manifest","安装清单"), (prefix+"config.buildinfo","编译配置"),
                 (server_for(name,run,available),"软件源 ZIP"), (prefix+"sha256sums","SHA256"),
                 (prefix+"rootfs.tar.gz","RootFS")]
        links = [f"[{title}](https://github.com/{repo}/releases/download/{tag}/{file})"
                 for file,title in extra if file in available]
        if links:
            attachments.append(f"- **{name}** · " + " · ".join(links))
    if attachments:
        rows += ["","### 配套文件","",
                 "安装清单对应实际固件。编译配置与软件源由同组固件共享，可能包含本版未安装的软件包。","",
                 *attachments]
    block = "\n".join([START,*rows,"","<details><summary>SHA256 校验值</summary>","","```",*hashes,"```","","</details>",END])
    if START not in old and END not in old:
        return (old+"\n\n"+block).strip()
    if old.count(START)!=1 or old.count(END)!=1 or old.index(START)>old.index(END):
        raise ValueError("Repair release note markers before retrying")
    return old.split(START)[0]+block+old.split(END)[1]


def current_assets(rid):
    pages = subprocess.check_output(["gh","api","--paginate","--slurp",f"{BASE}/{rid}/assets?per_page=100"])
    return [a for page in json.loads(pages) for a in page]


def publish(tag, run, repo, files, sha):
    releases = json.loads(subprocess.check_output(["gh","api","--paginate","--slurp",BASE+"?per_page=100"]))
    rel = next((r for page in releases for r in page if r["tag_name"]==tag),None)
    if not rel:
        # An existing tag already identifies the original build. Avoid requesting
        # permission to target an older commit when retrying after workflow edits.
        refs = api("repos/{owner}/{repo}/git/matching-refs/tags/" + tag)
        tagged = next((ref for ref in refs if ref["ref"] == "refs/tags/"+tag), None)
        if tagged and tagged["object"]["sha"] != sha:
            raise ValueError("Existing tag points to a different commit: " + tag)
        target = {} if tagged else {"target_commitish": sha}
        rel = api(BASE,"POST",tag_name=tag,name="OpenWrt · "+tag,draft=True,**target)
    if rel.get("immutable"):
        raise ValueError("Release is immutable")
    rid = rel["id"]
    assets = current_assets(rid)
    latest = inventory(assets)
    existing = {a["name"]:a for a in assets}
    required = {}
    staging = next(iter(next(iter(files.values())).values()))[0].parent
    with tempfile.TemporaryDirectory(dir=staging) as tmp:
        for variant, pair in files.items():
            if latest.get(variant,0)>run:
                continue
            for name,(file,digest) in pair.items():
                if name in required:
                    if required[name] != digest:
                        raise ValueError("Conflicting shared asset: "+name)
                    continue
                required[name] = digest
                if name in existing:
                    a = existing[name]
                    if a.get("digest")==digest and a["state"]=="uploaded":
                        continue
                    if a["state"]!="starter":
                        raise ValueError("Different content for the same run: "+name)
                    api(BASE+"/assets/"+str(a["id"]),"DELETE")
                path = Path(tmp)/name
                os.link(file,path)
                subprocess.run(["gh","release","upload",tag,str(path)],check=True)
    assets = current_assets(rid)
    winners = inventory(assets)
    digests = {a["name"]:a.get("digest") for a in assets if a["state"]=="uploaded"}
    if any(digests.get(k)!=v for k,v in required.items()) or any(winners.get(k,0)<run for k in files):
        raise ValueError("Incomplete upload, preserving previous download links")
    fresh = api(BASE+"/"+str(rid))
    body = notes(fresh.get("body") or "",assets,winners,repo,tag)
    newer = any(not r["draft"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}",r["tag_name"]) and
                r["tag_name"]>tag for page in releases for r in page)
    api(BASE+"/"+str(rid),"PATCH",body=body,draft=False,make_latest="false" if newer else "true")
    # Only remove superseded Builder assets after the new links are live.
    available = {a["name"] for a in assets}
    obsolete = set()
    keep = set()
    for a in assets:
        m = ASSET.fullmatch(a["name"]) or EXTRA.fullmatch(a["name"])
        if not m:
            continue
        variant, revision = m[1], int(m[6])
        server = server_for(variant, revision, available)
        if revision < winners.get(variant,0):
            obsolete.update((a["name"], server))
        else:
            keep.add(server)
    for a in assets:
        if a["name"] in obsolete and a["name"] not in keep:
            api(BASE+"/assets/"+str(a["id"]),"DELETE")


def main():
    run = int(os.environ["GITHUB_RUN_ID"])
    info = api(f"repos/{{owner}}/{{repo}}/actions/runs/{run}")
    day = datetime.fromisoformat(info["created_at"].replace("Z","+00:00")).astimezone(timezone(timedelta(hours=8))).date()
    files = verified(Path("artifacts"), json.loads(os.environ["OWRT_MATRIX"]), run)
    repo = os.environ["GITHUB_REPOSITORY"]
    publish(str(day), run, repo, files, info["head_sha"])
    print(f"Published https://github.com/{repo}/releases/tag/{day} from run {run}")


if __name__=="__main__":
    main()
