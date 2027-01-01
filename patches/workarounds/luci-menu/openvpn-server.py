"""Lienol 20250227-r2. Retire once the conffile matches the controller."""
from pathlib import Path


def fix(root):
    config = "/etc/config/luci-app-openvpn-server"
    defaults = (root / ("root" + config)).read_text()
    if "option enabled '0'" not in defaults:
        raise ValueError("Review OpenVPN defaults before packaging")
    recipe = root / "Makefile"
    text = recipe.read_text()
    old = "/etc/config/luci-app-openvpn\n"
    if config in text.splitlines():
        return
    if text.count(old) != 1:
        raise ValueError("Review OpenVPN conffiles")
    recipe.write_text(text.replace(old, config + "\n"))


if __name__ == "__main__":
    fix(Path("luci-app-openvpn-server"))
