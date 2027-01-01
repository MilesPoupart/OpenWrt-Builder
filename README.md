# OpenWrt Builder

单个 main 分支管理两套源码和三台设备。这里是合并验证仓，原仓继续承担正式发布。历史差异、上游清单、发布频率与迁移依据见 [审计快照](docs/README.md)。快照描述旧仓和当时的提案，当前命令以本页为准。

|默认组合|插件档位|Docker|首次启动 LAN 目标|根分区 MiB|
|---|---|---|---|---|
|LEDE · R2S|lite|关|192.168.2.1|1100|
|ImmortalWrt · R5C|full|开|192.168.3.1|1200|
|ImmortalWrt · x86-64|full|开|192.168.4.1|1680|

详见[两仓逐文件迁移核对](docs/file-mapping.md)、[Kconfig 修复和验证](docs/kconfig-fix.md)及[首轮记录](docs/verification.md)。

## 插件复核

[离线复核页](docs/review.html) 汇集旧配置差异、插件用途和四组装包预期。选择只记录复核意向。含逐机证据的 review-local.html 仅在本地生成，和 device-usage.csv 一起排除在 Git 及工作流产物外。两页导出的记录只包含选择与备注，请勿在备注中填写敏感信息。

## GitHub Actions

打开 Actions → OpenWrt Builder → Run workflow。默认 plan 生成构建计划，下载并解压 artifact 后可打开 [review.html](docs/review.html) 逐项复核旧版配置。选择只保存在浏览器，可导出 JSON 或复制摘要，不会自动修改构建。

选择 verify 在 main 的自托管 runner 上检查配置，按组选取设备和版本，保留验证报告与可用的配置、日志，正常退出或抛出异常时清理临时源码。选择 all 完整构建，pool 只编译包池，image 从已有池出镜像。无需登录 runner 执行命令。

<details>
<summary>开发测试与工作流内部命令</summary>

在仓库根目录运行。计划和配置生成仅需 Python 3.10+。真实准备与编译使用装好 OpenWrt 编译依赖的 Linux 或 WSL，普通用户运行。测试 OpenClash 策略还需要 Ruby 和 YAML。

```sh
python3 -m unittest discover -s tests -v
python3 tools/build.py plan
python3 tools/build.py plan --scope all --preset variants
python3 tools/build.py config --group immortal-x86
python3 tools/build.py prepare --scope custom --custom immortal/x86 --preset variants
```

`prepare` 联网检出锁定提交，应用适配及临时修复，生成 feeds 索引并运行 make defconfig。每次创建独立 check 目录，结束后可按输出路径检查。它不会创建可复用的编译池。

以下命令需要足够空间。首次可只验证 x86，四种组合共用一次工具链和软件包编译。

```sh
python3 tools/build.py pool --scope custom --custom immortal/x86 --preset variants --docker both --mode clean
python3 tools/build.py image --scope custom --custom immortal/x86 --preset lite --docker disabled
python3 tools/build.py all --scope primary --preset variants --mode incremental --jobs 12
```

</details>

- `primary` 选表中三条线。`lede-all`、`immortal-all` 各选三台，`r2s-compare` 对照两套 R2S，`all` 覆盖六种组合。`custom` 传入逗号分隔的发行版/设备对。表外三组为实验目标。
- 任一实机已配置或在用的插件纳入全部设备的 lite，full 继承 lite。lite 共用 42 个 LuCI 应用，Rockchip 另带 CPU 调频，LEDE 另带 OUI。OLED 仅 R2S full 安装。见[最新分档](docs/plugin-tiers.md)。Docker 仍独立选择。插件只分 `lite` 和 `full`。`published` 根据上表选择档位，实验组合默认 lite。`variants` 同时选择两档。见[插件依据与实测](docs/plugin-tiers.md)。
- Docker 独立于档位。`auto` 仅为 ImmortalWrt R5C 与 x86 开启，`enabled` 全开，`disabled` 全关，`both` 每个档位都输出带和不带 Docker 的镜像。含 Docker 的文件名追加 -docker。选择 all 范围、variants 和 both 生成 24 种组合，按四组串行处理。
- 按发行版和目标架构分池。两台 Rockchip 同时选择时使用多设备配置，`--split` 强制独立。跨发行版、跨架构、不同设备集合均不共享二进制包。`image` 需要同设备集合和相容的成功池，可用 variants + both 池单独出任一组合。
- `incremental` 在输入指纹一致且关键产物校验通过后重用编译树。缺失则新建。`clean` 新建独立编译树，保留下载镜像和旧池。`image` 不接受 clean。失败的增量任务不标记为成功。不会自动删除旧目录。
- 默认工作区 `~/owrt-build`，用 `OWRT_WORK` 设置原生 Linux 目录。WSL 同时检查虚拟盘和宿主卷，默认 `OWRT_HOST_DRIVE=/mnt/d`，请按 VHDX 所在卷设置。新池至少 110 GiB，已建池编译 25 GiB，验证和制镜像 15 GiB。这些是每组启动门槛，多组保留的空间会累加。
- [GitHub Actions](.github/workflows/build.yml) 默认只规划。main 上的真实构建使用带 12900F 标签的持久 Linux x64 runner，按组串行。再次单独制镜像需要相同工作区。通过校验的组上传独立 artifact，保留 7 天。不会发布 Release 或刷机。

## 维护

- [Git 锁](locks/git.json) 固定源码和适配脚本引用的仓库。[资源锁](locks/assets.json) 校验内核程序、规则库和风扇脚本。软件包配方中的其他下载仍由 OpenWrt 处理。更新锁后先检查 defconfig 的丢项和 feed 警告。
- [长期覆写](data/openclash/policy.rb) 由构建脚本装入上游 hook。`openclash.config.builder_policy` 默认 auto，可设 provider 或 off。未检测到本地 UDP 6053 或缺少模板规则时仅处理 Provider。`builder_bootstrap` 和 `builder_provider_retry` 仅在设备端填写空格分隔域名。后者只对明确列出的 HTTPS 主机移除 DIRECT。未验证 SmartDNS 上游、代理组和分流前，请按[回归表](docs/openclash-fw4.md)检查。fw4 等待上游正式版本，未覆盖其运行时文件。
- [临时修复](patches/workarounds/README.md) 包含 Kconfig、TUIC、OpenVPN 配置文件路径、两套源码的 feed 依赖和 UPX，以及 LEDE 的 GN、Python、mt76 与 libssh 适配。其余备用补丁默认关闭。
- 产物位于工作区 out 下。预期为 Rockchip sysupgrade 或 x86 combined-efi 的 ext4 和 squashfs 压缩镜像，附清单、配置、SHA-256 和组级 complete.json。完整工具链编译、实际出镜像、升级保留配置和实机联网均需进一步验收。请勿将计划或装包模拟视为已通过刷机验证。
