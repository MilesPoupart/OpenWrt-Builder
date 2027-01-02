"""Resume only the same Actions run on the persistent runner."""
from pathlib import Path
import json
import os
import tempfile


def run_id():
    value = os.environ.get("GITHUB_RUN_ID","")
    if value and not value.isdecimal():
        raise ValueError("Invalid workflow ID")
    return value


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2))
    tmp.replace(path)


def output(work, group, key):
    if not run_id():
        return Path(tempfile.mkdtemp(prefix=group+"-"+key[:10]+"-",dir=work/"out"))
    path = work/"out"/(group+"-"+run_id())
    path.mkdir(exist_ok=True)
    return path


def complete(out, group, digest):
    try:
        saved = json.loads((out/"complete.json").read_text())
        return (saved["group"] == group and
                saved["server_sha256"] == digest(out/"packages-server.zip"))
    except (OSError, KeyError, ValueError):
        return False


def valid(folder, item, digest):
    try:
        expected = {name:h for h,name in (row.split("  ",1) for row in
                    (folder/"sha256sums").read_text().splitlines())}
        kind = "combined-efi" if item["device"]=="x86" else "sysupgrade"
        required = {item["name"]+"-"+fs+"-"+kind+".img.gz" for fs in ("ext4","squashfs")}
        required.update(["profile.json","installed.manifest","config.buildinfo"])
        if item["device"] == "x86":
            required.add("rootfs.tar.gz")
        return (required<=expected.keys() and json.loads((folder/"profile.json").read_text())==item
                and all(Path(f).name==f and digest(folder/f)==h for f,h in expected.items()))
    except (OSError,ValueError):
        return False


def render(out, item, digest, generate):
    dest = out/item["name"]
    if valid(dest,item,digest):
        print("Reusing verified image pair:",item["name"])
        return
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        fresh = Path(tmp)/"images"
        fresh.mkdir()
        generate(fresh)
        if not valid(fresh,item,digest):
            raise ValueError("Image checksum failure")
        if dest.exists():
            dest.rename(Path(tmp)/"previous")
        fresh.rename(dest)
