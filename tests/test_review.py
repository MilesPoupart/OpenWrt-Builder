import csv
import json
from pathlib import Path
import unittest


DOCS = Path(__file__).resolve().parents[1] / "docs"


class OfflineReview(unittest.TestCase):
    def test_review_coverage(self):
        html = (DOCS / "review.html").read_text(encoding="utf8")

        def data(name):
            return json.loads(html.split("const " + name + "=", 1)[1].split(";\n", 1)[0])

        apps = data("catalogue")
        tiers = {"lite + full": "两档", "full": "full", "-": "—", "Docker": "Docker"}
        with (DOCS / "plugin-apps.csv").open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            expected = {key.removeprefix("luci-app-"): [tiers[t] for t in cells]
                        for key, *cells in reader}
        for delta in data("changes"):
            for key in delta["extra_apps"] + delta["missing_apps"]:
                expected.setdefault(key.removeprefix("luci-app-"), ["—"] * 4)
        self.assertEqual({k: v[2] for k, v in apps.items()}, expected)
        self.assertTrue(all(category and desc for category, desc, _ in apps.values()))
        self.assertIn(f"查看 {len(apps)} 项插件", html)
        rules = json.loads((DOCS.parent / "profiles/targets.json").read_text(encoding="utf8"))
        for app in rules["base_apps"]:
            self.assertEqual(apps[app][2], ["两档"] * 4, app)
        moved = data("moved")
        self.assertEqual(len(moved),35)
        for app, (reason, *before) in moved.items():
            self.assertTrue(reason and any(before))
            self.assertEqual(len(before),4)
            if app != "oui":
                self.assertNotIn("两档", apps[app][2])
                self.assertIn("full", apps[app][2])
        self.assertEqual(apps["oui"][2], ["两档","—","两档","—"])
        self.assertIsNone(data("usage"))
        self.assertEqual(data("reasons"), [])
        self.assertNotIn("配置+进程", html)
        self.assertNotIn("采集时没有容器", html)
