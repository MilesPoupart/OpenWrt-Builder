"""Permanent menu layout. Move the entire TaskPlan subtree together."""
import json
from pathlib import Path


def relocate(menu):
    src, dest = "admin/control/taskplan", "admin/system/taskplan"
    if dest in menu or src not in menu:
        raise ValueError("Review upstream TaskPlan layout")
    result = {}
    for key, node in menu.items():
        if key == "admin/control":
            continue
        if key != src and not key.startswith(src + "/"):
            raise ValueError("Unexpected TaskPlan route: " + key)
        result[dest + key[len(src):]] = node
    if not all(dest + "/" + leaf in result for leaf in ("scheduled", "startup", "log")):
        raise ValueError("TaskPlan child menu missing")
    return result


if __name__ == "__main__":
    path = Path("luci-app-taskplan/luci-app-taskplan/root/usr/share/luci/menu.d/luci-app-taskplan.json")
    path.write_text(json.dumps(relocate(json.loads(path.read_text())), indent=2) + "\n")
