"""Translate the Actions form once for planning, downloads and builds."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build import fingerprint
from plan import CORE_CHOICES, plan

CHOICES = {
    "stage": {
        "只预览计划": "plan",
        "编译并生成固件": "all",
        "用已有软件包重新打包": "image",
        "只检查配置和依赖": "verify",
        "只编译软件包和打包工具": "pool",
        "只测试下载中转": "relay-test",
    },
    "scope": {
        "三台常用组合": "primary",
        "R2S · LEDE": "lede/r2s",
        "R5C · ImmortalWrt": "immortal/r5c",
        "畅网 P2 · ImmortalWrt": "immortal/x86",
        "R2S · ImmortalWrt": "immortal/r2s",
        "R5C · LEDE": "lede/r5c",
        "畅网 P2 · LEDE": "lede/x86",
        "三台都用 LEDE": "lede-all",
        "三台都用 ImmortalWrt": "immortal-all",
        "R2S 对比两套源码": "r2s-compare",
        "三台都编译两套源码": "all",
        "自定义组合": "custom",
    },
    **{d + "_source": {key.split("@")[0]: key for key in options}
       for d, options in CORE_CHOICES.items()},
    "preset": {
        "按设备默认": "published",
        "Lite 精简版": "lite",
        "Full 完整版": "full",
        "Lite 和 Full 都要": "variants",
    },
    "docker": {
        "按设备默认": "auto",
        "带 Docker": "enabled",
        "不带 Docker": "disabled",
        "带和不带都要": "both",
    },
    "mode": {
        "增量编译": "incremental",
        "从头编译，保留旧目录": "clean",
    },
    "startup": {
        "通用": "standard",
        "增强 OpenClash": "enhanced",
        "通用 + 首启扩容": "standard-grow",
        "增强 OpenClash + 首启扩容": "enhanced-grow",
    },
    "fetch_mode": {
        "自动选择中转": "auto",
        "GitHub Artifact 中转": "artifact",
        "Docker Hub 中转": "docker",
        "编译机直连": "local",
    },
}


def resolve(form):
    try:
        values = {k: choices[form[k]] for k, choices in CHOICES.items()}
    except KeyError:
        raise ValueError("选项已更新，请刷新 Run workflow 后重新选择。") from None
    scope = values["scope"]
    pairs = form.get("custom", "").strip().replace("，", ",")
    if scope != "custom" and pairs:
        raise ValueError("请清空最后一栏，或把设备和源码改为「自定义组合」。")
    if "/" in scope:
        pairs, scope = scope, "custom"
    if values["stage"] == "image" and values["mode"] == "clean":
        raise ValueError("重新打包需要已有软件包，请选「增量编译」。要从头编译，请选「编译并生成固件」。")
    try:
        cores = {d: values[d + "_source"] for d in CORE_CHOICES}
        groups = plan(scope, values["preset"], pairs, form["split"], values["docker"], cores)
    except ValueError:
        raise ValueError("自定义组合请填写不重复的源码/设备，例如 lede/r2s,immortal/x86。") from None
    startup = values["startup"]
    if startup.endswith("grow"):
        if form["publish"] and values["stage"] in ("all","image"):
            raise ValueError("首启扩容仅供自用，请取消发布并确认目标盘尾没有待恢复的数据。")
        for group in groups:
            for item in group["images"]:
                item["name"] += "-autogrow"
    route = values["fetch_mode"]
    if values["stage"] == "relay-test" and route == "local":
        raise ValueError("测试中转时请选择自动、GitHub Artifact 或 Docker Hub 中转。")
    env = dict(STARTUP=startup, STAGE=values["stage"], MODE=values["mode"], ROUTE=route,
               FETCH_MODE="local" if route == "local" else "hosted",
               SCOPE=scope, PAIRS=",".join(p.strip() for p in pairs.split(",")),
               PRESET=values["preset"], DOCKER_MODE=values["docker"], SPLIT=str(form["split"]).lower())
    env.update({d.upper()+"_SOURCE": key for d, key in cores.items()})
    return env, groups


def summary(form, env, groups):
    stage = env["STAGE"]
    compiling = stage in ("all", "pool")
    imaging = stage in ("all", "image")
    smoke = stage == "relay-test"
    result = {
        "plan": "只预览，不编译、不发布。可从 Artifacts 下载 plan.json。",
        "verify": "检查配置和依赖，结果见 Artifacts。本次不生成固件。",
        "pool": "软件包和打包工具留在编译机，本次不生成固件。",
        "relay-test": "只用测试文件检查传输，不编译、不发布。",
        "image": "复用已有软件包，不更新源码。",
        "all": "更新源码，编译软件包并生成固件。",
    }[stage]
    if imaging:
        result += "全部成功后更新当天的 Release。" if form["publish"] else "只存入 Actions，保留 7 天。"
    lines = ["## 本次运行选项", "", result, "", "| 选项 | 本次选择 |", "| --- | --- |"]

    def row(label, value, active=True):
        if isinstance(value, bool):
            value = "是" if value else "否"
        lines.append(f"| {label} | {value}{'' if active else '（本次不生效）'} |")

    row("任务", form["stage"])
    row("设备和源码", form["scope"], not smoke)
    if form["scope"] == "自定义组合":
        row("自定义组合", env["PAIRS"], not smoke)
    for distro, label in (("lede", "LEDE 主源码"), ("immortal", "ImmortalWrt 主源码")):
        if not smoke and any(g["distro"] == distro for g in groups):
            key = env[distro.upper()+"_SOURCE"]
            repo, _, branch = key.partition("@")
            link = "https://github.com/" + repo + ("/tree/" + branch if branch else "")
            row(label, f"[{repo}]({link}) · {branch or '默认分支'}")
    row("插件版本", form["preset"], not smoke)
    row("预装 Docker", form["docker"], not smoke)
    row("首次启动", form["startup"], imaging or stage == "plan")
    row("发布到 Release", form["publish"], imaging)
    row("编译方式", form["mode"], compiling)
    row("下载依赖", form["fetch_mode"], compiling or smoke)
    row("分开编译 R2S 和 R5C", form["split"], not smoke)
    if not smoke:
        count = sum(len(g["images"]) for g in groups)
        lines += ["", f"### 计划范围 · {len(groups)} 个编译组 · {count} 种组合", ""]
        if imaging or stage == "plan":
            lines += [f"每种组合对应 ext4 和 SquashFS 各一份，共 {2*count} 个计划镜像。", ""]
        lines += ["| 编译组 | 设备 | 源码 | 插件 | Docker |", "| --- | --- | --- | --- | --- |"]
        for g in groups:
            source = "LEDE" if g["distro"] == "lede" else "ImmortalWrt"
            for image in g["images"]:
                device = {"x86": "畅网 P2"}.get(image["device"], image["device"].upper())
                docker = "带" if image["docker"] else "不带"
                lines.append(f'| `{g["id"]}` | {device} | {source} | {image["version"].title()} | {docker} |')
    return "\n".join(lines)


def group_label(group):
    source = "LEDE" if group["distro"] == "lede" else "ImmortalWrt"
    devices = "、".join("畅网 P2" if d == "x86" else d.upper() for d in group["devices"])
    return f"{source} · {devices}"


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
                           "key": fingerprint(g)} for g in groups]}
    Path("plan.json").write_text(json.dumps(matrix, indent=2) + "\n", encoding="utf8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
        print("matrix=" + json.dumps(matrix), file=out)
        for key, value in env.items():
            print(f"{key}={value}", file=out)


if __name__ == "__main__":
    main()
