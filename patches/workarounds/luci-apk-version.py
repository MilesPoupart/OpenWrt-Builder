"""Retire each rule when the community recipe produces a valid APK version."""
from pathlib import Path
import re
import sys

RECIPES = {
    "luci-app-aliyundrive-webdav": ("messense/aliyundrive-webdav", "openwrt/luci-app-aliyundrive-webdav/Makefile"),
    "luci-theme-design": ("0x676e67/luci-theme-design", "Makefile"),
}


def repair(name, text):
    if name == "luci-theme-design":
        pattern = r"^(PKG_VERSION[ \t]*:?=[ \t]*\d+\.\d+\.\d+)-(\d{8})(?=[ \t]*(?:#.*)?$)"
        replacement = r"\1.\2"
    elif name == "luci-app-aliyundrive-webdav":
        pattern = r"^(PKG_PO_VERSION[ \t]*:?=[ \t]*\$\(PKG_VERSION\)-)(\$\(PKG_RELEASE\))(?=[ \t]*(?:#.*)?$)"
        replacement = r"\1r\2"
    else:
        return text
    result, count = re.subn(pattern, replacement, text, flags=re.M)
    if count > 1:
        raise ValueError(f"Review duplicate APK version declarations in {name}")
    return result


def apply(tree):
    for name in RECIPES:
        file = tree/"package/community"/name/"Makefile"
        if file.resolve() != file:
            raise ValueError(file)
        before = file.read_text()
        after = repair(name, before)
        if after != before:
            file.write_text(after)
            print("Adjusted LuCI APK version:", name)


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True))
