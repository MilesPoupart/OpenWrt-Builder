"""Translate the form once. Relay, compilation and release use the same selection."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build import fingerprint
from plan import CORE_CHOICES, DATA, plan

DEVICES = {"R2S": "r2s", "R5C": "r5c", "P2": "x86"}
TARGETS = {"不编译": ()}
for mask in (1, 2, 4, 3, 5, 6, 7):
    names = [name for bit, name in enumerate(DEVICES) if mask & (1 << bit)]
    TARGETS[" + ".join(names)] = tuple(DEVICES[n] for n in names)

CHOICES = {
    "task": {
        "只预览计划": ("plan", "incremental"),
        "增量编译固件": ("all", "incremental"),
        "从头编译固件": ("all", "clean"),
        "用已有包池打包": ("image", "incremental"),
        "只检查配置和依赖": ("verify", "incremental"),
        "只编译包池（增量）": ("pool", "incremental"),
        "只编译包池（从头）": ("pool", "clean"),
    },
    **{d + "_source": {k.split("@")[0]: k for k in items} for d, items in CORE_CHOICES.items()},
    "lede": TARGETS, "immortal": TARGETS,
    "preset": {"按设备默认": "published", "Lite": "lite", "Full": "full", "Lite + Full": "variants"},
    "docker": {"按设备默认": "auto", "不带 Docker": "disabled", "带 Docker": "enabled", "两版都要": "both"},
    "output": {
        "通用 · 发布 Release": ("standard", True),
        "通用 · 仅存 Actions": ("standard", False),
        "增强 OpenClash · 发布 Release": ("enhanced", True),
        "增强 OpenClash · 仅存 Actions": ("enhanced", False),
        "通用 + 首启扩容 · 仅存 Actions": ("standard-grow", False),
        "增强 OpenClash + 首启扩容 · 仅存 Actions": ("enhanced-grow", False),
    },
    "fetch_mode": {"自动选择中转": "auto", "GitHub Artifact 中转": "artifact",
                   "Docker Hub 中转": "docker", "编译机直连": "local"},
}


def resolve(form):
    if type(form.get("split")) is not bool:
        raise ValueError("请选择是否分开编译。")
    try:
        values = {key: choices[form[key]] for key, choices in CHOICES.items()}
    except KeyError:
        raise ValueError("选项已更新，请刷新 Run workflow 后重新选择。") from None
    stage, mode = values["task"]
    pairs = ",".join(d+"/"+device for d in CORE_CHOICES for device in values[d])
    if not pairs:
        raise ValueError("请在 LEDE 或 ImmortalWrt 下至少选一台设备。")
    cores = {d: values[d+"_source"] for d in CORE_CHOICES}
    split = form["split"]
    groups = plan("custom", values["preset"], pairs, split, values["docker"], cores)
    startup, publish = values["output"] if stage in ("all","image","plan") else ("standard",False)
    if startup.endswith("grow"):
        for group in groups:
            for item in group["images"]:
                item["name"] += "-autogrow"
    route = values["fetch_mode"] if stage in ("all","pool") else "local"
    env = dict(STAGE=stage, MODE=mode, STARTUP=startup, ROUTE=route,
               PUBLISH=str(publish and stage in ("all","image")).lower(),
               FETCH_MODE="local" if route == "local" else "hosted",
               PAIRS=pairs, PRESET=values["preset"], DOCKER_MODE=values["docker"],
               SPLIT=str(split).lower())
    env.update({d.upper()+"_SOURCE": key for d, key in cores.items()})
    return env, groups


def group_label(group):
    source = "LEDE" if group["distro"] == "lede" else "ImmortalWrt"
    devices = "、".join("畅网 P2" if d == "x86" else d.upper() for d in group["devices"])
    return f"{source} · {devices}"


def summary(form, env, groups):
    stage = env["STAGE"]
    count = sum(len(g["images"]) for g in groups)
    lines = ["## " + form["task"], ""]
    if stage == "plan":
        lines.append(f"仅预览 · {count} 个组合，共 {2*count} 份计划镜像。")
        lines.append(f"\n计划设置 · {form['output']}（本次不生成或发布固件）")
    elif stage == "verify":
        lines.append("检查所选组合的配置和依赖，报告保存在 Actions。")
    elif stage == "pool":
        lines.append("只生成包池和 ImageBuilder，保存在编译机。")
    else:
        lines.append(f"{form['output']} · {2*count} 份镜像，含 ext4 和 SquashFS。")
    if stage in ("all","pool"):
        lines.append(f"\n下载方式 · {form['fetch_mode']}")
    lines += ["", "| 编译组 | 主源码 | 设备 | 插件 | Docker |", "| --- | --- | --- | --- | --- |"]
    for g in groups:
        repo, _, branch = g["core"].partition("@")
        link = "https://github.com/" + repo + ("/tree/" + branch if branch else "")
        source = f"[{repo}]({link}) · {branch or '默认分支'}"
        for image in g["images"]:
            device = "畅网 P2" if image["device"] == "x86" else image["device"].upper()
            docker = "带" if image["docker"] else "不带"
            lines.append(f'| {g["id"]} | {source} | {device} | {image["version"].title()} | {docker} |')
    for distro in dict.fromkeys(g["distro"] for g in groups):
        feeds = DATA["distros"][distro]
        label = "LEDE" if distro == "lede" else "ImmortalWrt"
        lines += ["", f"{label} 主源 · LuCI `{feeds['luci']}` · packages `{feeds['packages']}`"]
    return "\n".join(lines)


def main():
    form = json.loads(os.environ["OWRT_DISPATCH"])
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as out:
        try:
            env, groups = resolve(form)
        except ValueError as exc:
            print("## 请调整运行选项\n\n" + str(exc), file=out)
            raise SystemExit(str(exc))
        report = summary(form, env, groups)
        print(report)
        print(report, file=out)
    matrix = {"include": [{"group": g["id"], "label": group_label(g), "core": g["core"], "images": [i["name"] for i in g["images"]],
                           "key": fingerprint(g), "attachments": True} for g in groups]}
    Path("plan.json").write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
        print("matrix=" + json.dumps(matrix), file=out)
        for key, value in env.items():
            print(f"{key}={value}", file=out)


if __name__ == "__main__":
    main()
