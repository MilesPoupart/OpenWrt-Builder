"""Export exact commits. No default-branch fallback is allowed."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'locks/git.json').read_text())


def export(key, target, part=None, core=False):
    sha = LOCK[key]
    repo = key.split("@")[0]
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', repo) or not re.fullmatch('[a-f0-9]{40}', sha):
        raise ValueError(key)
    tree = Path(os.environ["TREE"]).resolve()
    dest = Path(target).resolve()
    if (core and dest != tree) or (not core and tree not in dest.parents):
        raise ValueError(f"Destination outside build tree: {dest}")
    cache = Path(os.environ["MIRRORS"]) / hashlib.sha256(repo.encode()).hexdigest()
    url = "https://github.com/" + repo + ".git"
    if not cache.exists():
        subprocess.run(["git", "init", "--bare", "-q", cache], check=True)
    git = ["git", "-C", str(cache)]
    if subprocess.call(git + ["cat-file", "-e", sha+"^{commit}"], stderr=subprocess.DEVNULL):
        subprocess.run(git + ["fetch", "--depth=1", "--no-tags", url,
                              sha+":refs/heads/pin-"+sha], check=True)
    print(key, sha[:12], part or "", "->", target, flush=True)
    if core:
        subprocess.run(["git","clone","--no-checkout","--no-hardlinks","-q",cache,dest],check=True)
        subprocess.run(["git","-C",dest,"checkout","-q","--detach",sha],check=True)
        return
    dest.mkdir(exist_ok=True,parents=True)
    if any(dest.iterdir()):
        raise ValueError(f"Refusing to overwrite {dest}")
    obj = sha if not part else sha+":"+part
    # Use git archive to omit nested .git directories.
    with subprocess.Popen(git+["archive",obj],stdout=subprocess.PIPE) as arc:
        subprocess.run(["tar","-x","-C",dest],stdin=arc.stdout,check=True)
        if arc.wait():
            raise RuntimeError(f"Cannot export {key}:{part}")


if __name__ == "__main__":
    export(*sys.argv[1:])
