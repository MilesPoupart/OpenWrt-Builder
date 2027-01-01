"""Disk pressure checks must be reproducible without a real OpenWrt build."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import disk_budget as budget
from plan import plan


class DiskBudget(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.g = plan("custom","lite","immortal/r5c",docker="enabled")[0]
        quiet = patch.dict(os.environ, GITHUB_STEP_SUMMARY="")
        quiet.start()
        self.addCleanup(quiet.stop)

    def test_profile_and_stages(self):
        self.assertEqual(budget.estimate(self.work,self.g,"all")[0],92)
        self.assertEqual(budget.estimate(self.work,self.g,"all",True)[0],31)
        self.assertEqual(budget.estimate(self.work,self.g,"image")[0],15)
        full = plan("custom","full","immortal/x86",docker="enabled")[0]
        self.assertEqual(budget.estimate(self.work,full,"all")[0],96)
        variants = plan("custom","variants","immortal/r2s,immortal/r5c",docker="both")[0]
        self.assertGreater(budget.estimate(self.work,variants,"all")[0],
                           budget.estimate(self.work,variants,"pool")[0])

    def test_history_uses_recent_successful_profiles(self):
        for n in [110,70,68,72]:
            budget.remember(self.work,self.g,n)
        self.assertEqual(budget.estimate(self.work,self.g,"pool")[0],90)
        other = plan("custom","lite","lede/r5c",docker="enabled")[0]
        self.assertEqual(budget.estimate(self.work,other,"pool")[0],92)
        budget.history(self.work,self.g).write_text("broken")
        self.assertEqual(budget.estimate(self.work,self.g,"pool")[0],92)

    def test_peak_excludes_host_only_writes(self):
        watch = budget.Watch(self.work)
        with patch.object(budget,"available",side_effect=[{"Linux":920,"host":180},{"Linux":840,"host":65}]), \
                patch.object(subprocess,"check_output", return_value=str(77*budget.GIB)+" pool"):
            watch.sample()
            watch.record(self.g,self.work/"tree")
        self.assertEqual(budget.pool(self.work,self.g)[0],88)

    def test_preflight(self):
        with patch.object(budget,"check") as check:
            def run(groups,mode="incremental"):
                budget.preflight(self.work,groups,mode,"all",lambda g:"key")
                return check.call_args.args[1]
            self.assertEqual(run([self.g]),96)
            (self.work/"downloads").mkdir()
            (self.work/"downloads/cache").touch()
            self.assertEqual(run([self.g]),92)
            other = plan("custom","full","immortal/x86",docker="enabled")[0]
            self.assertEqual(run([self.g,other]),178)
            ref = self.work/self.g["id"]/"key.json"
            ref.parent.mkdir()
            ref.touch()
            self.assertEqual(run([self.g]),31)
            self.assertEqual(run([self.g],"clean"),92)

    def test_host_limit_and_guard(self):
        with patch.object(budget,"available",return_value={"Linux":920,"host":97.7}):
            budget.check(self.work,92)
            with self.assertRaises(SystemExit):
                budget.check(self.work,110)
        if os.name != "posix":
            return
        child = Mock()
        child.wait.side_effect = [subprocess.TimeoutExpired("make",10),0]
        child.poll.return_value = None
        child.pid = 12345
        with patch.object(budget,"available",side_effect=[{"Linux":100,"host":91},{"Linux":99,"host":9}]), \
                patch("subprocess.Popen") as command, patch("os.killpg") as kill:
            command.return_value.__enter__.return_value = child
            with self.assertRaises(SystemExit):
                budget.Watch(self.work).run(self.work,["make","world"])
            self.assertTrue(command.call_args.kwargs["start_new_session"])
            kill.assert_called_once_with(child.pid,budget.signal.SIGTERM)
