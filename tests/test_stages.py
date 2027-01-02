import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import build
import stages
import resume


class PhaseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,GITHUB_RUN_ID="829",GITHUB_STEP_SUMMARY="",GITHUB_OUTPUT="")
        env.start()
        self.addCleanup(env.stop)
        self.work=Path(tmp.name).resolve()
        self.g=build.plan("custom","lite","immortal/r5c",docker="enabled")[0]
        self.group=self.work/self.g["id"]
        self.group.mkdir()
        (self.work/"out").mkdir()
        self.args=argparse.Namespace(stage="all",mode="incremental",jobs=4)
        self.commands=[]
        self.fail=True

    def prepare(self,g,tree):
        tree.mkdir()
        (tree/".config").write_text("CONFIG_TEST=y\n")
        (tree.parent/"inputs.jsonl").write_text("")
        if os.name=="nt":
            (tree/"dl").mkdir()
            (tree/"dl/cached").touch()

    def fake_make(self,tree,*cmd):
        self.commands.append(cmd)
        if self.fail and cmd[-1]=="builder-packages":
            raise RuntimeError("package failure")

    def phase(self,name):
        self.args.phase=name
        with patch.object(build,"capacity"),patch.object(build,"prepare",self.prepare), \
             patch.object(build,"run",self.fake_make),patch.object(build,"check_config"), \
             patch.object(build,"outputs",return_value=[]):
            build.execute(self.g,self.args,self.work)

    def test_restart_and_order(self):
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            self.phase("kernel")
        self.phase("prepare")
        with self.assertRaisesRegex(ValueError,"earlier phase"):
            self.phase("packages")
        self.phase("toolchain")
        self.phase("kernel")
        with self.assertRaisesRegex(RuntimeError,"package failure"):
            self.phase("packages")
        meta=json.loads(next(self.group.glob("*.pending")).read_text())
        self.assertEqual(meta["done"],["prepare","toolchain","kernel"])
        self.fail=False
        self.phase("packages")
        self.phase("imagebuilder")
        self.phase("imagebuilder")
        self.assertEqual([c[-1] for c in self.commands],["-j8","builder-toolchain",
            "builder-kernel","builder-packages","builder-packages","world","diffconfig"])
        self.assertFalse(list(self.group.glob("*.pending")))
        self.assertTrue(list(self.group.glob("*.json")))

    def test_configuration_change_stops_resume(self):
        self.phase("prepare")
        next(self.group.glob("pool-*/openwrt/.config")).write_text("CONFIG_OTHER=y\n")
        with self.assertRaisesRegex(ValueError,"configuration changed"):
            self.phase("toolchain")

    def test_upload_never_calls_make(self):
        with self.assertRaisesRegex(ValueError,"image pair"):
            self.phase("upload")
        out=resume.output(self.work,self.g["id"],"test")
        server=out/"packages-server.zip"
        server.write_bytes(b"feed")
        resume.save(out/"complete.json",dict(group=self.g,server_sha256=build.digest(server)))
        for item in self.g["images"]:
            (out/item["name"]).mkdir()
            (out/item["name"]/"installed.manifest").write_text("kernel - 6.12\n")
        with patch.object(resume,"valid",return_value=True),patch.object(build,"artifact_path") as emit:
            self.phase("upload")
            emit.assert_called_once_with(out)
            server.write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "image pair"):
                self.phase("upload")
        self.assertFalse(self.commands)

    def test_clean_ignores_old_run(self):
        self.phase("prepare")
        os.environ["GITHUB_RUN_ID"]="830"
        self.args.mode="clean"
        with patch.object(stages,"candidates",side_effect=AssertionError):
            self.phase("prepare")
        self.assertEqual(len(list(self.group.glob("pool-*"))),2)

    def test_cross_run_rejects_changed_target(self):
        for name in ("old","fresh"):
            d=self.work/name
            d.mkdir()
            (d/".config").write_text("CONFIG_TARGET_"+name+"=y\n")
        self.assertFalse(stages.compatible(self.work/"old",self.work/"fresh"))

    def test_stale_icu(self):
        config={"PACKAGE_samba4-libs":"y"}
        lib=self.work/"staging_dir/target-test/usr/lib/libicuuc.so.78"
        lib.parent.mkdir(parents=True)
        self.assertFalse(stages.stale_icu(self.work,config))
        lib.touch()
        self.assertTrue(stages.stale_icu(self.work,config))
        self.assertFalse(stages.stale_icu(self.work,dict(config,PACKAGE_icu="m")))
        self.assertFalse(stages.stale_icu(self.work,{}))

    def test_icu_residue_after_feed_change_uses_fresh_pool(self):
        self.phase("prepare")
        pending = next(self.group.glob("*.pending"))
        meta = json.loads(pending.read_text())
        old = Path(meta["path"])
        meta["hashes"] = {}
        ref = pending.with_suffix(".json")
        resume.save(ref, meta)
        pending.unlink()
        os.environ["GITHUB_RUN_ID"] = "830"
        def refreshed(g, tree, path):
            path.replace(pending)
            (tree/".config").write_text("CONFIG_PACKAGE_samba4-libs=y\n")
            lib = tree/"staging_dir/target-test/usr/lib/libicuuc.so"
            lib.parent.mkdir(parents=True)
            lib.touch()
        with patch.object(build.sources, "unchanged", return_value=False), \
             patch.object(build, "refresh", side_effect=refreshed):
            self.phase("prepare")
        self.assertNotEqual(json.loads(pending.read_text())["path"], str(old))
        self.assertTrue(old.exists())

    def test_make_contract(self):
        f=self.work/"Makefile"
        f.write_text("world:\n")
        with self.assertRaises(ValueError):
            stages.install_goals(self.work)
        f.write_text(" ".join("$("+k+"/stamp-compile)" for k in ("tools","toolchain","target","package")))
        stages.install_goals(self.work)
        for phase,name in stages.GOALS.items():
            self.assertIn(f"builder-{phase}: $({name}/stamp-compile)",f.read_text())

    @unittest.skipUnless(sys.platform=="linux","Linux build pools")
    def test_previous_run_adopted_only_after_refresh(self):
        self.phase("prepare")
        earlier=next(self.group.glob("*.pending"))
        meta=json.loads(earlier.read_text())
        tree=Path(meta["path"])
        (tree/"build_dir").mkdir()
        (tree/"staging_dir").mkdir()
        old=self.group/"legacy.pending"
        meta.update(key="legacy",done=["prepare","toolchain"])
        resume.save(old,meta)
        earlier.unlink()
        os.environ["GITHUB_RUN_ID"]="830"
        with patch.object(stages,"compatible",return_value=True),patch.object(build,"refresh") as refresh:
            self.phase("prepare")
            refresh.assert_called_once_with(self.g,tree,old)
        self.assertFalse(old.exists())
        adopted=json.loads(earlier.read_text())
        self.assertEqual(adopted["path"],str(tree))
        self.assertEqual(adopted["run"],"830")
        self.assertEqual(adopted["done"],["prepare"])
        self.assertEqual(len(self.commands),2)

    def test_reject_checkpoint_outside_group(self):
        resume.save(self.group/"outside.pending",dict(key="outside",run="123",path="/tmp/openwrt"))
        self.assertFalse(list(stages.candidates(self.group)))
