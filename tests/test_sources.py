import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import sources
import build


class Tracking(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux", "Linux runner")
    def test_live_branch(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ):
            root = Path(tmp)
            repo = root/"repo"
            repo.mkdir()
            def git(*cmd):
                subprocess.run(["git", *cmd], cwd=repo, check=True)
            def commit(file):
                (repo/file).write_text(file)
                git("add", ".")
                git("-c","user.name=test","-c","user.email=test@example.org","commit","-qm",file)
            def next_run():
                os.environ["OWRT_RUN_CACHE"] = tempfile.mkdtemp(dir=root)
            os.environ["OWRT_MIRRORS"] = tmp
            git("init", "-q")
            (repo/"pkg").mkdir()
            commit("pkg/first")
            with patch.object(sources,"remote",return_value=(repo.as_uri(),"HEAD")):
                next_run()
                inputs = [["user/repo","pkg",sources.revision("user/repo","pkg")]]
                commit("README")
                next_run()
                self.assertTrue(sources.unchanged(inputs))
                commit("pkg/next")
                self.assertTrue(sources.unchanged(inputs))
                next_run()
                self.assertFalse(sources.unchanged(inputs))

    def test_pool_reuse(self):
        g = build.plan("primary")[0]
        args = build.argparse.Namespace(stage="pool",mode="incremental")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ):
            work = Path(tmp).resolve()
            tree = work/g["id"]/"pool-test/openwrt"
            tree.mkdir(parents=True)
            key = build.fingerprint(g)
            ref = tree.parent.parent/(key+".json")
            ref.write_text(json.dumps(dict(path=str(tree),key=key,hashes={},inputs=[1])))
            with patch.object(build,"check_config"), patch.object(build,"run") as run, \
                    patch.object(sources,"unchanged",return_value=True) as check:
                build.execute(g,args,work)
                check.assert_called_once_with([1])
                run.assert_not_called()

    def test_rollback_needs_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)/"rollback.json"
            entry = dict(commit="1"*40,reason="",remove_when="fixed")
            with patch.object(sources,"ROLLBACK",cfg):
                cfg.write_text(json.dumps({"git":{"user/repo":entry}}))
                with self.assertRaises(ValueError):
                    sources.remote("user/repo")
                entry["reason"]="regression"
                cfg.write_text(json.dumps({"git":{"user/repo":entry}}))
                self.assertEqual(sources.remote("user/repo")[1],entry["commit"])
                self.assertEqual(sources.remote("user/other")[1],"HEAD")
