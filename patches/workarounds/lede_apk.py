"""LEDE APK only. Retire once its converter accepts the four-digit ARM64 suffix."""
from pathlib import Path
import re
import subprocess
import sys

PACKAGES = ("ddnsto", "linkease", "linkease-common-bin")
SOURCE = "PKG_SOURCE_VERSION:=$(ARCH_HEXCODE)"
RULE = """ifeq ($(CONFIG_USE_APK):$(ARCH_HEXCODE),y:aa64)
  PKG_APK_VERSION:=$(PKG_SOURCE_DATE)~$(ARCH_HEXCODE)-r$(PKG_RELEASE)
endif"""


def affected(text):
    return (SOURCE in text.splitlines() and "ARCH_HEXCODE=aa64" in text.splitlines()
            and not re.search(r"(?m)^\s*(?:PKG_(?:APK_)?VERSION|APK_VERSION)\s*[:?+]?=", text))


def repair(text):
    if not affected(text):
        return text
    if text.count(SOURCE) != 1 or not all(re.search(p, text.split(SOURCE)[0], re.M) for p in (
            r"^PKG_SOURCE_DATE:=\d+(?:\.\d+)+$", r"^PKG_RELEASE:=\d+$")):
        raise ValueError("Review LinkEase upstream version declarations")
    return text.replace(SOURCE, SOURCE+"\n"+RULE)


def apply(tree):
    converter = tree/"scripts/apk-version.sh"
    if not converter.is_file():
        return
    sample = "1.2.3-aa64-r1"
    converted = subprocess.check_output(["sh", converter], input=sample+"\n", text=True).strip()
    if converted != sample:
        return
    for name in PACKAGES:
        path = tree/"package/community"/name/"Makefile"
        if path.resolve() != path:
            raise ValueError(path)
        text = path.read_text()
        fixed = repair(text)
        if fixed != text:
            path.write_text(fixed)
            print("Adjusted LEDE ARM64 APK version:", name)


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True))
