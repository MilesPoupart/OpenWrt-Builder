"""Only for offline APK installation, after extraction and before post-install."""
from pathlib import Path


def executable(path):
    if not path.is_file() or path.resolve() != path.absolute():
        raise ValueError(f"Unexpected APK script path: {path}")
    path.chmod(path.stat().st_mode | 0o111)


def repair(root):
    # Retire when the packages respect IPKG_INSTROOT and install executable
    # scripts. Keep default_postinst and device-side updates intact.
    guard = '[ -z "$IPKG_INSTROOT" ] || exit 0\n'
    for app, marker, target in (
        ("easytier", "chmod +x /etc/init.d/easytier", "etc/init.d/easytier"),
        ("onliner", "chmod -R 755 /usr/share/onliner/*", "usr/share/onliner/setnlbw.sh"),
    ):
        for script in (root/"lib/apk/db").glob(f"luci-app-{app}-[0-9]*.post-install"):
            text = script.read_text()
            base, sep, custom = text.partition("\ndefault_postinst\n")
            if not sep or guard in custom or marker not in map(str.strip, custom.splitlines()):
                continue
            executable(root/target)
            # The custom tail also accesses /tmp and /etc on the host.
            script.write_text(base + sep + guard + custom)
            print("ImageBuilder: corrected offline post-install for", app)

    # netspeedtest 5.2.1 still chmods a removed rpcd helper on first boot.
    # Retire when the defaults script no longer references the missing path.
    defaults = root/"etc/uci-defaults/zzz_luci-app-netspeedtest"
    rpc = "usr/libexec/rpcd/luci.netspeedtest"
    if defaults.is_file() and not (root/rpc).exists():
        paths = ("etc/init.d/netspeedtest", "usr/bin/netspeedtest.sh", "usr/bin/speedtest")
        old = "chmod +x /" + " /".join((*paths, rpc))
        text = defaults.read_text()
        if old in text.splitlines():
            for name in paths:
                executable(root/name)
            defaults.write_text(text.replace(old + "\n", ""))
            print("ImageBuilder: set netspeedtest permissions before first boot")


if __name__ == "__main__":
    repair(Path.cwd())
