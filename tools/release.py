"""Publish verified firmware pairs. Only the hosted publish job needs write access."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

START = "<!-- builder:begin -->"
END = "<!-- builder:end -->"
PAIR = ("ext4", "squashfs")
NAME = r"(lede|immortal)-(r2s|r5c|x86)-(lite|full)(-docker)?"
ASSET = re.compile(rf"({NAME})-r([0-9]+)-(ext4|squashfs)-(sysupgrade|combined-efi)\.img\.gz")
BASE = "repos/{owner}/{repo}/releases"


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


def verified(root, matrix, run):
    result = {}
    for group in matrix["include"]:
        directory = root/f"firmware-{group['group']}-{run}"
        complete = json.loads((directory/"complete.json").read_text())
        if complete["group"]["id"]!=group["group"]:
            raise ValueError("Wrong artifact group")
        for name in group["images"]:
            match = re.fullmatch(NAME,name)
            if not match or name in result:
                raise ValueError(name)
            folder = directory/name
            sums = {f:h for h,f in (x.split("  ",1) for x in (folder/"sha256sums").read_text().splitlines())}
            kind = "combined-efi" if match[2]=="x86" else "sysupgrade"
            result[name] = {}
            for fs in PAIR:
                file = folder/f"{name}-{fs}-{kind}.img.gz"
                if not file.stat().st_size or checksum(file)!=sums[file.name]:
                    raise ValueError(f"Damaged artifact: {file}")
                result[name][f"{name}-r{run}-{fs}-{kind}.img.gz"] = (file,"sha256:"+sums[file.name])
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
    return {name:max(r for r,pair in runs.items() if len(pair)==2)
            for name,runs in versions.items() if any(len(pair)==2 for pair in runs.values())}


def notes(old, assets, winners, repo, tag):
    by_name = {a["name"]:a for a in assets}
    rows = ["## 固件下载","", "按设备、源码和插件档位选择一行，再选文件系统。R2S 和 R5C 使用 sysupgrade 镜像，畅网 P2 使用 UEFI 镜像。",
            "", "默认管理地址为 R2S `192.168.2.1`、R5C `192.168.3.1`、P2 `192.168.4.1`。首次登录使用 `root`，LEDE 密码为 `password`，ImmortalWrt 留空。保留配置升级沿用原设置。",
            "", f"[插件差异、默认地址与首次登录](https://github.com/{repo}#readme) · 刷写前请备份配置并核对下方 SHA256。","",
            "| 设备 | 源码 | 插件 | Docker | ext4 | SquashFS | 构建 |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    hashes = []
    for name, run in sorted(winners.items(),key=lambda x:x[0].split("-")[1]):
        distro,device,tier,docker = re.fullmatch(NAME,name).groups()
        kind = "combined-efi" if device=="x86" else "sysupgrade"
        links = []
        for fs in PAIR:
            filename = f"{name}-r{run}-{fs}-{kind}.img.gz"
            a = by_name[filename]
            links.append(f"[{a['size']/1048576:.1f} MiB](https://github.com/{repo}/releases/download/{tag}/{filename})")
            hashes.append(a["digest"][7:]+"  "+filename)
        label = {"r2s":"R2S","r5c":"R5C","x86":"畅网 P2"}[device]
        src = "LEDE" if distro=="lede" else "ImmortalWrt"
        rows.append("| "+" | ".join([label,src,tier,"带" if docker else "无",*links,
                    f"[记录](https://github.com/{repo}/actions/runs/{run})"])+" |")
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
        rel = api(BASE,"POST",tag_name=tag,target_commitish=sha,name="OpenWrt · "+tag,draft=True)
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
    for a in assets:
        m = ASSET.fullmatch(a["name"])
        if m and int(m[6])<winners.get(m[1],0):
            api(BASE+"/assets/"+str(a["id"]),"DELETE")


if __name__=="__main__":
    run = int(os.environ["GITHUB_RUN_ID"])
    info = api(f"repos/{{owner}}/{{repo}}/actions/runs/{run}")
    day = datetime.fromisoformat(info["created_at"].replace("Z","+00:00")).astimezone(timezone(timedelta(hours=8))).date()
    files = verified(Path("artifacts"),json.loads(os.environ["MATRIX"]),run)
    publish(str(day),run,os.environ["GITHUB_REPOSITORY"],files,os.environ["GITHUB_SHA"])
