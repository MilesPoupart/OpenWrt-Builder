"""Run from an existing x86/64 build root. Only the temporary APK root is written."""
from pathlib import Path
import re
import subprocess
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from plan import DATA, plan, requested_packages


def only(pattern):
    match, = Path.cwd().glob(pattern)
    return match


def main(work):
    apk = Path("staging_dir/host/bin/apk").resolve()
    target = only("staging_dir/target-x86_64_*")
    index = only("staging_dir/packages/*/packages.adb")
    baseline = dict(line.split(" - ", 1) for line in
                    only("bin/targets/x86/64/*.manifest").read_text().splitlines())
    pins = [f"{pkg}={(target / (pkg + '.version')).read_text().strip()}"
            for pkg in ("base-files", "libc", "kernel")]
    root = work / "root"
    keys = work / "keys"
    root.mkdir()
    keys.mkdir()
    (keys / "public-key.pem").write_bytes(Path("public-key.pem").read_bytes())
    cmd = [apk, "--usermode", "--root", root, "--keys-dir", keys,
           "--repositories-file", "/dev/null", "--repository", index.as_uri(),
           "--no-network", "--no-cache", "add", "--arch", "x86_64", "--no-scripts"]
    subprocess.run([*cmd, "--initdb"], check=True, stdout=subprocess.DEVNULL)
    for entry in plan("custom","variants","immortal/x86",docker="both")[0]["images"]:
        name = entry["name"]
        missing = sorted((set(entry["required"]) | set(DATA["required_backends"])) - baseline.keys())
        if missing:
            print(name, "Historical subset only. Missing required packages:", ", ".join(missing))
        omit = set(baseline) - set(requested_packages(entry,baseline))
        requested = set(baseline) - omit - {"kernel","libc","base-files"}
        result = subprocess.run([*cmd, "--simulate", *sorted(requested), *pins],
                                check=True, stdout=subprocess.PIPE, text=True)
        solved = dict(re.findall(r"Installing (\S+) \(([^)]+)\)", result.stdout))
        expected = {p: v for p, v in baseline.items() if p not in omit}
        if not solved or solved != expected:
            raise SystemExit(f"{name} differs: {sorted(solved.items() ^ expected.items())[:30]}")
        print(name, result.stdout.strip().splitlines()[-1])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder))
