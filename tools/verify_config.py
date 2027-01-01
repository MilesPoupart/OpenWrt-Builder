"""Permanent checks shared by fresh, incremental and image-only builds."""
import os
import subprocess
import tempfile
from pathlib import Path
from plan import symbols


def check_log(text):
    errors = [s for s in text.splitlines()
              if "error:" in s.lower() or "recursive dependency detected" in s.lower()]
    if errors:
        raise ValueError("Kconfig errors:\n" + "\n".join(errors[:20]))


def compare(first, second):
    if first != second:
        a, b = symbols(first), symbols(second)
        changed = [f"{k}: {a.get(k)} -> {b.get(k)}" for k in sorted(a.keys() | b.keys())
                   if a.get(k) != b.get(k)]
        raise ValueError("Unstable .config: " + (", ".join(changed[:30]) or "ordering or comments changed"))


def resolve(tree, source, output, top="Config.in", strict=True):
    result = subprocess.run(["scripts/config/conf", f"--defconfig={source}",
                             "-w", str(output), str(top)], cwd=tree,
                            capture_output=True, text=True, check=True,
                            env={**os.environ, "LC_ALL": "C"})
    log = result.stdout + result.stderr
    if strict:
        check_log(log)
    return log


def verify(tree):
    with tempfile.TemporaryDirectory(dir=tree.parent) as tmp:
        output = Path(tmp) / "again.config"
        resolve(tree, ".config", output)
        compare((tree/".config").read_text(), output.read_text())
