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
- **preset** 决定插件。`published` 采用下表的默认档位，表外实验组合默认 lite。`lite`、`full` 各选一档，`variants` 同时生成两档。具体内容见[固件版本说明](../../README.md)。
- **docker** 独立于插件档位。`auto` 仅为 ImmortalWrt R5C 和 x86 开启，`enabled` 全开，`disabled` 全关，`both` 为每档生成带和不带 Docker 的版本。
- **fetch_mode** 决定 `pool` 和 `all` 的下载位置。默认 `hosted`，选 `local` 可直接在编译机下载。
- **publish** 默认勾选。仅 `all` 和 `image` 会发布固件。测试新配置时可取消勾选，先从 Artifacts 下载验证。
- **split** 控制 Rockchip 设备是否分开编译。默认同一源码下的 R2S 与 R5C 共用包池，分别生成根文件系统。勾选后两台单独编译。不同源码和架构始终分开。

| 默认组合 | 插件 | Docker | 根分区大小 |
| --- | --- | --- | ---: |
| `lede/r2s` | lite | 关 | 1100 MiB |
| `immortal/r5c` | full | 开 | 1200 MiB |
| `immortal/x86` | full | 开 | 1680 MiB |

## 构建阶段与缓存

| stage | 执行内容 | 可下载产物 |
| --- | --- | --- |
| `plan` | 测试并生成构建矩阵 | `plan.json` |
| `relay-test` | 用小型 Git 仓库和测试文件验证两端传输，使用独立测试缓存，不编译或发布 | 缓存索引和差额 |
| `verify` | 准备源码和 feeds，检查菜单、依赖与 Kconfig | 验证报告、可用配置和日志 |
| `pool` | 编译工具链、软件包和 ImageBuilder，保留在 runner | 无，供后续制镜像使用 |
| `image` | 使用已有成功包池制作镜像 | 固件和校验文件 |
| `all` | 编译包池并制作镜像 | 固件和校验文件 |

每次运行 `pool` 或 `all` 都会获取所选分支的最新提交。没有指定分支的仓库跟随上游默认分支。同一组任务内每个分支只拉取一次，获取失败会报错。

- `incremental` 先校验已有包池，再比较本次使用的源码目录。内容没变就跳过编译，有变化就同步源码并复用工具链、下载和编译目录。找不到兼容池时新建。刷新中断后，该池不能用于制镜像。
- `clean` 新建独立编译树，保留旧池和下载缓存。
- `image` 只接受 `incremental`，直接使用同一工作区、相同设备集合的兼容成功池。用 `variants + both` 建池后，可以单独制作任一组合。更新软件包请选择 `all`。

制镜像时按需获取当前 OpenClash 核心、最新发布的 GeoIP 和 GeoSite 规则及 R2S 风扇脚本。规则文件按当次发布的校验和验证，同组镜像共用下载结果。

## Runner 与空间

计划检查、临时修复上游检查和 Release 发布在 GitHub 托管的 Ubuntu 24.04 上运行，只有发布任务有写入权限。其余阶段还需要持久化的 Linux x64 自托管 runner，标签为 `self-hosted`、`Linux`、`X64`、`12900F`。准备好 OpenWrt 编译依赖、Python 3.10+、rsync、Ruby 和 YAML。工作流仅支持手动触发，实际构建限定在 `main`。请将公开仓库的自托管环境与个人文件、凭据隔离。

仓库级 Runner 只能服务一个仓库。同一台机器可在不同目录注册多个实例，分别启动。每个实例使用独立的 `_work` 和凭据。新仓 Runner 需带 `12900F` 标签。仓库 Settings → Actions → Runners 应显示在线。多仓并行任务会争用 CPU、内存和磁盘，建议错峰编译。

## GitHub 托管机预下载

无需安装 Docker 来传输文件，也无需 Docker Hub Token。`docker` 输入只决定固件是否预装 Docker。先运行 `relay-test`，在 Summary 对比连续两次的 Git 包和依赖文件数量。正常情况下第二次仅传索引。

1. `inventory` 在编译机检查剩余空间，生成 Git 引用、下载文件名与 SHA256、兼容包池输入的清单。只扫描 Builder 自己的工作区。
2. `prefetch` 在托管机更新所需分支，复用 Git 镜像缓存。兼容包池的输入未变时跳过依赖下载。否则按当前选包执行 make download，同名且配方校验值匹配的文件直接跳过。各组共用下载目录。
3. `receive` 将缺少的 Git 数据和下载文件导入编译机，校验后保留当次源码索引。索引和增量 Artifacts 保留 1 天，公开仓库的产物可被下载，请勿往缓存里放私有文件。
4. `build` 在同一台编译机使用当次源码和共享下载目录。重跑失败的编译无需再次传输已接收的缓存。编译机仍执行 make download 查漏，未提供可靠哈希的包、额外构建依赖和制镜像时的预置资源仍可能联网。GitHub 缓存失效后，托管机可能需要重新获取上游数据。

`local` 跳过中转，复用同一份下载缓存。`verify` 直接在编译机校验配置，`image` 使用原包池。托管机空间不足、网络受限或传输产物过期时，可以另开一次 `local` 运行。

### 磁盘与工作区

默认工作区为 `~/owrt-build`，可通过 `OWRT_WORK` 指定原生 Linux 目录。WSL 同时检查虚拟盘和宿主卷，`OWRT_HOST_DRIVE` 默认为 `/mnt/d`，应指向 VHDX 所在卷。

新建包池前至少需要 110 GiB 可用空间，已有池编译前需要 25 GiB，验证和制镜像前需要 15 GiB。以上是每组启动门槛。选择 `all + variants + both` 时，默认按四个源码与架构组串行处理 24 种组合，多组保留的编译树会累积占用空间。

## 发布和修改固件

每次运行按启动时的北京时间归入 `YYYY-MM-DD`。全部构建组成功后，`publish` 串行更新[当天的 Release](https://github.com/MilesPoupart/OpenWrt-Builder/releases)。首次发布先建草稿。每种组合保留 ext4 和 SquashFS 各一份，上传并核对两份的 SHA256 后，更新下载表，再删除该组合的旧镜像。其他组合和手动附件保留。请勿将手动附件命名成自动生成的镜像名。

- **修改说明**。在 Releases 点击编辑，手写内容放在 `<!-- builder:begin -->` 之前或 `<!-- builder:end -->` 之后。表格、登录提示和校验值由 [release.py](../../tools/release.py) 生成，下次发布时会重写标记内的内容。
- **替换当天某一档**。重新运行，选 `scope=custom`，明确指定源码和设备、`preset` 和 `docker`。只重新制镜像用 `image`，更新源码和软件包用 `all + incremental`。例如 `immortal/x86 + full + enabled` 只更新带 Docker 的 P2 full。新一天启动的工作流会新建当天记录。跨日重跑仍归原日期，较早的运行不能覆盖较新的完整组合。
- **查看构建细节**。点表格中的构建记录，在 Artifacts 下载 `firmware-组名-运行编号`。保留期为 7 天，内含安装清单、配置、日志和校验文件。发布要求仓库允许编辑已发布的 Release。

## 失败后如何重跑

优先在原运行页面点 **Re-run jobs → Re-run failed jobs**。需要应用新提交或新参数时，另开一次运行。

| 失败位置 | 重试时复用的内容 |
| --- | --- |
| 拉源码和下载 | Git、预置资源和 make download 最多尝试三次。准备源码失败时重新准备，保留下载缓存 |
| 编译中断 | 同一运行、同一持久化工作区内，继续已准备的编译树，交给 make 判断剩余目标。即使原来选 clean，重跑也先找断点 |
| 制镜像或上传 Artifact | 校验已生成的镜像对，重做缺失或损坏的组合。整组完整时直接上传 |
| 发布或清理旧镜像 | 只重跑托管的 publish，重新下载本次 Artifacts，跳过已上传且校验一致的镜像。上传中断可能在 Assets 暂留部分新文件，下载请以表格为准 |

工作区被清除或断点被同组后续运行替换后，可能需要重新编译。Artifacts 过期后可用兼容包池重新运行 `image`。编译中断的目录不能直接用于制镜像。

## 查看临时修复状态

在 main 新启动工作流后，打开当次运行的 **Summary → 临时修复 · 上游检查**。托管任务 `Check upstream workarounds` 独立查两套源码，选 `plan` 也能检查。只重跑失败任务时，已成功的检查沿用原结果。

- **仍命中** 表示上游代码仍符合旧条件。**可复核撤补丁** 表示旧条件已消失或上游出现对应改动。先在独立构建树撤掉相关逻辑再验证。
- **跟踪中** 的 fw4 按目标 Makefile 中的源码提交，逐项检查上游两个修复是否已合入。出现 **已包含修复提交** 后仍需在设备上验证 PPPoE 重拨、状态文件和转发规则。
- **需人工复核** 涉及配方差异、依赖循环或代码结构变化。**未能核验** 表示访问或解析失败。检查不自动撤补丁，不改变版本，也不阻塞编译。

摘要反映检查时的上游分支。`image` 和中断续跑可能复用更早的包池。Release 表格的 Linux 版本取自本次成品 `installed.manifest`，校验失败或内核版本不唯一会停止发布。

## 维护资料

- [编译配置](../../config/)只存 Kconfig。运行时文件和长期定制放在 [data](../../data/)，例如 ImmortalWrt 的 nginx 配置。
- [软件源清单](../../profiles/sources/)先加载 common，再加载对应源码的差异。每行依次是目标路径、仓库及可选分支、可选子目录。`-` 表示移除重复软件包。由 [customize.py](../../tools/customize.py) 统一处理。
- LEDE 的 [ext4 只读根分区修复](../../patches/workarounds/ext4.py)在还原配置前检查挂载状态。上游原生支持后可删除该文件及 `patches/workarounds/lede.sh` 的调用。

- 只有确认新版引入故障且旧版可用时，才在 `patches/workarounds/rollback.json` 添加临时回退。按 `git` 下的仓库键填写 `commit`，或按 `assets` 下的资源名填写 `url` 和 `sha256`。每项必填故障原因 `reason` 和撤销条件 `remove_when`。上游修复后删除对应项，清空时删除文件。
- [长期 OpenClash 策略](../../data/openclash/policy.rb)随固件安装。[临时兼容补丁](../../patches/workarounds/)由构建脚本逐项调用。更新上游版本后，先在新工作区验证，再撤下已失效的补丁及调用。
- [设备与插件配置](../../profiles/targets.json)定义版本、默认地址和选包范围。成品以镜像目录中的 installed.manifest 为准。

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

`prepare` 联网获取当前分支源码，应用适配及临时修复，生成 feeds 索引并运行 make defconfig。每次创建独立 check 目录，结束后可按输出路径检查。它不会创建可复用的编译池。

以下命令需要足够空间。首次可只验证 x86，四种组合共用一次工具链和软件包编译。

```sh
python3 tools/build.py pool --scope custom --custom immortal/x86 --preset variants --docker both --mode clean
python3 tools/build.py image --scope custom --custom immortal/x86 --preset lite --docker disabled
python3 tools/build.py all --scope primary --preset variants --mode incremental --jobs 12
```

</details>
