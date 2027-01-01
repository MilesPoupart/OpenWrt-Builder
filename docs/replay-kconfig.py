"""Compare Kconfig cycles using temporary package metadata, never patch the tree."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


def substitute(info, package, field, old, new):
    start = "\nPackage: " + package + "\n"
    if info.count(start) != 1:
        raise ValueError(f"Expected one recipe for {package}")
    prefix, part = info.split(start)
    part, end, rest = part.partition("\n\n")
    values = [line for line in part.splitlines() if line.startswith(field + ": ")]
    if len(values) != 1 or values[0].count(old) != 1:
        raise ValueError(f"Review {package} {field} before replay")
    return prefix + start + part.replace(values[0], values[0].replace(old, new)) + end + rest


def trial(root, work, info, label, verbose, seed):
    pkg = work / "package.in"
    top = work / "Config.in"
    source = work / "packages"
    result = work / (label + ".config")
    source.write_text(info, errors="surrogateescape")
    with pkg.open("w") as f:
        subprocess.run(["scripts/package-metadata.pl", "config", source],
                       cwd=root, stdout=f, check=True)
    template = (root / "Config.in").read_text()
    if template.count('source "tmp/.config-package.in"') != 1:
        raise ValueError("Unexpected Config.in")
    top.write_text(template.replace("tmp/.config-package.in", str(pkg)))
    p = subprocess.run(["scripts/config/conf", f"--defconfig={seed}",
                        "-w", result, top], cwd=root, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    blocks = p.stdout.split("recursive dependency detected!")[1:]
    if any("error:" in s and "recursive dependency detected!" not in s for s in p.stdout.splitlines()):
        raise ValueError(p.stdout[:1000])
    reference = root / ".config" if label == "base" else work / "base.config"
    same = result.read_bytes() == reference.read_bytes()
    if not same:
        changes = set(result.read_text().splitlines()) ^ set(reference.read_text().splitlines())
        print("  delta", sorted(x for x in changes if x.startswith("CONFIG_"))[:12])
    print(f"{label:18} cycles={len(blocks)} identical_to_{reference.name}={same}")
    if verbose or label == "base":
        for block in blocks:
            lines = re.findall(r"symbol (\S+) (.*?) (\S+)\n", block)
            if not lines:
                raise ValueError(block[:300])
            print("  " + " | ".join(" ".join(row) for row in lines))
    again = work / (label + ".again")
    subprocess.run(["scripts/config/conf", f"--defconfig={result}", "-w", again, top],
                   cwd=root, capture_output=True, check=True)
    if result.read_bytes() != again.read_bytes():
        delta = set(again.read_text().splitlines()) ^ set(result.read_text().splitlines())
        print("  second pass delta", sorted(delta)[:10])
    return (not blocks and result.read_bytes() == again.read_bytes()
            and result.read_bytes() == (work / "base.again").read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distro", choices=["immortal", "lede"])
    parser.add_argument("tree", type=Path)
    parser.add_argument("--seed", type=Path, help="Original config seed, defaults to the existing .config")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    root = args.tree.resolve(strict=True)
    if not {"CONFIG_TARGET_rockchip=y", "CONFIG_TARGET_x86=y"} & set((root / ".config").read_text().splitlines()):
        raise ValueError("Outside the tested Rockchip/x86 scope")
    seed = args.seed.resolve(strict=True) if args.seed else root / ".config"
    info = (root / "tmp/.packageinfo").read_text(errors="surrogateescape")
    edits = [
        ("strong", "luci-app-ipsec-server", "Depends",
         "(PACKAGE_strongswan-mod-kdf||PACKAGE_strongswan-mod-openssl||PACKAGE_strongswan-mod-wolfssl):", ""),
    ]
    if args.distro == "immortal":
        edits += [
            ("conflict", "mihomo-alpha", "Conflicts", "mihomo-meta", ""),
            ("ssr", "luci-app-ssr-plus", "Depends", ":mihomo ", ":mihomo-meta "),
            ("weechat", "luci-app-weechat", "Depends", "+weechat ", "+weechat-minimal "),
            ("luajit", "luajit2", "Provides", " luajit", ""),
        ]
    else:
        edits += [
            ("docker", "dockerd", "Depends", "+uci-firewall ", "+firewall4 "),
            ("qca", "kmod-qca-nss-ecm", "Depends", "+PACKAGE_iptables:iptables-mod-physdev ", ""),
        ]
    # Changes below are counterfactual tests, never production build inputs.
    with tempfile.TemporaryDirectory(prefix="owrt-kconfig-", dir=Path.home()) as tmp:
        work = Path(tmp).resolve()
        trial(root, work, info, "base", args.verbose, seed)
        for label, *edit in edits:
            info = substitute(info, *edit)
            ok = trial(root, work, info, label, args.verbose, seed)
        if args.distro == "lede":
            pieces = re.split(r"(?=^Source-Makefile: )", info, flags=re.M)
            prefix = "Source-Makefile: package/qca/qca-nss-ecm/"
            if sum(p.startswith(prefix) for p in pieces) != 1:
                raise ValueError("Review QCA ECM metadata")
            info = "".join(p for p in pieces if not p.startswith(prefix))
            ok = trial(root, work, info, "without-ecm", args.verbose, seed)
        if not ok:
            raise SystemExit("Residual cycles, unstable configuration or difference from base second pass")
        print("Final config is stable and matches base second pass byte for byte")


if __name__ == "__main__":
    main()
