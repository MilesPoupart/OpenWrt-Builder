"""Download pinned non-package assets only when requested."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import urllib.request

LOCK = json.loads((Path(__file__).resolve().parents[1]/"locks/assets.json").read_text())


def asset(key):
    spec = LOCK[key]
    path = Path(os.environ["MIRRORS"]) / spec["sha256"]
    if not path.exists():
        with urllib.request.urlopen(spec["url"],timeout=120) as resp, path.with_suffix(".tmp").open("wb") as f:
            shutil.copyfileobj(resp,f)
        if hashlib.sha256(path.with_suffix(".tmp").read_bytes()).hexdigest()!=spec["sha256"]:
            raise ValueError("Changed download: "+key)
        path.with_suffix(".tmp").replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=spec["sha256"]:
        raise ValueError("Invalid cache: "+key)
    return path


def install(root, arch, device):
    conf = root/"etc/openclash"
    exe = conf/"core/clash_meta"
    exe.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(asset("clash-"+arch)) as archive:
        member, = [m for m in archive if m.isfile()]
        if not 1000000 < member.size < 200000000:
            raise ValueError("Unexpected Mihomo size")
        with exe.open("wb") as out:
            shutil.copyfileobj(archive.extractfile(member),out)
    exe.chmod(0o755)
    for name in ["GeoIP.dat","GeoSite.dat"]:
        shutil.copyfile(asset(name.lower()),conf/name)
    if device=="r2s":
        for key in ["etc/init.d/fa-rk3328-pwmfan","usr/bin/start-rk3328-pwm-fan.sh"]:
            file=root/key
            file.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(asset(key),file)
            file.chmod(0o755)
        rc=root/"etc/rc.d/S96fa-rk3328-pwmfan"
        rc.parent.mkdir(parents=True,exist_ok=True)
        rc.symlink_to("../init.d/fa-rk3328-pwmfan")


if __name__=="__main__":
    install(Path(sys.argv[1]),*sys.argv[2:])
