"""Read-only seed replay for a prepared tree. Output CSV on stdout."""
import argparse
import csv
import hashlib
from pathlib import Path
import sys
import tempfile

from build import check_symbols
from plan import plan, render, symbols
from verify_config import resolve, compare, lite_pool


def cases(group):
    for split in (False, True):
        for mode in ("disabled", "enabled"):
            for preset in ("lite", "full", "variants"):
                for g in plan("all", preset, split=split, docker=mode):
                    if g["distro"] + "-" + g["board"] != group:
                        continue
                    if not split or g["board"] == "rockchip":
                        yield g, preset+"-"+mode


def replay(g, tree, top, tmp):
    seed, first, second = [tmp / x for x in ("seed", "first", "second")]
    seed.write_text(render(g))
    cycles, drift, equal = "", "", ""
    if top:
        old = tmp / "old"
        old2 = tmp / "old2"
        log = resolve(tree, seed, old, top, strict=False)
        cycles = log.count("recursive dependency detected!")
        resolve(tree, old, old2, top, strict=False)
        a, b = symbols(old.read_text()), symbols(old2.read_text())
        drift = " ".join(sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k)))
    resolve(tree, seed, first)
    resolve(tree, first, second)
    compare(first.read_text(), second.read_text())
    c = symbols(first.read_text())
    check_symbols(g, c)
    lite_pool(g, c)
    if top:
        compare(old2.read_text(), first.read_text())
        equal = "yes"
    count = sum(k.startswith("PACKAGE_") and value == "y" for k,value in c.items())
    return cycles, drift, 0, "yes", equal, count, hashlib.sha256(first.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=[g["id"] for g in plan("all")])
    p.add_argument("tree", type=Path)
    p.add_argument("--before", type=Path, help="Pre-fix Config.in with frozen package metadata")
    args = p.parse_args()
    tree = args.tree.resolve(strict=True)
    top = args.before.resolve(strict=True) if args.before else None
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("group","devices","preset","old_cycles","old_drift","new_cycles",
                     "stable","matches_old_pass2","package_symbols_y","config_sha256"))
    seen = {}
    with tempfile.TemporaryDirectory(dir=tree.parent) as work:
        for g, preset in cases(args.group):
            key = render(g)
            if key not in seen:
                seen[key] = replay(g, tree, top, Path(work))
            writer.writerow((args.group, "+".join(g["devices"]), preset, *seen[key]))


if __name__ == "__main__":
    main()
