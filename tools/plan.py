"""Pure planning and Kconfig generation. No network or writes."""
from pathlib import Path
import json
import os
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "profiles/targets.json").read_text(encoding="utf8"))
SCOPES = ("primary", "lede-all", "immortal-all", "r2s-compare", "all", "custom")
PRESETS = ("published", "variants", *DATA["versions"])


DOCKER_MODES = ("auto", "enabled", "disabled", "both")


CORE_CHOICES = {
    "lede": (DATA["distros"]["lede"]["core"], "MilesPoupart/lede"),
    "immortal": (DATA["distros"]["immortal"]["core"], "immortalwrt/immortalwrt@openwrt-25.12"),
}


def core_source(distro, selected=None):
    options = CORE_CHOICES[distro]
    if selected is None:
        selected = os.getenv("OWRT_" + distro.upper() + "_SOURCE", options[0])
    if selected not in options:
        raise ValueError("Unknown firmware source: " + selected)
    return selected


def plan(scope="primary", preset="published", custom="", split=False, docker="auto", cores=None):
    combos = [f"{s}/{d}" for s in DATA["distros"] for d in DATA["devices"]]
    if docker not in DOCKER_MODES or scope not in SCOPES or preset not in PRESETS:
        raise ValueError("Invalid scope or preset")
    chosen = {"primary": list(DATA["primary"]), "all": combos,
              "r2s-compare": [x for x in combos if x.endswith("/r2s")],
              "custom": [x.strip() for x in custom.split(",")]}
    pairs = chosen.get(scope, [x for x in combos if x.startswith(scope.split("-")[0]+"/")])
    if not pairs or len(pairs) != len(set(pairs)) or set(pairs) - set(combos):
        raise ValueError("Expected unique distro/device pairs from profiles/targets.json")
    groups = {}
    for pair in pairs:
        distro, device = pair.split("/")
        cfg = {**DATA["devices"][device], **DATA["overrides"].get(pair, {})}
        board, sub = cfg["target"].split("/")
        key = f"{distro}-{board}" + ("-" + device if split else "")
        group = groups.setdefault(key, dict(id=key, distro=distro, board=board, sub=sub,
                                             core=core_source(distro, (cores or {}).get(distro)),
                                             devices={}, images=[]))
        group["devices"][device] = cfg
        versions = DATA["versions"] if preset == "variants" else [preset]
        for version in versions:
            if version == "published":
                version = DATA["primary"].get(pair, "lite")
            required = DATA["base_apps"] + DATA["source_base_apps"][distro]
            required += DATA["board_base_apps"].get(board, [])
            backends = DATA["base_packages"].copy()
            omit = DATA["excluded_packages"].copy()
            if version == "full":
                backends += DATA["full_required_packages"]
                required += DATA["device_full_apps"].get(device, [])
                required += DATA["full_apps"] + DATA[board+"_full_apps"]
                required += DATA["source_full_apps"].get(f"{distro}-{board}", [])
            else:
                # Full requires WireGuard, but Lite's unetd also needs its kernel module.
                omit += DATA["full_packages"] + [p for p in DATA["full_required_packages"]
                                                if p not in DATA["full_optional_backends"]]
            choices = {"auto": (pair in DATA["docker_default"],), "enabled": (True,),
                       "disabled": (False,), "both": (False, True)}
            for enabled in choices[docker]:
                name = f"{distro}-{device}-{version}" + ("-docker" if enabled else "")
                group["images"].append(dict(name=name, device=device, version=version,
                    docker=enabled, experimental=pair not in DATA["primary"],
                    omit=omit + ([] if enabled else DATA["docker"]),
                    required=backends + ["luci-app-"+a for a in required]))
    return list(groups.values())


def symbols(text):
    result = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"(?:# )?CONFIG_([^=\s]+)(?:=(.*)| is not set)", line.strip())
        if not match:
            if line.lstrip().startswith("#"):
                continue
            raise ValueError("Invalid config: " + line)
        key, val = match.groups()
        val = val if val is not None else "n"
        if key in result and result[key] != val:
            raise ValueError("Conflicting symbol " + key)
        result[key] = val
    return result


def lite_exclusions(g, cfg=()):
    if any(i["version"] == "full" for i in g["images"]):
        return set()
    apps = set(DATA["full_apps"] + DATA[g["board"]+"_full_apps"])
    apps.update(DATA["source_full_apps"].get(g["distro"]+"-"+g["board"], []))
    for dev in g["devices"]:
        apps.update(DATA["device_full_apps"].get(dev, []))
    # Old seeds can also enable applications outside the published menu.
    allowed = {p for i in g["images"] for p in i["required"]}
    if any(i["docker"] for i in g["images"]):
        allowed.add("luci-app-dockerman")
    seeded = {k[len("PACKAGE_"):] for k in cfg
              if re.fullmatch(r"PACKAGE_luci-app-[a-z0-9+._-]+", k)
              and k.rsplit("_", 1)[0] not in cfg}
    return (seeded | set(DATA["full_required_packages"]) | set(DATA["full_packages"]) | set(DATA["full_optional_backends"])
            | {"luci-app-"+app for app in apps}) - allowed


def render(g, ib=True):
    files = ["common", g["distro"], g["distro"]+"-"+g["board"]]
    cfg = symbols("\n".join((ROOT/"config"/(name+".config")).read_text() for name in files))
    excluded = lite_exclusions(g, cfg)
    if not any(i["docker"] for i in g["images"]):
        excluded.update(DATA["docker"])
    if excluded:
        # Drop seed overrides as well as app selections. Kconfig can still
        # select a backend required by a retained application.
        apps = sorted(p.removeprefix("luci-app-") for p in excluded if p.startswith("luci-app-"))
        prefixes = tuple("PACKAGE_luci-app-"+a+"_" for a in apps)
        for key in list(cfg):
            if key.startswith(prefixes):
                del cfg[key]
        for app in apps:
            for lang in ("zh-cn", "zh-tw"):
                cfg["PACKAGE_luci-i18n-"+app+"-"+lang] = "n"
    for pkg in sorted(excluded | set(DATA["excluded_packages"])):
        cfg["PACKAGE_"+pkg] = "n"
    prefix = "TARGET_" + g["board"] + "_" + g["sub"]
    if cfg.get(prefix) != "y":
        raise ValueError("Seed target does not match group")
    multi = len(g["devices"]) > 1
    if multi:
        cfg.update(TARGET_MULTI_PROFILE="y", TARGET_PER_DEVICE_ROOTFS="y", TARGET_ALL_PROFILES="n")
    for dev in g["devices"].values():
        cfg[("TARGET_DEVICE_" + prefix[7:] if multi else prefix) + "_DEVICE_" + dev["profile"]] = "y"
    # A full pool and an equivalent variants pool must have the same cache key.
    for pkg in sorted({p for item in g["images"] for p in item["required"]}):
        cfg["PACKAGE_"+pkg] = "y"
    if any(i["docker"] for i in g["images"]):
        cfg.update(DOCKER_CGROUP_OPTIONS="y", DOCKER_NET_MACVLAN="y", DOCKER_STO_EXT4="y")
        for p in ("docker", "docker-compose", "dockerd", "luci-app-dockerman",
                  "luci-i18n-dockerman-zh-cn", "luci-lib-docker"):
            cfg["PACKAGE_"+p] = "y"
    if ib:
        cfg.update(IB="y", IB_STANDALONE="y", TARGET_ROOTFS_EXT4FS="y",
                   TARGET_ROOTFS_SQUASHFS="y", TARGET_ROOTFS_TARGZ="n")
        if g["board"] == "x86":
            cfg["GRUB_EFI_IMAGES"] = "y"
        cfg["TARGET_ROOTFS_PARTSIZE"] = str(max(d["size"] for d in g["devices"].values()))
    return "".join(f"# CONFIG_{k} is not set\n" if v == "n" else f"CONFIG_{k}={v}\n"
                   for k, v in cfg.items())


def packages(image, names):
    selected = set(names) - set(image["omit"])
    # A shared R2S/R5C pool can contain translations even without the app.
    if "luci-app-oled" not in image["required"]:
        selected = {p for p in selected if not p.startswith("luci-i18n-oled-")}
    # Use a positive list for LuCI. Seeds and future defaults must not grow lite.
    allowed = set(image["required"])
    if image["docker"]:
        allowed.add("luci-app-dockerman")
    removed = {p for p in selected if p.startswith("luci-app-") and p not in allowed}
    selected -= removed
    prefixes = tuple("luci-i18n-"+p[len("luci-app-"):]+"-" for p in removed | set(image["omit"])
                     if p.startswith("luci-app-"))
    return sorted(p for p in selected if not p.startswith(prefixes))


def requested_packages(image, names):
    """Leave optional libraries to APK. Unlike omit, these may return as dependencies."""
    selected = packages(image, names)
    if image["version"] == "full":
        return selected
    implicit = {"libQt6Xml", "rblibtorrent", "libtorrent-rasterbar",
                "owntone", "libffmpeg-full", "luci-lib-chartjs"}
    implicit.update(DATA["full_optional_backends"])
    return [p for p in selected if p not in implicit and not re.fullmatch(r"node[0-9]*", p)]
