"""Space estimates in GiB for the persistent builder, independent of firmware inputs."""
from contextvars import ContextVar
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from build_env import upstream_env

GIB = 1024**3
RESERVE = 10
ACTIVE = ContextVar("space_watch", default=None)


def note(text):
    print(text, file=sys.stderr, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY") and os.getenv("GITHUB_JOB") not in ("inventory","receive"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as out:
            print(text + "\n", file=out)


def available(work):
    values = {"Linux": shutil.disk_usage(work).free/GIB}
    if sys.platform == "linux" and "microsoft" in os.uname().release.lower():
        host = Path(os.environ.get("OWRT_HOST_DRIVE", "/mnt/d"))
        if not host.is_mount():
            raise SystemExit("Set OWRT_HOST_DRIVE to the mounted volume holding the WSL VHDX")
        values["宿主卷"] = shutil.disk_usage(host).free/GIB
    return values


def check(work, minimum, reason="阶段检查"):
    values = available(work)
    free = min(values.values())
    detail = "，".join(f"{k} 可用 {v:.2f} GiB" for k,v in values.items())
    deficit = max(0, minimum-free)
    note(f"**{reason}** · {detail}，要求 {minimum} GiB" +
         (f"，还差 {math.ceil(deficit*100)/100:.2f} GiB。" if deficit else "。"))
    if deficit:
        raise SystemExit("Insufficient free space. No cache was deleted.")


def profile(g):
    full = any(i["version"] == "full" for i in g["images"])
    docker = any(i["docker"] for i in g["images"])
    return "-".join([g["distro"], *sorted(g["devices"]), "full" if full else "lite",
                     "docker" if docker else "plain"])


def history(work, g):
    return work/"space-history"/(profile(g)+".json")


def pool(work, g):
    # Cold-start estimates only. Keep shared mirrors and downloads outside the pool.
    base = 80 + 4*(any(i["version"] == "full" for i in g["images"]))
    base += 2*any(i["docker"] for i in g["images"]) + 4*(len(g["devices"])-1)
    try:
        samples = json.loads(history(work,g).read_text())
        if not isinstance(samples,list) or not samples or not all(
                type(n) in (float,int) and math.isfinite(n) and n > 0 for n in samples):
            raise ValueError
        return max(math.ceil(base*.75), math.ceil(max(samples[-3:])*11/10)), "实测估算"
    except (OSError, ValueError, TypeError):
        return base, "初始估算"


def remember(work, g, peak):
    path = history(work,g)
    path.parent.mkdir(exist_ok=True)
    try:
        old = json.loads(path.read_text())
        if not isinstance(old,list):
            old = []
    except (ValueError,OSError):
        old = []
    samples = [n for n in old if type(n) in (int,float) and math.isfinite(n) and n > 0]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(samples[-2:] + [round(peak,3)]))
    tmp.replace(path)


def estimate(work, g, stage, warm=False):
    if stage == "image":
        return 15, "已有包池打包"
    size, source = pool(work,g)
    # One temporary ImageBuilder at a time. Earlier image pairs remain on disk.
    extra = 0
    if stage == "all":
        roots = [g["devices"][i["device"]]["size"] for i in g["images"]]
        extra = math.ceil(2*sum(roots[:-1])/1024)
    if warm:
        return max(25, math.ceil(size*.25) + RESERVE) + extra, "增量编译"
    return size + RESERVE + extra, "新建包池 · " + source


def preflight(work, groups, mode, stage, fingerprint):
    # Groups run serially, but each fresh pool remains allocated for the next group.
    from stages import candidates
    retained = total = 0
    for g in groups:
        ref = work/g["id"]/(fingerprint(g)+".json")
        warm = mode == "incremental" and (ref.is_file() or any(candidates(ref.parent)))
        required, why = estimate(work,g,stage,warm)
        note(f"{profile(g)} · {why} {required} GiB（含安全余量）。")
        total = max(total,retained+required)
        retained += required-RESERVE
    if groups:
        downloads = work/"downloads"
        cold = not downloads.exists() or not any(downloads.iterdir())
        check(work,total+(4 if cold else 0),"中转前检查" + (" · 空缓存预留 4 GiB" if cold else ""))


class Watch:
    def __init__(self, work):
        self.work = work
        self.start = self.low = None

    def sample(self):
        values = available(self.work)
        if self.start is None:
            self.start = values["Linux"]
            self.low = dict(values)
        for k,v in values.items():
            self.low[k] = min(self.low[k], v)
        if min(values.values()) < RESERVE:
            note(f"**空间保护** · 最低可用空间 {min(values.values()):.2f} GiB，已低于 {RESERVE} GiB。")
            raise SystemExit("Low disk space. Stopping this make only. Cache retained.")

    def record(self, g, tree):
        self.sample()
        # Sampled Linux free-space delta plus the final tree size as a lower bound.
        # Ignore host-only writes (e.g. another Windows application) when learning.
        try:
            allocated = int(subprocess.check_output(["du","-sx","-B1",tree.parent],text=True).split()[0])/GIB
        except (OSError, subprocess.CalledProcessError, ValueError, IndexError):
            note("无法统计包池目录，保留之前的空间估算。")
            return
        peak = max(allocated, self.start-self.low["Linux"])
        if peak > 0:
            try:
                remember(self.work,g,peak)
            except OSError:
                note("本次无法保存空间记录，后续沿用历史或初始估算。")
            note(f"**{profile(g)} 建池完成** · 目录 {allocated:.2f} GiB，采样估计峰值 {peak:.2f} GiB。")

    def run(self, cwd, cmd):
        self.sample()
        with subprocess.Popen(cmd,cwd=cwd,env=upstream_env(),start_new_session=True) as child:
            try:
                while True:
                    try:
                        code = child.wait(timeout=10)
                        break
                    except subprocess.TimeoutExpired:
                        self.sample()
            except BaseException:
                if child.poll() is None:
                    try:
                        os.killpg(child.pid,signal.SIGTERM)
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            os.killpg(child.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                raise
        self.sample()
        if code:
            raise subprocess.CalledProcessError(code,cmd)
