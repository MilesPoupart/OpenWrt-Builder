"""Persistent phase boundaries for a single Actions group on one Linux runner."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

import disk_budget as budget
import resume
from plan import symbols, render
from verify_config import resolve

PHASES = ("prepare", "toolchain", "kernel", "packages", "imagebuilder")
GOALS = {"toolchain": "toolchain", "kernel": "target", "packages": "package"}


def install_goals(tree):
    # Let the inner OpenWrt make resolve the real stamp names and their prerequisites.
    # The outer make retains its normal prereq / configuration checks.
    makefile = tree/"Makefile"
    text = makefile.read_text()
    if "builder-toolchain:" in text:
        raise ValueError("Unexpected Builder targets in upstream Makefile")
    for name in ("tools", *GOALS.values()):
        if "$("+name+"/stamp-compile)" not in text:
            raise ValueError("Review upstream stamp for "+name)
    with makefile.open("a") as f:
        f.write("\nifneq ($(strip $(toolchain/stamp-compile)),)\n")
        for phase, name in GOALS.items():
            f.write(f".PHONY: builder-{phase}\nbuilder-{phase}: $({name}/stamp-compile)\n")
        f.write("endif\n")


def candidates(group):
    for path in sorted(group.glob("*.pending"),key=lambda p:p.stat().st_mtime_ns,reverse=True):
        try:
            data = json.loads(path.read_text())
            tree = Path(data["path"])
            if (path.is_symlink() or path.stem != data["key"] or not str(data.get("run")).isdecimal()
                    or tree.resolve()!=tree or tree.parent.parent!=group or tree.name!="openwrt"
                    or not tree.parent.name.startswith("pool-") or not (tree/".config").is_file()
                    or path.with_suffix(".json").exists()
                    or (tree/"dl").resolve() != group.parent/"downloads"
                    or not (tree/"build_dir").is_dir() or not (tree/"staging_dir").is_dir()):
                continue
            yield path,tree,data
        except (OSError,ValueError,KeyError,TypeError):
            continue


def compatible(tree, fresh, group=None):
    old = symbols((tree/".config").read_text())
    new = symbols((fresh/".config").read_text())
    if old != new:
        # Only adopt the exact former seed for this same Lite request.
        if not group or any(i["version"] != "lite" for i in group["images"]):
            return False
        protected = ("TARGET_", "KERNEL_", "GCC_", "BINUTILS_", "LIBC_", "TOOLCHAIN_")
        if any(old.get(k) != new.get(k) for k in old.keys() | new.keys() if k.startswith(protected)):
            return False
        with tempfile.TemporaryDirectory(dir=fresh.parent) as directory:
            seed, resolved = Path(directory)/"legacy", Path(directory)/"resolved"
            seed.write_text(render(group, legacy_pool=True))
            resolve(fresh, seed, resolved)
            if symbols(resolved.read_text()) != old:
                return False
    for name in ("rules.mk","include","tools","toolchain","target"):
        check = subprocess.run(["rsync","-rlcni","--delete",str(fresh/name),str(tree)+"/"],
                               capture_output=True,check=True)
        if check.stdout:
            return False
    return True


def plan_phase(meta, phase):
    completed = meta.get("done",[])
    if completed != list(PHASES[:len(completed)]):
        raise ValueError("Invalid phase history")
    if phase in completed:
        return False
    if len(completed) >= len(PHASES) or PHASES[len(completed)] != phase:
        raise ValueError("Missing earlier phase. Re-run prepare for this group.")
    return True


def run_phase(meta, pending, phase, operation):
    if not plan_phase(meta,phase):
        budget.note(f"已复用完成阶段 {phase}")
        return
    operation()
    watch=budget.ACTIVE.get()
    if watch and watch.start is not None:
        meta.setdefault("start_free",watch.start)
        meta["min_free"]=min(meta.get("min_free",watch.start),watch.low["Linux"])
        watch.start=meta["start_free"]
        watch.low["Linux"]=meta["min_free"]
    meta.setdefault("done",[]).append(phase)
    resume.save(pending,meta)


def measured(phase, work, operation):
    start = time.monotonic()
    before = budget.available(work)
    state = "失败"
    try:
        operation()
        state = "完成"
    finally:
        after = budget.available(work)
        cost = "，".join(f"{k} 可用 {v:.1f} GiB（变化 {v-before[k]:+.2f}）" for k,v in after.items())
        budget.note(f"**{phase} · {state}**　耗时 {time.monotonic()-start:.0f} 秒，{cost}")
