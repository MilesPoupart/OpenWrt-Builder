"""Get current upstream assets at image time. Share downloads across variants."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import urllib.request
import sources


def url_for(key):
    if key in ("clash-arm64", "clash-amd64-v2"):
        return ("https://raw.githubusercontent.com/vernesong/OpenClash/core/master/meta/"
                "clash-linux-" + key[6:] + ".tar.gz")
    if key in ("geoip.dat", "geosite.dat"):
        return "https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/" + key
    if key in ("etc/init.d/fa-rk3328-pwmfan", "usr/bin/start-rk3328-pwm-fan.sh"):
        return ("https://raw.githubusercontent.com/friendlyarm/friendlywrt/master-v19.07.1/"
                "target/linux/rockchip-rk3328/base-files/" + key)
    raise ValueError(key)


def asset(key):
    return sources.retry(lambda: download(key))


def download(key):
    url = url_for(key)
    path = Path(os.environ["OWRT_RUN_CACHE"]) / Path(key).name
    if path.exists():
        return path
    override = sources.exception("assets", key)
    expected = None
    if override:
        url, expected = override["url"], override["sha256"]
        if not url.startswith("https://"):
            raise ValueError("HTTPS required")
        print("Temporary rollback:", key, override["reason"])
    elif key.endswith(".dat"):
        with urllib.request.urlopen(url+".sha256sum", timeout=60) as resp:
            expected = resp.read(512).decode().split()[0].lower()
    if expected is not None:
        if not re.fullmatch("[0-9a-f]{64}", expected):
            raise ValueError("Invalid checksum: "+key)
        cached = Path(os.environ["OWRT_MIRRORS"]) / expected
        if cached.is_file() and hashlib.sha256(cached.read_bytes()).hexdigest() == expected:
            os.link(cached, path)
            return path
    tmp = path.with_suffix(".partial")
    with urllib.request.urlopen(url, timeout=120) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out)
    if not tmp.stat().st_size or (expected and hashlib.sha256(tmp.read_bytes()).hexdigest() != expected):
        raise ValueError("Invalid download: "+key)
    if key.startswith(("etc/", "usr/")) and not tmp.read_bytes().startswith(b"#!"):
        raise ValueError("Expected a fan script: "+key)
    tmp.replace(path)
    if expected:
        path.replace(cached)
        os.link(cached, path)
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
