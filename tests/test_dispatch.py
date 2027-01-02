import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parents[1] / ".github"
sys.path.insert(0, str(HERE))
from dispatch import CHOICES, group_label, resolve, summary


class DispatchTest(unittest.TestCase):
    def setUp(self):
        self.form = {k: next(iter(v)) for k, v in CHOICES.items()}
        self.form.update(custom="", split=False, publish=True)

    def test_form_matches_workflow(self):
        workflow = (HERE / "workflows/build.yml").read_text(encoding="utf8")
        for key, choices in CHOICES.items():
            field = workflow.split(f"      {key}:\n")[1].split("        options: ")[1]
            self.assertEqual(json.loads(field.splitlines()[0]), list(choices))
            self.assertEqual(json.loads(field.split("        default: ")[1].splitlines()[0]), self.form[key])

    def test_unit_tests_cannot_publish_job_results(self):
        workflow = (HERE / "workflows/build.yml").read_text(encoding="utf8")
        command, = (line.strip() for line in workflow.splitlines() if "unittest discover" in line)
        self.assertIn("env -u GITHUB_STEP_SUMMARY -u GITHUB_OUTPUT python3", command)

    def test_defaults_and_single_devices(self):
        env, groups = resolve(self.form)
        self.assertEqual(env["STAGE"], "plan")
        self.assertEqual([i["name"] for g in groups for i in g["images"]],
                         ["lede-r2s-lite", "immortal-r5c-full-docker", "immortal-x86-full-docker"])
        self.assertIn("是（本次不生效）", summary(self.form, env, groups))
        for label, scope in CHOICES["scope"].items():
            if "/" in scope:
                env, groups = resolve(dict(self.form, scope=label))
                self.assertEqual((env["SCOPE"], env["PAIRS"]), ("custom", scope))
                self.assertEqual(len(groups[0]["images"]), 1)

    def test_r5c_and_matrix(self):
        self.form.update(stage="编译并生成固件", scope="R5C · ImmortalWrt", preset="Lite 精简版",
                         docker="带 Docker", publish=False)
        env, groups = resolve(self.form)
        self.assertEqual(groups[0]["images"][0]["name"], "immortal-r5c-lite-docker")
        self.assertEqual(group_label(groups[0]), "ImmortalWrt · R5C")
        self.assertIn("只存入 Actions", summary(self.form, env, groups))
        self.form.update(scope="三台都编译两套源码", preset="Lite 和 Full 都要", docker="带和不带都要")
        for split, count in [(False, 4), (True, 6)]:
            self.form.update(split=split)
            env, groups = resolve(self.form)
            self.assertEqual(len(groups), count)
            self.assertEqual(len({group_label(g) for g in groups}), count)
            self.assertIn("48 个计划镜像", summary(self.form, env, groups))

    def test_independent_core_selection(self):
        from build import fingerprint
        from plan import plan
        from unittest.mock import patch
        base = resolve(self.form)[1]
        other = dict(self.form, lede_source="MilesPoupart/lede",
                     immortal_source="immortalwrt/immortalwrt")
        env, groups = resolve(other)
        with patch.dict("os.environ", {"OWRT_"+k:v for k,v in env.items()}):
            self.assertEqual(plan(), groups)
        for old, new in zip(base, groups):
            self.assertNotEqual(fingerprint(old), fingerprint(new))
            self.assertIn(new["core"].split("@")[0], summary(other, env, groups))
        single = dict(other, scope="R2S · LEDE")
        self.assertEqual(resolve(single)[1], resolve(dict(single,
                         immortal_source="MilesPoupart/immortalwrt"))[1])
        with self.assertRaises(ValueError):
            resolve(dict(single, lede_source="user/other"))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            resolve(dict(self.form, stage="用已有软件包重新打包", mode="从头编译，保留旧目录"))
        with self.assertRaises(ValueError):
            resolve(dict(self.form, custom="lede/r2s"))
        self.form.update(scope="自定义组合")
        for pairs in ["", "lede/r2s,lede/r2s", "lede/r2s\nMODE=clean"]:
            with self.assertRaises(ValueError):
                resolve(dict(self.form, custom=pairs))
        env, _ = resolve(dict(self.form, custom="lede/r2s， immortal/x86"))
        self.assertEqual(env["PAIRS"], "lede/r2s,immortal/x86")
