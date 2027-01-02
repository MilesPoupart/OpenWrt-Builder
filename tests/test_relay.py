import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
if sys.platform=="linux":
    import relay
    import sources


@unittest.skipUnless(sys.platform=="linux","Uses the Linux build toolchain")
class Relay(unittest.TestCase):
    def test_hash_and_name_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            (tree/"include").mkdir()
            (tree/"include/download.mk").write_text(
                "define Download\n  $(DL_DIR)/$(FILE):\n\t@echo miss\nendef\n")
            relay.mark_cached(tree,{"file":"a"*64})
            (tree/"Makefile").write_text("DL_DIR:=dl\ninclude include/download.mk\n$(eval $(call Download,sample))\n")
            for name,h,hit in [("file","a",True),("file","b",False),("other","a",False)]:
                result=subprocess.check_output(["make","FILE="+name,"HASH="+h*64],cwd=tree,text=True)
                self.assertEqual("miss" not in result,hit)

    def test_bootstrap_needs_real_archive_before_cache_hits(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree=Path(tmp)
            (tree/"include").mkdir()
            (tree/"dl").mkdir()
            (tree/"include/download.mk").write_text(
                "define Download\n  $(DL_DIR)/$(FILE):\n\t@touch $$@\nendef\n")
            (tree/"Makefile").write_text("""
DL_DIR:=dl
HASH:="""+"a"*64+"""
include include/download.mk
$(foreach FILE,host cached missing,$(eval $(call Download)))
DOWNLOAD_DIRS = bulk
download: ready
\t@$(foreach dir,$(DOWNLOAD_DIRS),$(MAKE) $(dir);)
ready: dl/host
\t@test -f dl/host && touch ready
bulk: dl/cached dl/missing
""")
            relay.prefetch(tree, {"host":"a"*64, "cached":"a"*64})
            self.assertEqual({p.name for p in (tree/"dl").iterdir()}, {"host","missing"})

    def test_bootstrap_failure_stops_before_network_retry(self):
        with patch.object(relay.build,"run",side_effect=subprocess.CalledProcessError(2,"make")) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                relay.prefetch(Path("."), {})
            run.assert_called_once()

    def test_changed_commit_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,GITHUB_RUN_ID="50"):
            os.environ.pop("GITHUB_OUTPUT",None)
            os.environ.pop("GITHUB_STEP_SUMMARY",None)
            root=Path(tmp)
            repo=root/"repo"
            repo.mkdir()
            def git(*args):
                subprocess.run(["git",*args],cwd=repo,check=True)
            git("init","-q")
            host=root/"host"
            local=root/"local"
            for p in (host,local):
                (p/"mirrors").mkdir(parents=True)
                (p/"downloads").mkdir()
            for i in (1,2,3):
                if i!=2:
                    (repo/"README.md").write_text(str(i))
                    git("add",".")
                    git("-c","user.name=test","-c","user.email=test@example.org","commit","-qm","update")
                delta=root/str(i)
                have=relay.inventory(local,[])
                os.environ.update(OWRT_MIRRORS=str(host/"mirrors"),OWRT_RUN_CACHE=tempfile.mkdtemp(dir=root))
                os.environ.pop("OWRT_RELAY",None)
                with patch.object(sources,"remote",return_value=(repo.as_uri(),"HEAD")):
                    have["pools"]["test"]=[["test/repo",None,"unused"]]
                    if i == 1:
                        (host/"downloads/test.txt").write_text("fixture")
                    with patch.object(sources,"unchanged",return_value=True):
                        relay.stage(host,[{"id":"test"}],have,delta)
                    self.assertEqual(len(list(delta.glob("*.pack"))),int(i!=2))
                    if i==1:
                        f=delta/"dl/test.txt"
                        content=f.read_bytes()
                        f.write_bytes(b"corrupt")
                        with self.assertRaises(ValueError):
                            relay.receive(local,delta)
                        f.write_bytes(content)
                    else:
                        self.assertFalse((delta/"dl").exists())
                    os.environ.update(OWRT_MIRRORS=str(local/"mirrors"),OWRT_RUN_CACHE=tempfile.mkdtemp(dir=root))
                    relay.receive(local,delta)
                    os.environ["OWRT_RELAY"]=str(local/"transfers/50.json")
                    cache,sha=sources.fetch("test/repo")
                    self.assertEqual(relay.git(cache,"show",sha+":README.md"),"3" if i==3 else "1")
