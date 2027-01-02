from pathlib import Path
import os
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import build
from build_env import upstream_env


class BuildEnv(unittest.TestCase):
    def test_workflow_env_names(self):
        for path in (build.ROOT/".github/workflows").glob("*.yml"):
            indent = None
            for line in path.read_text(encoding="utf8").splitlines():
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                level = len(line) - len(line.lstrip())
                if line.lstrip().startswith("env:"):
                    indent = level
                elif indent is not None and level <= indent:
                    indent = None
                elif indent is not None:
                    key = line.split(":")[0].strip()
                    self.assertTrue(key.startswith("OWRT_") or key in {"PYTHONDONTWRITEBYTECODE", "GH_TOKEN"},
                                    (path, key))

    def test_environment_isolation(self):
        with patch.dict(os.environ, GROUP="lede-rockchip", BOARD="rockchip", MODE="clean",
                        OWRT_GROUP="lede-rockchip", OWRT_NEW_KEY="future", https_proxy="test"):
            env = upstream_env(LC_ALL="C")
            self.assertFalse({"GROUP", "BOARD", "MODE"}.intersection(env))
            self.assertFalse(any(name.startswith("OWRT_") for name in env))
            self.assertEqual((env["LC_ALL"], env["https_proxy"]), ("C", "test"))
            self.assertEqual(os.environ["OWRT_GROUP"], "lede-rockchip")

    @unittest.skipUnless(sys.platform == "linux", "GNU Make")
    def test_lvm_install_group(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, GROUP="lede-rockchip",
                                                             OWRT_GROUP="lede-rockchip"):
            tree = Path(tmp)
            (tree/"Makefile").write_text(
                "all:\n\t@test -z \"$$GROUP$$OWRT_GROUP\"\n\t@install -m 644 Makefile installed\n")
            build.run(tree, "make", capture=True)
            self.assertTrue((tree/"installed").exists())
            watch = build.budget.Watch(tree)
            with patch.object(watch, "sample"):
                watch.run(tree, ["make"])

    def test_phase_inputs(self):
        base = build.ROOT/".github"
        workflow = (base/"workflows/build.yml").read_text(encoding="utf8")
        env = workflow.split("env: &build_env",1)[1].split("    if:",1)[0]
        step = workflow.split("- &run",1)[1].split("run: bash",1)[0]
        exported = set(re.findall(r"(?m)^ +(OWRT_\w+):", env+step))
        used = set(re.findall(r"\$(OWRT_\w+)", (base/"phase.sh").read_text()))
        self.assertEqual(exported, used | {"OWRT_STARTUP", "OWRT_FETCH_MODE",
                                           "OWRT_LEDE_SOURCE", "OWRT_IMMORTAL_SOURCE"})
        self.assertIn("OWRT_GROUP: ${{ matrix.group }}", workflow)
