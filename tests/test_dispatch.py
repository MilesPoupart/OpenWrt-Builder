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
        self.form.update(lede="R2S", split=False)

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

    def test_single_workflow_and_rerun(self):
        paths = list((HERE/"workflows").glob("*.y*ml"))
        self.assertEqual([p.name for p in paths], ["build.yml"])
        yaml = paths[0].read_text(encoding="utf8")
        jobs = yaml.split("  publish:\n")
        self.assertEqual(len(jobs), 2)
        self.assertNotIn("contents: write", jobs[0])
        self.assertIn("github.run_attempt != '1' && 'main' || github.sha", jobs[1])
        self.assertIn("needs.upload.result == 'success'", jobs[1])
        self.assertIn("firmware-*-$"+"{{ github.run_id }}", jobs[1])
        for step in ("prepare","toolchain","kernel","packages","imagebuilder","firmware","upload"):
            self.assertIn("\n  "+step+":\n", yaml)

    def test_devices_and_plan_roundtrip(self):
        from plan import plan
        from unittest.mock import patch
        seen = set()
        for lede in CHOICES["lede"]:
            for immortal in CHOICES["immortal"]:
                form = dict(self.form, lede=lede, immortal=immortal)
                if lede == immortal == "不编译":
                    with self.assertRaisesRegex(ValueError, "至少"):
                        resolve(form)
                    continue
                for split in (False,True):
                    env, groups = resolve(dict(form, split=split))
                    seen.add(env["PAIRS"])
                    with patch.dict("os.environ", {"OWRT_"+k:v for k,v in env.items()}):
                        self.assertEqual(plan("custom", env["PRESET"], env["PAIRS"],
                                              env["SPLIT"]=="true", env["DOCKER_MODE"]), groups)
                    self.assertEqual(len(set(group_label(g) for g in groups)),len(groups))
        self.assertEqual(len(seen),63)

    def test_defaults_and_variants(self):
        env, groups = resolve(self.form)
        self.assertEqual(env["STAGE"], "plan")
        self.assertEqual(groups[0]["images"][0]["name"],"lede-r2s-lite")
        from plan import DATA
        text = summary(self.form,env,groups)
        for key in ("luci","packages"):
            self.assertIn(DATA["distros"]["lede"][key],text)
            self.assertNotIn(DATA["distros"]["immortal"][key],text)
        form = dict(self.form, immortal="R5C + P2")
        self.assertEqual([i["name"] for g in resolve(form)[1] for i in g["images"]],
                         ["lede-r2s-lite","immortal-r5c-full-docker","immortal-x86-full-docker"])
        form.update(immortal="R2S + R5C + P2", lede="R2S + R5C + P2",
                    preset="Lite + Full",docker="两版都要")
        for split,count in [(False,4),(True,6)]:
            env,groups = resolve(dict(form,split=split))
            self.assertEqual(len(groups),count)
            self.assertIn("48 份计划镜像", summary(form,env,groups))

    def test_independent_pool_can_repackage_a_single_device(self):
        form = dict(self.form, split=True, lede="R2S + R5C + P2")
        _, groups = resolve(form)
        for group, device in zip(groups, ("R2S","R5C","P2")):
            single = dict(form, task="用已有包池打包", lede=device)
            self.assertEqual(resolve(single)[1], [group])

    def test_task_output_combinations(self):
        for task,(stage,mode) in CHOICES["task"].items():
            for output,(startup,public) in CHOICES["output"].items():
                form = dict(self.form,task=task,output=output,lede="不编译",
                            immortal="R5C",preset="Lite",docker="带 Docker")
                env,groups = resolve(form)
                images = stage in ("all","image")
                self.assertEqual((env["STAGE"],env["MODE"]),(stage,mode))
                self.assertEqual(env["PUBLISH"]=="true",images and public)
                self.assertEqual(env["FETCH_MODE"]=="hosted",stage in ("all","pool"))
                grow = startup.endswith("grow") and (images or stage=="plan")
                self.assertEqual(groups[0]["images"][0]["name"],
                                 "immortal-r5c-lite-docker"+("-autogrow" if grow else ""))
                if grow:
                    self.assertEqual(env["PUBLISH"],"false")
                if stage == "image":
                    self.assertEqual(mode,"incremental")

    def test_independent_core_selection(self):
        from build import fingerprint
        form = dict(self.form,immortal="R5C")
        other = dict(form,lede_source="MilesPoupart/lede",immortal_source="immortalwrt/immortalwrt")
        env,groups = resolve(other)
        for old,new in zip(resolve(form)[1],groups):
            self.assertNotEqual(fingerprint(old),fingerprint(new))
            self.assertIn(new["core"].split("@")[0],summary(other,env,groups))
        self.assertEqual(resolve(self.form)[1],resolve(dict(self.form,
                         immortal_source="immortalwrt/immortalwrt"))[1])
        for field in CHOICES:
            with self.assertRaises(ValueError):
                resolve({**form,field:"unknown"})
