"""Embed local evidence in an ignored offline copy. Do not upload this output."""
import csv
import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def table(name):
    with (DOCS / name).open(encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src)
        next(rows)
        return {key.removeprefix("luci-app-"): values for key, *values in rows}


def generate():
    page = (DOCS / "review.html").read_text(encoding="utf8")
    usage = table("device-usage.csv")
    catalogue = json.loads(page.split("const catalogue=", 1)[1].split(";\n", 1)[0])
    if not usage.keys() <= catalogue.keys() or any(len(row) != 3 for row in usage.values()):
        raise ValueError("Refresh the plugin catalogue before importing device evidence")
    # A disabled default or installation alone does not demonstrate use.
    evidence = {name for name, row in usage.items()
                if name != "dockerman" and any(v not in {"—", "仅确认安装", ""} for v in row)}
    rules = json.loads((DOCS.parent / "profiles/targets.json").read_text(encoding="utf8"))
    missing = evidence - set(rules["base_apps"])
    missing.update(k for k in evidence if catalogue[k][2] != ["两档"] * 4)
    if missing:
        raise ValueError("Used plugins missing from lite: " + ", ".join(sorted(missing)))
    marker = "const usage=null;"
    if page.count(marker) != 1:
        raise ValueError("Expected one local data placeholder")
    data = json.dumps(usage, ensure_ascii=False).replace("<", r"\u003c")
    page = page.replace(marker, "const usage=" + data + ";")
    notes = DOCS / "device-review.json"
    if notes.exists():
        local = json.loads(notes.read_text(encoding="utf8"))
        reasons = json.dumps(local["reasons"], ensure_ascii=False).replace("<", r"\u003c")
        page = page.replace("const reasons=[];", "const reasons=" + reasons + ";")
        page = page.replace('<select id="r5docker"></select>', local["info"])
    page = page.replace("GitHub Actions　/　迁移复核", "本地复核　/　含设备记录，请勿公开")
    (DOCS / "review-local.html").write_text(page, encoding="utf8", newline="\n")


if __name__ == "__main__":
    generate()
