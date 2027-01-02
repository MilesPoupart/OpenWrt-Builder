"""Fetch the selected branches once per invocation, including shell helper calls."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib
from datetime import datetime, timezone
import json
import os
import re
import subprocess
import sys
import time
import http.client
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
ROLLBACK = ROOT / "patches/workarounds/rollback.json"
LEDE_RECIPES = json.loads((ROOT/"patches/workarounds/lede-packages.json").read_text())


def exception(kind, key):
    if not ROLLBACK.exists():
        return None
    entry = json.loads(ROLLBACK.read_text(encoding="utf8")).get(kind, {}).get(key)
    if entry is not None and not (entry["reason"].strip() and entry["remove_when"].strip()):
        raise ValueError("Document the upstream regression and exit condition: " + key)
    return entry


def remote(key):
    repo, _, branch = key.partition("@")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError(key)
    if branch and not re.fullmatch(r"[\w./-]+", branch):
        raise ValueError(key)
    ref = "refs/heads/" + branch if branch else "HEAD"
    rollback = exception("git", key)
    if rollback:
        ref = rollback["commit"]
        if not re.fullmatch("[0-9a-f]{40}", ref):
            raise ValueError(key)
        print("Temporary rollback:", key, rollback["reason"], flush=True)
    return "https://github.com/" + repo + ".git", ref


def retry(operation):
    for delay in (0,5,20):
        if delay:
            time.sleep(delay)
        try:
            return operation()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, urllib.error.URLError,
                TimeoutError, ConnectionError, http.client.IncompleteRead) as exc:
            if delay==20 or (isinstance(exc, urllib.error.HTTPError) and exc.code in (400,401,404)):
                raise
            print("Retrying network operation:",exc,file=sys.stderr,flush=True)


def fetch(key):
    import fcntl
    url, ref = remote(key)
    name = hashlib.sha256(key.encode()).hexdigest()
    cache = Path(os.environ["OWRT_MIRRORS"]) / hashlib.sha256(url.encode()).hexdigest()
    current = Path(os.environ["OWRT_RUN_CACHE"]) / name
    with cache.with_suffix(".mutex").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if not current.exists() and os.environ.get("OWRT_RELAY"):
            snapshot=json.loads(Path(os.environ["OWRT_RELAY"]).read_text())
            sha=snapshot.get(name,"")
            if not re.fullmatch("[0-9a-f]{40}",sha):
                raise ValueError("Missing hosted source: "+key)
            subprocess.run(["git","-C",cache,"cat-file","-e",sha+"^{commit}"],check=True)
            current.write_text(sha)
        if not current.exists():
            if not cache.exists():
                subprocess.run(["git", "init", "--bare", "-q", cache], check=True)
            git = ["git", "-C", cache]
            dest = "refs/heads/source-" + name
            retry(lambda: subprocess.run(git + ["fetch", "-q", "--depth=1", "--no-tags", url,
                                  "+" + ref + ":" + dest], check=True, timeout=300))
            sha = subprocess.check_output(git + ["rev-parse", dest+"^{commit}"], text=True).strip()
            current.write_text(sha)
        return cache, current.read_text()


def revision(key, part):
    cache, sha = fetch(key)
    obj = sha + (":" + part if part else "^{tree}")
    return subprocess.check_output(["git", "-C", cache, "rev-parse", "--verify", obj],
                                   text=True).strip()


def unchanged(previous):
    if not previous:
        return False
    def matches(row):
        key, part, old = row
        return revision(key, part) == old
    with ThreadPoolExecutor(5) as workers:
        return all(list(workers.map(matches, previous)))


def luci_revision(cache, sha):
    # Match luci.mk's UTC year, day of year, seconds since midnight and short hash.
    epoch = int(subprocess.check_output(["git", "-C", cache, "show", "-s", "--format=%ct", sha]))
    date = datetime.fromtimestamp(epoch, timezone.utc)
    return f"{date:%y.%j}.{epoch % 86400:05d}~{sha[:7]}"


def export(key, target, part=None, core=False):
    tree = Path(os.environ["OWRT_TREE"]).resolve()
    dest = Path(target).resolve()
    if (core and dest != tree) or (not core and tree not in dest.parents):
        raise ValueError(f"Destination outside build tree: {dest}")
    cache, sha = fetch(key)
    with (tree.parent/"inputs.jsonl").open("a") as log:
        print(json.dumps([key, part, revision(key, part)]), file=log)
    print(key, sha[:12], part or "", "->", target, flush=True)
    if core:
        subprocess.run(["git", "clone", "--no-checkout", "--no-hardlinks", "-q", cache, dest], check=True)
        subprocess.run(["git", "-C", dest, "checkout", "-q", "--detach", sha], check=True)
        return
    dest.mkdir(exist_ok=True, parents=True)
    if any(dest.iterdir()):
        raise ValueError(f"Refusing to overwrite {dest}")
    obj = sha if not part else sha+":"+part
    with subprocess.Popen(["git","-C",cache,"archive",obj],stdout=subprocess.PIPE) as arc:
        subprocess.run(["tar","-x","-C",dest],stdin=arc.stdout,check=True)
        if arc.wait():
            raise RuntimeError(f"Cannot export {key}:{part}")
    return cache, sha


if __name__ == "__main__":
    export(*sys.argv[1:])
