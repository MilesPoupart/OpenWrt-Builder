"""Transfer missing Git objects and verified OpenWrt downloads, never a worktree."""
from collections import defaultdict
from pathlib import Path
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import errno
import subprocess
import tempfile

import build
import sources
import resume
from plan import plan

HEX = re.compile("[0-9a-f]{64}")
REV = re.compile("[0-9a-f]{40}")
SAFE = re.compile(r"[A-Za-z0-9_+~.@-]+")
TEST = "zsh-users/zsh-autosuggestions"


def message(text):
    print(text,flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY") and os.getenv("GITHUB_JOB") not in ("inventory","receive"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:
            print(text,file=f)


def valid(path):
    return bool(path.parts and all(SAFE.fullmatch(p) and not p.startswith(".") for p in path.parts))


def files(root):
    for path in root.rglob("*"):
        relative=path.relative_to(root)
        if valid(relative) and path.is_file() and not path.is_symlink() and path.stat().st_size:
            yield relative,path


def git(cache,*args):
    return subprocess.check_output(["git","-C",cache,*args],text=True).strip()


def inventory(work,groups):
    mirrors=work/"mirrors"
    refs={}
    for cache in mirrors.iterdir():
        if cache.is_dir() and HEX.fullmatch(cache.name):
            for line in git(cache,"for-each-ref","--format=%(refname:short) %(objectname)","refs/heads").splitlines():
                name,sha=line.split()
                if re.fullmatch("source-[0-9a-f]{64}",name):
                    refs[name[7:]]=sha
    downloads={str(rel):build.digest(p) for rel,p in files(work/"downloads")}
    pools={}
    for g in groups:
        ref=work/g["id"]/(build.fingerprint(g)+".json")
        if ref.is_file() and os.environ.get("OWRT_MODE")=="incremental":
            pools[g["id"]]=json.loads(ref.read_text()).get("inputs",[])
    # No local paths, credentials, .git configs, signing keys or file contents.
    message(f"本机缓存 · {len(refs)} 个源码引用，{len(downloads)} 个下载文件，{len(pools)} 个可复用包池")
    return dict(refs=refs,downloads=downloads,pools=pools)


def prefetch(tree, known):
    # Run upstream's download prerequisites with real archives before applying
    # the remote inventory. An empty DOWNLOAD_DIRS skips only the bulk fetch.
    build.run(tree, "make", "download", "DOWNLOAD_DIRS=", "-j4", "V=s")
    mark_cached(tree, known)
    sources.retry(lambda: build.run(tree, "make", "download", "-j4"))


def mark_cached(tree,known):
    # In the disposable hosted tree only. A filename alone never proves a hit.
    include=tree/"include/download.mk"
    text=include.read_text()
    anchor="  $(DL_DIR)/$(FILE):\n"
    if text.count(anchor)!=1:
        raise ValueError("Review OpenWrt download rule")
    entries=[]
    for name,sha in known.items():
        if valid(Path(name)) and HEX.fullmatch(sha):
            entries.append(f"BuilderHash/{name}:={sha}")
    rule="""  ifneq ($(filter $(HASH) $(MIRROR_HASH),$(BuilderHash/$(if $(DL_SUBDIR),$(DL_SUBDIR)/)$(FILE))),)
  $(DL_DIR)/$(FILE):
	@:
  else
"""
    start=text.index(anchor)
    end=text.index("\nendef",start)
    include.write_text("\n".join(entries)+"\n"+text[:start]+rule+text[start:end]+"\n  endif"+text[end:])


def pack(cache,heads,previous,dest):
    revs=list(set(heads))
    for sha in set(previous):
        if REV.fullmatch(sha) and subprocess.run(["git","-C",cache,"cat-file","-e",sha+"^{commit}"],
                                                stderr=subprocess.DEVNULL).returncode==0:
            revs.append("^"+sha)
    with dest.open("wb") as stream:
        subprocess.run(["git","-C",cache,"pack-objects","--stdout","--revs","--quiet"],
                       input=("\n".join(revs)+"\n").encode(),stdout=stream,check=True)


def stage(work,groups,have,out,smoke=False):
    inputs=set()
    downloads=work/"downloads"
    for g in groups:
        prior=have["pools"].get(g["id"])
        if prior and sources.unchanged(prior):
            inputs.update(row[0] for row in prior)
            message(g["id"]+" · 源码和包池未变，跳过 make download")
            continue
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            tree=Path(tmp)/"openwrt"
            os.environ["OWRT_TREE"]=str(tree)
            build.prepare(g,tree)
            inputs.update(json.loads(x)[0] for x in (tree.parent/"inputs.jsonl").read_text().splitlines())
            (tree/"dl").mkdir(exist_ok=True)
            (tree/"dl").rmdir()
            (tree/"dl").symlink_to(downloads)
            prefetch(tree, have["downloads"])
    if smoke:
        inputs.add(TEST)
        data=b"OpenWrt Builder relay test\n"
        if have["downloads"].get("test.txt")!=hashlib.sha256(data).hexdigest():
            (downloads/"test.txt").write_bytes(data)
    refs={}
    changed=defaultdict(list)
    for key in sorted(inputs):
        cache,sha=sources.fetch(key)
        name=hashlib.sha256(key.encode()).hexdigest()
        refs[name]=[cache.name,sha]
        if have["refs"].get(name)!=sha:
            changed[cache].append(name)
    out.mkdir(parents=True,exist_ok=True)
    for cache,names in changed.items():
        pack(cache,[refs[n][1] for n in names],[have["refs"].get(n,"") for n in names],
             out/(cache.name+".pack"))
    sums={}
    for rel,file in files(downloads):
        sha=build.digest(file)
        if have["downloads"].get(str(rel))==sha:
            continue
        dest=out/"dl"/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        try:
            os.link(file,dest)
        except OSError as exc:
            if exc.errno!=errno.EXDEV:
                raise
            shutil.copyfile(file,dest)
        sums[str(rel)]=sha
    packs={f.name:build.digest(f) for f in out.glob("*.pack")}
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            print("changed="+str(bool(packs)).lower(),file=f)
    size=sum(p.stat().st_size for _,p in files(out))
    resume.save(out/"delta.json",dict(refs=refs,packs=packs,downloads=sums,run=resume.run_id()))
    message(f"托管机增量 · {len(packs)} 个 Git 包，{len(sums)} 个依赖文件，{size/1048576:.2f} MiB。另附本次索引。")


def receive(work,delta,smoke=False):
    index=json.loads((delta/"delta.json").read_text())
    if index["run"]!=resume.run_id():
        raise ValueError("Unrelated transfer")
    for name,sha in index["packs"].items():
        if not re.fullmatch("[0-9a-f]{64}[.]pack",name) or build.digest(delta/name)!=sha:
            raise ValueError("Invalid Git pack")
        cache=work/"mirrors"/name[:-5]
        if not cache.exists():
            subprocess.run(["git","init","--bare","-q",cache],check=True)
        with (delta/name).open("rb") as data:
            subprocess.run(["git","-C",cache,"index-pack","--stdin"],stdin=data,check=True)
    snapshot={}
    for name,(repo,sha) in index["refs"].items():
        if not HEX.fullmatch(name) or not HEX.fullmatch(repo) or not REV.fullmatch(sha):
            raise ValueError("Invalid source reference")
        cache=work/"mirrors"/repo
        git(cache,"cat-file","-e",sha+"^{commit}")
        shallow=cache/"shallow"
        roots=set(shallow.read_text().splitlines()) if shallow.exists() else set()
        if sha not in roots:
            shallow.write_text("\n".join(sorted(roots|{sha}))+"\n")
        git(cache,"update-ref","refs/heads/source-"+name,sha)
        snapshot[name]=sha
    for name,sha in index["downloads"].items():
        if not valid(Path(name)) or build.digest(delta/"dl"/name)!=sha:
            raise ValueError("Invalid download")
        target=work/"downloads"/name
        if target.resolve()!=target:
            raise ValueError("Unexpected cache link")
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            shutil.move(delta/"dl"/name,Path(tmp)/"file")
            (Path(tmp)/"file").replace(target)
    receipt=work/"transfers"/(resume.run_id()+".json")
    receipt.parent.mkdir(exist_ok=True)
    resume.save(receipt,snapshot)
    if smoke:
        assert (work/"downloads/test.txt").read_bytes()==b"OpenWrt Builder relay test\n"
        os.environ["OWRT_RELAY"]=str(receipt)
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            os.environ["OWRT_TREE"]=str(Path(tmp)/"openwrt")
            sources.export(TEST,os.environ["OWRT_TREE"],core=True)
            assert (Path(os.environ["OWRT_TREE"])/"README.md").is_file()
    message(f"本机接收 · 校验 {len(snapshot)} 个源码引用，新增 {len(index['downloads'])} 个依赖文件")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("inventory","stage","receive"))
    a=p.parse_args()
    env=os.environ
    smoke=env["OWRT_STAGE"]=="relay-test"
    work=Path(env.get("OWRT_WORK","~/owrt-build")).expanduser().resolve()
    if smoke:
        work=work/"relay-test"
    base=Path(env["RUNNER_TEMP"])
    groups=[] if smoke else plan(env["OWRT_SCOPE"],env["OWRT_PRESET"],env["OWRT_PAIRS"],env["OWRT_SPLIT"]=="true",env["OWRT_DOCKER_MODE"])
    for folder in ("mirrors","downloads"):
        (work/folder).mkdir(exist_ok=True,parents=True)
    env.update(OWRT_MIRRORS=str(work/"mirrors"),OWRT_BUILDER=str(build.ROOT),GIT_TERMINAL_PROMPT="0")
    with (work/"build.lock").open("a") as lock,tempfile.TemporaryDirectory(dir=work) as tmp:
        fcntl.flock(lock,fcntl.LOCK_EX)
        env["OWRT_RUN_CACHE"]=tmp
        if a.action=="inventory":
            if not smoke:
                build.budget.preflight(work,groups,env["OWRT_MODE"],env["OWRT_STAGE"],build.fingerprint)
            resume.save(base/"inventory.json",inventory(work,groups))
        elif a.action=="stage":
            stage(work,groups,json.loads((base/"inventory.json").read_text()),base/"delta",smoke)
        else:
            receive(work,base/"delta",smoke)


if __name__=="__main__":
    main()
