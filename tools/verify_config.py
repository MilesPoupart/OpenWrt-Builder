"""Permanent checks shared by fresh, incremental and image-only builds."""
from build_env import upstream_env
import re
import subprocess
import tempfile
from pathlib import Path
from plan import symbols, lite_exclusions


def check_log(text):
    errors = [s for s in text.splitlines()
              if "error:" in s.lower() or "recursive dependency detected" in s.lower()]
    if errors:
        raise ValueError("Kconfig errors:\n" + "\n".join(errors[:20]))


def compare(first, second):
    if first != second:
        a, b = symbols(first), symbols(second)
        changed = [f"{k}: {a.get(k)} -> {b.get(k)}" for k in sorted(a.keys() | b.keys())
                   if a.get(k) != b.get(k)]
        raise ValueError("Unstable .config: " + (", ".join(changed[:30]) or "ordering or comments changed"))


def resolve(tree, source, output, top="Config.in", strict=True):
    result = subprocess.run(["scripts/config/conf", f"--defconfig={source}",
                             "-w", str(output), str(top)], cwd=tree,
                            capture_output=True, text=True, check=True,
                            env=upstream_env(LC_ALL="C"))
    log = result.stdout + result.stderr
    if strict:
        check_log(log)
    return log


def verify(tree):
    with tempfile.TemporaryDirectory(dir=tree.parent) as tmp:
        output = Path(tmp) / "again.config"
        resolve(tree, ".config", output)
        compare((tree/".config").read_text(), output.read_text())


def lite_pool(group, config):
    # Image-only runs can intentionally reuse a full pool. Enforce this
    # invariant only on a freshly resolved seed, including module selections.
    extra = sorted(pkg for pkg in lite_exclusions(group)
                   if pkg.startswith(("luci-app-", "luci-theme-"))
                   and config.get("PACKAGE_"+pkg) in ("y", "m"))
    if extra:
        raise ValueError(f"Full applications pulled into Lite pool: {extra}")


def dynamic_versions(tree, selected):
    """LEDE's DUMP has only the release for these three architecture-specific packages."""
    for name in ("ddnsto", "linkease", "linkease-common-bin"):
        if selected.get("PACKAGE_"+name) not in ("y", "m"):
            continue
        directory = tree/"package/community"/name
        # Read the very variable used for --info version; no package targets run.
        result = subprocess.run(
            ["make", "-sn", "TOPDIR="+str(tree.resolve()), "-f", "Makefile", "-f", "-", "builder-version"],
            cwd=directory, text=True, check=True, stdout=subprocess.PIPE, env=upstream_env(),
            input="builder-version:\n\t$(info BUILDER_VERSION=$(APK_VERSION_"+name+"))\n\t@:\n")
        versions = re.findall(r"(?m)^BUILDER_VERSION=(\S+)$", result.stdout)
        if len(versions) != 1:
            raise ValueError("APK 版本预检失败，无法读取 "+name)
        yield name, versions[0]


def apk_versions(tree, apk=None, config=None):
    """Check concrete versions with the host APK after tools, before package make."""
    selected = symbols((config or tree/".config").read_text())
    if selected.get("USE_APK") != "y":
        return
    apk = apk or tree/"staging_dir/host/bin/apk"
    metadata = (tree/"tmp/.packageinfo").read_text(errors="replace")
    # LEDE dumps legacy IPK versions. Non-LuCI recipes can also override
    # PKG_APK_VERSION privately, so don't validate their intermediate strings.
    converter = tree/"scripts/apk-version.sh"
    legacy = converter.is_file()
    versions = {}
    for record in re.split(r"(?m)^Package: ", metadata)[1:]:
        name = record.partition("\n")[0]
        if legacy and not name.startswith("luci-"):
            continue
        if selected.get("PACKAGE_"+name) not in ("y","m"):
            continue
        version = re.search(r"(?m)^Version: ([^\n]+)$", record)
        # DUMP may contain x, <LINUX_VERSION>, or IPK-only v-prefixed labels.
        if version and re.fullmatch(r"[0-9][0-9a-zA-Z._+~-]*", version[1]):
            versions.setdefault(version[1], []).append(name)
    if legacy and versions:
        converted = subprocess.run(["sh",converter],text=True,check=True,capture_output=True,
                                   input="\n".join(versions)+"\n").stdout.splitlines()
        normalized = {}
        for version, names in zip(converted, versions.values(), strict=True):
            normalized.setdefault(version, []).extend(names)
        versions = normalized
    if legacy and selected.get("TARGET_rockchip") == "y":
        for name, version in dynamic_versions(tree, selected):
            versions.setdefault(version, []).append(name)
    if not versions:
        raise ValueError("No concrete APK versions found")
    keys = sorted(versions)
    for start in range(0,len(keys),200):
        result = subprocess.run([apk,"version","--check",*keys[start:start+200]],
                                text=True, capture_output=True)
        if result.returncode:
            errors = [f"{v}: {', '.join(versions[v])}" for v in result.stdout.splitlines() if v in versions]
            raise ValueError("APK 版本预检失败 " + (" / ".join(errors[:12]) or result.stderr[:300] or f"apk exited {result.returncode}"))
    print(f"APK 版本预检通过，共 {len(keys)} 种已核验版本")
