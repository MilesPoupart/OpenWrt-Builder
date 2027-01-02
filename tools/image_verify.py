"""Validate the image in place, retaining the sysupgrade trailer for flashing."""
import json
import subprocess


def verify(img, fwtool, profile, target):
    if target == "x86/64":
        # Generic EFI disks have no SUPPORTED_DEVICES or fwtool metadata.
        subprocess.run(["gzip", "-t", img], check=True)
        return
    # Rockchip appends metadata (and optionally a signature) AFTER gzip.
    # -T streams the payload to stdout. Lowercase -t would truncate the image.
    meta = img.with_suffix(".metadata.json")
    with subprocess.Popen([fwtool, "-i", meta, "-T", img], stdout=subprocess.PIPE) as proc:
        with proc.stdout:
            subprocess.run(["gzip", "-t"], stdin=proc.stdout, check=True)
        if proc.wait():
            raise ValueError(f"Invalid sysupgrade trailer: {img.name}")
    data = json.loads(meta.read_text())
    version = data["version"]
    if version["target"] != target or version["board"] != profile:
        raise ValueError(f"Unexpected sysupgrade target: {version}")
    print("Verified sysupgrade payload and metadata:", img.name, target, profile)
