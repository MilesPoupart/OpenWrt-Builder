"""Temporary LEDE APK fixes for the legacy nginx and nginx-util recipes."""
from pathlib import Path
import sys

UTIL = "nginx-ssl-util"
PCRE = UTIL + "$(if $(CONFIG_NGINX_PCRE),,-nopcre)"
CONFLICT = "CONFLICTS:=" + UTIL + "-nopcre"


def repair(name, text):
    # Preserve IPK's original spelling. ApkDepends requires a name on each bound.
    rules = {}
    if name == "nginx":
        for package in (PCRE, UTIL):
            lower = "EXTRA_DEPENDS:=" + package + " (>=1.5-1)"
            rules[lower + " (<2)"] = lower + "$(if $(CONFIG_USE_APK),$(comma) " + package + ") (<2)"
    elif name == "nginx-util":
        # apk accepts the trailing comma as part of the conflicting package name.
        rules[CONFLICT + ","] = CONFLICT + "$(if $(CONFIG_USE_APK),,$(comma))"
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        key = line.strip()
        if key in rules:
            lines[i] = line.replace(key, rules[key])
    return "".join(lines)


def apply(tree):
    for name in ("nginx", "nginx-util"):
        path = tree/"customfeeds/packages/net"/name/"Makefile"
        if path.resolve() != path:
            raise ValueError(path)
        text = path.read_text()
        fixed = repair(name, text)
        if fixed != text:
            path.write_text(fixed)
            print("Adjusted LEDE APK dependencies:", name)
        else:
            print("Review LEDE APK workaround, upstream recipe changed:", name)


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True))
