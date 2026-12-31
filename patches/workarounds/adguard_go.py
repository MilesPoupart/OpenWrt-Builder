"""Fix a single locked ImmortalWrt recipe after replacing the Go feed."""
from hashlib import sha256
from pathlib import Path
import sys

KNOWN = "ae0a6604ca15ec8b4700af13ab71d36f3c0b9951f12811482724f2be708372ad"


def apply(root):
    base = root / "customfeeds/packages"
    recipe = base / "net/adguardhome/Makefile"
    go = base / "lang/golang/golang/Makefile"
    old = b"PKG_BUILD_DEPENDS:=golang1.27/host"
    src = recipe.read_bytes()
    if old not in src or (base / "lang/golang1.27").exists():
        return "skip: no incompatible dependency"
    if sha256(src).hexdigest() != KNOWN or recipe.resolve() != recipe:
        raise SystemExit("Review changed AdGuardHome recipe before adjusting Go")
    lines = go.read_text().splitlines()
    if not {"PKG_NAME:=golang", "GO_VERSION_MAJOR_MINOR:=1.27"} <= set(lines):
        raise SystemExit("Expected golang/host 1.27")
    recipe.write_bytes(src.replace(old, b"PKG_BUILD_DEPENDS:=golang/host"))
    return "AdGuardHome 1.0.3: use matching golang/host"


if __name__ == "__main__":
    print(apply(Path(sys.argv[1]).resolve(strict=True)))
