"""Temporary fixes for OpenWrt package metadata in isolated build trees."""
from pathlib import Path
import sys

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
        anchor = '\t\tif ($condition) {\n\t\t\tif ($m =~ /select/)'
        conflict = '\t\tnext unless $package{$depend};'
        rewrite(root/"scripts/package-metadata.pl",
                [(anchor, ARCH + anchor), (conflict, CONFLICT + conflict)])


if __name__ == "__main__":
    apply(Path(sys.argv[1]).resolve(strict=True), *sys.argv[2:])
