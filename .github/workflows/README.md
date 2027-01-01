# 用 GitHub Actions 构建 OpenWrt 固件

[固件选择与登录](../../README.md) · [运行工作流](https://github.com/MilesPoupart/OpenWrt-Builder/actions/workflows/build.yml) · [工作流定义](build.yml)

## 运行一次构建

在 **Actions → OpenWrt Builder → Run workflow** 选择 `main` 分支。默认的 `plan` 会运行单元测试并列出构建计划。要编译并生成固件，请把 `stage` 改为 `all`。

| 目标 | scope | custom | preset | docker | stage | mode |
| --- | --- | --- | --- | --- | --- | --- |
| 查看三台设备的默认计划 | primary | 留空 | published | auto | plan | incremental |
| 首次构建 P2 的四种组合 | custom | immortal/x86 | variants | both | all | clean |
| 从上一次 P2 包池生成不带 Docker 的 lite | custom | immortal/x86 | lite | disabled | image | incremental |
| 增量构建三台设备的默认组合 | primary | 留空 | published | auto | all | incremental |
| 验证两套源码和全部设备 | all | 留空 | variants | both | verify | incremental |

以上示例均保留 `split` 未勾选。P2 四种组合共用一次工具链和软件包编译，每种生成 ext4 和 SquashFS 两个镜像。

## 参数与默认值

- **scope** 决定设备范围。`primary` 使用下表，`lede-all` 和 `immortal-all` 各选三台，`r2s-compare` 选两套 R2S，`all` 选全部六组。`custom` 允许在同名输入框中填写逗号分隔的组合，例如 `lede/r2s,immortal/r5c,immortal/x86`。
- **preset** 决定插件。`published` 采用下表的默认档位，表外实验组合默认 lite。`lite`、`full` 各选一档，`variants` 同时生成两档。具体内容见[插件分档](../../docs/plugin-tiers.md)。
- **docker** 独立于插件档位。`auto` 仅为 ImmortalWrt R5C 和 x86 开启，`enabled` 全开，`disabled` 全关，`both` 为每档生成带和不带 Docker 的版本。
- **split** 控制 Rockchip 设备是否分开编译。默认同一源码下的 R2S 与 R5C 共用包池，分别生成根文件系统。勾选后两台单独编译。不同源码和架构始终分开。

| 默认组合 | 插件 | Docker | 根分区大小 |
| --- | --- | --- | ---: |
| `lede/r2s` | lite | 关 | 1100 MiB |
| `immortal/r5c` | full | 开 | 1200 MiB |
| `immortal/x86` | full | 开 | 1680 MiB |

## 构建阶段与缓存

| stage | 执行内容 | 可下载产物 |
| --- | --- | --- |
| `plan` | 测试并生成构建矩阵 | 计划、离线复核页及清单 |
| `verify` | 准备源码和 feeds，检查菜单、依赖与 Kconfig | 验证报告、可用配置和日志 |
| `pool` | 编译工具链、软件包和 ImageBuilder，保留在 runner | 无，供后续制镜像使用 |
| `image` | 使用已有成功包池制作镜像 | 固件和校验文件 |
| `all` | 编译包池并制作镜像 | 固件和校验文件 |

`mode=incremental` 在输入指纹和关键产物校验通过后复用编译树。编译阶段找不到兼容池会新建。若已记录的池被改动，需改用 `clean` 新建独立编译树。旧池和下载缓存会保留。

`image` 只接受 `incremental`，需要同一工作区、相同设备集合和兼容的成功池。用 `variants + both` 建池后，可以单独制作其中任一组合。失败的增量编译不会留下可复用的成功标记。

## Runner 与空间

计划在 GitHub 托管的 Ubuntu 24.04 上运行。其余阶段还需要持久化的 Linux x64 自托管 runner，标签为 `self-hosted`、`Linux`、`X64`、`12900F`。准备好 OpenWrt 编译依赖、Python 3.10+、Ruby 和 YAML。工作流仅支持手动触发，实际构建限定在 `main`。请将公开仓库的自托管环境与个人文件、凭据隔离。

默认工作区为 `~/owrt-build`，可通过 `OWRT_WORK` 指定原生 Linux 目录。WSL 同时检查虚拟盘和宿主卷，`OWRT_HOST_DRIVE` 默认为 `/mnt/d`，应指向 VHDX 所在卷。

新建包池前至少需要 110 GiB 可用空间，已有池编译前需要 25 GiB，验证和制镜像前需要 15 GiB。以上是每组启动门槛。选择 `all + variants + both` 时，默认按四个源码与架构组串行处理 24 种组合，多组保留的编译树会累积占用空间。

## 获取结果

每组产物保留 7 天。打开对应的运行记录，在 **Artifacts** 下载。镜像目录包含 `installed.manifest`、`profile.json`、`config.buildinfo` 和 `sha256sums`，组目录包含 `complete.json`。工作流不会自动发布 Release 或刷写设备。

## 维护资料

- [源码锁](../../locks/git.json)和[资源锁](../../locks/assets.json)记录仓库提交、核心程序、规则库和风扇脚本。更新后先跑 `verify`。
- [长期 OpenClash 策略](../../data/openclash/policy.rb)及[回归检查](../../docs/openclash-fw4.md)与[临时兼容补丁](../../patches/workarounds/README.md)分别维护。
- [两仓迁移对照](../../docs/file-mapping.md) · [Kconfig 排查](../../docs/kconfig-fix.md) · [验证记录](../../docs/verification.md) · [离线复核页](../../docs/review.html)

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
