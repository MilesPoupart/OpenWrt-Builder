"""Temporary fixes for OpenWrt package metadata in isolated build trees."""
from pathlib import Path
import subprocess
import sys

# OpenWrt PR 26444, backport of main 87215b42ce. Remove after 25.12 adopts it.
RANK_PATCH = Path(__file__).resolve().with_name("immortal-kconfig.patch")


def rank_state(root):
    source = root/"scripts/package-metadata.pl"
    if not source.is_file() or source.resolve() != source:
        return "unknown"
    cmd = ["git", "apply", "--include=scripts/package-metadata.pl"]

    def matches(*args):
        return subprocess.run(cmd + ["--check", *args, str(RANK_PATCH)], cwd=root,
                              capture_output=True).returncode == 0

    if matches("--reverse"):
        return "present"
    return "needed" if matches() else "unknown"


def provider_rank(root):
    state = rank_state(root)
    if state == "present":
        print("Provider rank fix already present")
        return
    if state != "needed":
        raise ValueError("Review upstream package-metadata.pl against OpenWrt PR 26444")
    subprocess.run(["git", "apply", "--include=scripts/package-metadata.pl", str(RANK_PATCH)], cwd=root, check=True)
    print("Applied OpenWrt PR 26444")


CONFLICT = '''		# Keep the reverse constraint for menuconfig, both in APK.
		next if $pkgname eq 'mihomo-alpha' && $depend eq 'mihomo-meta';
'''


def rewrite(file, edits):
    if file.resolve() != file:
        raise ValueError(f"Unexpected link: {file}")
    text = file.read_text()
    for before, after in edits:
        if text.count(after) == 1 and before not in text.replace(after, ""):
            continue
        if text.count(before) != 1 or after in text:
            raise ValueError(f"Patch anchor changed: {file}")
        text = text.replace(before, after)
    file.write_text(text)
    print("Kconfig workaround:", file)


def apply(root, distro, board):
    if board not in ("rockchip", "x86") or distro not in ("lede", "immortal"):
        raise ValueError("Unsupported target")
    rewrite(root/"package/community/luci-app-ipsec-server/Makefile", [
        ("+(PACKAGE_strongswan-mod-kdf||PACKAGE_strongswan-mod-openssl||PACKAGE_strongswan-mod-wolfssl):strongswan-minimal",
         "+strongswan-minimal")])
    if distro == "lede":
        rewrite(root/"customfeeds/packages/utils/dockerd/Makefile",
                [("    +uci-firewall ", "    +firewall4 ")])
        file = root/"package/qca/qca-nss-ecm/Makefile"
        off = file.with_name("Makefile.builder-disabled")
        if file.exists():
            if file.resolve() != file or "DEPENDS:=@TARGET_qualcommax " not in file.read_text():
                raise ValueError("Review QCA ECM target")
            if off.exists():
                raise ValueError("Unexpected ECM backup")
            file.rename(off)
            print("Isolated non-target ECM recipe:", file)
    else:
        provider_rank(root)
        conflict = '\t\tnext unless $package{$depend};'
        rewrite(root/"scripts/package-metadata.pl",
                [(conflict, CONFLICT + conflict)])


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True), *sys.argv[2:])
