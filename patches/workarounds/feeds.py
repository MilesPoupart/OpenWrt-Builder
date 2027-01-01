"""Temporary feed repairs before indexing."""
from pathlib import Path
import sys
import re

GO = ("net/adguardhome", "net/cloudflared", "net/tailscale", "utils/telegraf")


def checked(file, before, after):
    if file.resolve() != file:
        raise ValueError(f"Unexpected link {file}")
    data = file.read_bytes()
    pattern = re.escape(before) + rb"(?=\s|$)"
    matches = list(re.finditer(pattern, data))
    if not matches:
        return
    if len(matches) != 1:
        raise ValueError(f"Review new recipe before applying workaround: {file}")
    file.write_bytes(re.sub(pattern, after, data))
    print("Adjusted build dependency:", file)


def apply(root, distro):
    base = root/"customfeeds"
    if distro == "lede":
        apps = base/"luci/applications"
        if not (apps/"luci-app-xupnpd/Makefile").exists():
            # This revision uses msd_lite and rtp2httpd only. Keep both.
            checked(apps/"luci-app-msd_lite/Makefile",
                    b" +luci-app-xupnpd", b"")
        return
    if distro != "immortal":
        raise ValueError("Unknown source")
    packages = base/"packages"
    if (packages/"lang/golang1.27").exists():
        return
    go = (packages/"lang/golang/golang/Makefile").read_text().splitlines()
    old = b"PKG_BUILD_DEPENDS:=golang1.27/host"
    for sub in GO:
        recipe = packages/sub/"Makefile"
        if old not in recipe.read_bytes():
            continue
        if not {"PKG_NAME:=golang", "GO_VERSION_MAJOR_MINOR:=1.27"} <= set(go):
            raise ValueError("Expected golang/host 1.27")
        checked(recipe, old, b"PKG_BUILD_DEPENDS:=golang/host")


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True), sys.argv[2])
