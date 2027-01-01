"""Locked feed repairs. Applied before feed indexing, never to installed packages."""
from hashlib import sha256
from pathlib import Path
import sys

GO = {
    "net/adguardhome": "ae0a6604ca15ec8b4700af13ab71d36f3c0b9951f12811482724f2be708372ad",
    "net/cloudflared": "c23cc0c6ae52f3d4070fd9ea90b5ba374e0ec62e6a0d880bf87abd67fef831a4",
    "net/tailscale": "1ca6c995525539906fc6bf49b2920ec6902af8ea6865a665de62ff24a26bc35a",
    "utils/telegraf": "1435cc85f65e059e70f022e7044a83f7c10874bea1ed38e1b6d62504e67edc70",
}
MSD = "f09e5b669b4401fde2b4c7f82db6d6d7467a56319b62f4f5ce59a3e37e2064a8"


def checked(file, expected, before, after):
    if file.resolve() != file:
        raise ValueError(f"Unexpected link {file}")
    data = file.read_bytes()
    if before not in data:
        return
    if data.count(before) != 1 or sha256(data).hexdigest() != expected:
        raise ValueError(f"Review new recipe before applying workaround: {file}")
    file.write_bytes(data.replace(before, after))
    print("Adjusted build dependency:", file)


def apply(root, distro):
    base = root/"customfeeds"
    if distro == "lede":
        apps = base/"luci/applications"
        if not (apps/"luci-app-xupnpd/Makefile").exists():
            # This revision uses msd_lite and rtp2httpd only. Keep both.
            checked(apps/"luci-app-msd_lite/Makefile", MSD,
                    b" +luci-app-xupnpd", b"")
        return
    if distro != "immortal":
        raise ValueError("Unknown source")
    packages = base/"packages"
    if (packages/"lang/golang1.27").exists():
        return
    go = (packages/"lang/golang/golang/Makefile").read_text().splitlines()
    old = b"PKG_BUILD_DEPENDS:=golang1.27/host"
    for sub, expected in GO.items():
        recipe = packages/sub/"Makefile"
        if old not in recipe.read_bytes():
            continue
        if not {"PKG_NAME:=golang", "GO_VERSION_MAJOR_MINOR:=1.27"} <= set(go):
            raise ValueError("Expected golang/host 1.27")
        checked(recipe, expected, old, b"PKG_BUILD_DEPENDS:=golang/host")


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True), sys.argv[2])
