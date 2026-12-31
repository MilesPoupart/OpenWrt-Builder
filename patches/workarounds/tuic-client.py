"""Drop only the obsolete Rust patch shipped by fw876/helloworld for TUIC 2.1.0."""
import hashlib
from pathlib import Path
import re
import sys


SOURCE = "d2f000280e1bdac313f459a6139049f4290f5027977db4e6b97df6b5dbfa6d4d"
OBSOLETE = "9f25f63aa48e7f56370fa1854f674aec7777d376985f93567f2d434a0eff8fd0"


def apply(root):
    package = root / "package/community/helloworld/tuic-client"
    patch = package / "patches/001-Fix-rust-stable-build.patch"
    if not patch.exists():
        return "skip: no obsolete patch"
    if patch.resolve() != patch:
        raise SystemExit("TUIC: unexpected symlink in patch path")
    recipe = (package / "Makefile").read_text(encoding="utf-8")
    if not re.search(r"^PKG_VERSION:=2\.1\.0$", recipe, re.M):
        return "skip: different TUIC version"
    if not re.search(r"^PKG_HASH:=" + SOURCE + "$", recipe, re.M):
        raise SystemExit("TUIC 2.1.0: source hash changed, review workaround")
    if hashlib.sha256(patch.read_bytes()).hexdigest() != OBSOLETE:
        raise SystemExit("TUIC 2.1.0: patch changed, review upstream before removing it")
    # The new crates/tuic-client/src/main.rs no longer uses #![feature(ip)].
    patch.unlink()
    return "removed obsolete 2.1.0 Rust feature patch"


if __name__ == "__main__":
    print("tuic-client:", apply(Path(sys.argv[1]).resolve(strict=True)))
