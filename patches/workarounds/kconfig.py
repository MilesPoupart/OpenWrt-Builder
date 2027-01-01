"""Temporary fixes for locked OpenWrt package metadata in isolated build trees."""
from hashlib import sha256
from pathlib import Path
import sys

IPSEC = "c55d5d1704ce0bcd30a54ae051088461717d84c2663ceb053e1b424f5a831ac4"
DOCKER = "e93d61d831344df87279198ce2454b3acc8e9c7f6da5a140153fb975b7e27fd5"
ECM = "6f89c38bd7c9dd36b8fb2d7d5ba8021915e8620145674df3c30947dc4734e870"
GENERATOR = "ffa8d04ca34fd706e415131b1c99c423b3ff39b6907cb65b4fadf7378ff49646"

# Only drop inherited, always satisfied architecture checks for these targets.
# Keep the actual provider choices, their own guards and package-level conflicts.
ARCH = r'''		# Builder: avoid recursive virtual-provider architecture conditions.
		if ($only_dep && $m eq 'depends on' && $condition &&
		    index($condition, "<PACKAGE_$pkgname") >= 0) {
			next if $pkgname =~ /^(dnsdist|dnsdist-full|snort3|openappid|knot-resolver)$/ &&
				$condition =~ /PACKAGE_luajit2</ && $depend eq '!riscv64';
			next if $pkgname eq 'luci-app-weechat' &&
				$condition =~ /PACKAGE_weechat-full</ && $depend eq '!arc';
			next if $pkgname eq 'luci-app-ssr-plus' &&
				$condition =~ /PACKAGE_mihomo-alpha</ &&
				$depend =~ /^\(aarch64\|.*\|x86_64\)$/;
		}
'''
CONFLICT = '''		# Keep the reverse constraint for menuconfig, both in APK.
		next if $pkgname eq 'mihomo-alpha' && $depend eq 'mihomo-meta';
'''


def rewrite(file, digest, edits):
    if file.resolve() != file:
        raise ValueError(f"Unexpected link: {file}")
    raw = file.read_bytes()
    if sha256(raw).hexdigest() != digest:
        # Reconstruct the original to distinguish a repeated run from drift.
        old = raw.decode()
        for before, after in reversed(edits):
            if old.count(after) != 1:
                raise ValueError(f"Review changed upstream: {file}")
            old = old.replace(after, before)
        if sha256(old.encode()).hexdigest() != digest:
            raise ValueError(f"Review changed upstream: {file}")
        return
    text = raw.decode()
    for before, after in edits:
        if text.count(before) != 1:
            raise ValueError(f"Patch anchor changed: {file}")
        text = text.replace(before, after)
    file.write_text(text)
    print("Kconfig workaround:", file)


def apply(root, distro, board):
    if board not in ("rockchip", "x86") or distro not in ("lede", "immortal"):
        raise ValueError("Unsupported target")
    rewrite(root/"package/community/luci-app-ipsec-server/Makefile", IPSEC, [
        ("+(PACKAGE_strongswan-mod-kdf||PACKAGE_strongswan-mod-openssl||PACKAGE_strongswan-mod-wolfssl):strongswan-minimal",
         "+strongswan-minimal")])
    if distro == "lede":
        rewrite(root/"customfeeds/packages/utils/dockerd/Makefile", DOCKER,
                [("+uci-firewall", "+firewall4")])
        file = root/"package/qca/qca-nss-ecm/Makefile"
        off = file.with_name("Makefile.builder-disabled")
        current = file if file.exists() else off
        if current.resolve() != current or sha256(current.read_bytes()).hexdigest() != ECM:
            raise ValueError("Review QCA ECM recipe")
        if file.exists():
            if off.exists():
                raise ValueError("Unexpected ECM backup")
            file.rename(off)
            print("Isolated non-target ECM recipe:", file)
    else:
        anchor = '\t\tif ($condition) {\n\t\t\tif ($m =~ /select/)'
        conflict = '\t\tnext unless $package{$depend};'
        rewrite(root/"scripts/package-metadata.pl", GENERATOR,
                [(anchor, ARCH + anchor), (conflict, CONFLICT + conflict)])


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True), *sys.argv[2:])
