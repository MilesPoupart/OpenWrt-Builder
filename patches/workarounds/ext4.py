"""LEDE only. Remove when preinit restores settings on writable ext4 natively."""
from pathlib import Path
import sys

FIX = """\t# Builder: remount a read-only ext4 root before restoring settings.
\twhile read -r dev point fs opts rest; do
\t\t[ "$point" = / ] && [ "$fs" = ext4 ] || continue
\t\tcase ",$opts," in
\t\t\t*,ro,*) mount -o remount,rw,noatime / ;;
\t\tesac
\t\tbreak
\tdone < /proc/mounts
"""


def apply(file):
    text = file.read_text()
    if FIX in text or "remount,rw" in text:
        return
    anchor = '\t[ -f /sysupgrade.tgz -o -f /tmp/sysupgrade.tar ] && {'
    if text.count(anchor)!=1:
        raise ValueError("Review LEDE preinit restore hook")
    file.write_text(text.replace(anchor,FIX+anchor))


if __name__=="__main__":
    apply(Path("package/base-files/files/lib/preinit/80_mount_root"))
