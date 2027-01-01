import csv
import json
from pathlib import Path
import unittest


DOCS = Path(__file__).resolve().parents[1] / "docs"


class OfflineReview(unittest.TestCase):
    def test_historical_size_review(self):
        html = (DOCS / "review.html").read_text(encoding="utf8")
        self.assertIn("const deviceMenus=null;", html)
        self.assertIn("const menuHosts=[];", html)
        effects = json.loads(html.split("const effects=", 1)[1].split(";\n", 1)[0])
        self.assertEqual(len(effects), 34)
        with (DOCS / "x86-size-audit.csv").open(encoding="utf-8-sig", newline="") as src:
            rows = list(csv.DictReader(src))
        self.assertEqual(len({r["包名"] for r in rows}), 1046)
        for field, count, size in [("旧 lite", 966, 1000344548), ("现 lite", 899, 962920750),
                                   ("模拟再移除组（未应用）", 41, 384028326)]:
            subset = [r for r in rows if r[field] not in ("", "0")]
            self.assertEqual((len(subset), sum(int(r["安装字节"]) for r in subset)), (count, size))
        apps = {r["包名"].removeprefix("luci-app-") for r in rows if r["本轮变化"] == "移除界面"}
        self.assertEqual(len(apps), 27)
        self.assertTrue(apps <= effects.keys())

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
