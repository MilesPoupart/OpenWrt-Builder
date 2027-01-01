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
                os.environ.update(MIRRORS=str(host/"mirrors"),RUN_CACHE=tempfile.mkdtemp(dir=root))
                os.environ.pop("OWRT_RELAY",None)
                with patch.object(sources,"remote",return_value=(repo.as_uri(),"HEAD")):
                    relay.stage(host,[],have,delta,True)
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
                    os.environ.update(MIRRORS=str(local/"mirrors"),RUN_CACHE=tempfile.mkdtemp(dir=root))
                    relay.receive(local,delta,True)
                    cache,sha=sources.fetch(relay.TEST)
                    self.assertEqual(relay.git(cache,"show",sha+":README.md"),"3" if i==3 else "1")
