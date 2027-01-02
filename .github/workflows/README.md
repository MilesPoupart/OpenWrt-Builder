# 用 GitHub Actions 构建 OpenWrt 固件

[固件选择与登录](../../README.md) · [运行工作流](https://github.com/MilesPoupart/OpenWrt-Builder/actions/workflows/build.yml) · [工作流定义](build.yml)

## 给 R5C 编译带 Docker 的 Lite 固件

打开 [Run workflow](https://github.com/MilesPoupart/OpenWrt-Builder/actions/workflows/build.yml)，选择 `main`。先确认编译机在线，再按下表选择。

| 表单项 | 本次选择 |
| --- | --- |
| 要做什么 | 编译并生成固件 |
| 设备和源码 | R5C · ImmortalWrt |
| ImmortalWrt 主源码 | MilesPoupart/immortalwrt |
| 插件版本 | Lite 精简版 |
| 固件是否预装 Docker | 带 Docker |

**只想自己试用就取消勾选发布。** 保留勾选会在全部编译组成功后更新当天的公开 Release。两种方式都可在 Actions 的 Artifacts 下载固件，保留 7 天。公开仓库的 Artifacts 也可供其他用户下载。

其余设置保留默认值，点击 **Run workflow**。首次运行会自动新建编译目录。打开当次运行的 **Summary → 本次运行选项**，核对计划中只有 R5C、ImmortalWrt、Lite、带 Docker 这一行。成功后会得到 ext4 和 SquashFS 各一个镜像。

## 在上游和个人仓库之间切换

先选设备和源码，再选对应的主源码仓库。只编译 R2S · LEDE 时，ImmortalWrt 的选项可以忽略。一次编译两套源码时，两项分别生效。

| 下拉框 | 直接上游 | 个人仓库 | 分支 |
| --- | --- | --- | --- |
| LEDE 主源码 | **coolsnowwolf/lede** | MilesPoupart/lede | 仓库默认分支 |
| ImmortalWrt 主源码 | immortalwrt/immortalwrt | **MilesPoupart/immortalwrt** | openwrt-25.12 |

粗体为默认选项。切换主源码会使用独立包池，LuCI、插件源和长期自定义保持原设置。首次切换请选「编译并生成固件」。只重新打包时，选择上次编译用的仓库。Summary 列出所选主源码的链接。

当天同一设备、源码系列、插件版本和 Docker 组合保留最后一对镜像，切换主源码也会更新这对镜像。Release 表格标注实际仓库。使用非默认仓库时，文件名另带 `-src-仓库所有者`。

## 其他常用选法

拿不准时先选 **只预览计划**。这一步只用 GitHub 托管机。核对 Summary 后，重新打开 Run workflow，选相同的设备、插件和 Docker，再把任务改为 **编译并生成固件**。预览不会自动开始编译。

| 想做什么 | 任务 | 设备和源码 | 插件版本 | Docker |
| --- | --- | --- | --- | --- |
| 预览三台常用设备 | 只预览计划 | 三台常用组合 | 按设备默认 | 按设备默认 |
| 更新三台常用设备 | 编译并生成固件 | 三台常用组合 | 按设备默认 | 按设备默认 |
| 给 P2 做四种版本，共 8 个镜像 | 编译并生成固件 | 畅网 P2 · ImmortalWrt | Lite 和 Full 都要 | 带和不带都要 |
| 从上次 P2 的四种版本中重做一种 | 用已有软件包重新打包 | 畅网 P2 · ImmortalWrt | Lite 精简版 | 不带 Docker |
| 检查全部 24 种组合 | 只检查配置和依赖 | 三台都编译两套源码 | Lite 和 Full 都要 | 带和不带都要 |

### 选「按设备默认」会得到什么？

| 设备和源码 | 插件版本 | Docker | 根分区 |
| --- | --- | --- | ---: |
| R2S · LEDE | Lite | 不带 | 1100 MiB |
| R5C · ImmortalWrt | Full | 带 | 1200 MiB |
| 畅网 P2 · ImmortalWrt | Full | 带 | 1680 MiB |

「三台常用组合」选中表内三行。其余三种源码和设备搭配默认都是 Lite、不带 Docker。[Lite 和 Full 的插件差异](../../README.md)与 Docker 分开选择。例如只把 R5C · ImmortalWrt 改成 Lite，Docker 仍按默认预装。

只编一台可以直接从下拉框选择。需要拼选多台时选 **自定义组合**，在最后一栏填 `lede/r2s,immortal/x86` 就能只选 LEDE 的 R2S 和 ImmortalWrt 的 P2。斜杠前填 `lede` 或 `immortal`，后面填 `r2s`、`r5c` 或 `x86`。其他选法请把最后一栏留空。

## 何时改动其他选项

- **增量编译** 适合首次和日常更新。每次编译都会检查上游分支。源码和选包未变时可跳过编译，有变化时尽量复用工具链和编译目录。找不到兼容目录会新建。
- **从头编译，保留旧目录** 适合排查旧编译文件引起的问题。会新建独立编译树，继续使用下载缓存，需要额外磁盘空间。
- **编译机直连** 适合 GitHub 预下载或中转失败时使用。默认由 GitHub 预下载，只传回缺少的文件。
- **分开编译** 适合单独排查同一源码的 R2S 和 R5C。通常让两台共用一套编译好的软件包（包池），再各自打包。不同源码或架构始终分开。

### 首次启动设置

通常保留「通用」。需要本机 SmartDNS 配合 OpenClash 分流时，选「增强 OpenClash」。两者共用包池，区别在打包时写入的默认配置。刷机后也可在「系统 → 固件设置」调整。

带「首启扩容」的选项仅供已备份且可独占整盘的全新 ext4 安装。必须取消发布，产物名称带 `-autogrow`，同批 SquashFS 跳过扩容。取消发布后，公开仓库的 Actions 产物仍可被其他用户下载。首次启动会尝试扩展原始 p2，保留已对齐的起点，不移动或格式化其他分区。只支持 512 字节逻辑扇区、物理扇区不超过 4096 字节且小于 2 TiB 的已识别布局。旧分区表被整盘镜像覆盖后，无法据此判断盘尾是否还有需要恢复的数据。

[固件设置源码](../../data/firmware/)随 ImageBuilder 文件一起写入。启用新功能后首次编译需要包含新增依赖的包池。

### 只做其中一步

| 任务 | 适用情况 | 结果 |
| --- | --- | --- |
| 只检查配置和依赖 | 改过插件清单，想先检查 Kconfig | Artifacts 中的验证报告、配置和日志 |
| 只编译软件包和打包工具 | 准备好工具链、软件包和 ImageBuilder，稍后再打包 | 包池留在编译机 |
| 用已有软件包重新打包 | 只改镜像内容，沿用相同设备组的成功包池。编译方式保留增量 | 固件和校验文件 |
| 只测试下载中转 | 检查 GitHub 与编译机之间的传输 | 独立测试缓存和传输摘要 |

只选 Lite 时，每个编译组会先去掉 Full 专属插件、翻译和多余的后端，再让 Kconfig 补足依赖。同时选 Lite 和 Full 时，同一编译组只建一个完整包池，生成镜像时再分别选包。Docker 独立选择。同一组同时需要带和不带 Docker 的固件时也只编译一次。

重新打包时，设备集合和分组方式要与建池时一致。用「Lite 和 Full 都要」及「带和不带都要」建池后，可以只重做其中一种。需要更新源码和软件包时，选「编译并生成固件」。刷新中断的包池要先续编成功才能打包。

制镜像时按需获取当前 OpenClash 核心、最新发布的 GeoIP 和 GeoSite 规则及 R2S 风扇脚本。规则文件按当次发布的校验和验证，同组镜像共用下载结果。

## Runner 与空间

计划检查、临时修复上游检查和 Release 发布在 GitHub 托管的 Ubuntu 24.04 上运行，只有发布任务有写入权限。其余阶段还需要持久化的 Linux x64 自托管 runner，标签为 `self-hosted`、`Linux`、`X64`、`12900F`。准备好 OpenWrt 编译依赖、Python 3.10+、rsync、Ruby 和 YAML。工作流仅支持手动触发，实际构建限定在 `main`。请将公开仓库的自托管环境与个人文件、凭据隔离。

仓库级 Runner 只能服务一个仓库。同一台机器可在不同目录注册多个实例，分别启动。每个实例使用独立的 `_work` 和凭据。新仓 Runner 需带 `12900F` 标签。仓库 Settings → Actions → Runners 应显示在线。多仓并行任务会争用 CPU、内存和磁盘，建议错峰编译。

## GitHub 托管机预下载

### 选择中转方式

日常用 **自动选择中转**。先按本机缓存清单剔除已有文件，再按剩余数据量选择传输方式。两条线路都只传本次需要的 Git 对象、下载文件和索引。固件是否预装 Docker 单独选择。

| 选项 | 什么时候选 |
| --- | --- |
| 自动选择中转 | 不足 32 MiB 或没有 Docker Hub 凭据时用 GitHub Artifact。其余情况优先 Docker Hub。首次空缓存若能测速，Docker Hub 至少快 20% 才选用 |
| GitHub Artifact 中转 | 不想使用 Docker Hub，或 Docker Hub 接收失败 |
| Docker Hub 中转 | 指定使用 Docker Hub，适合首次大批量下载，也可搭配「只测试下载中转」验证账号 |
| 编译机直连 | 编译机直接下载，跳过托管机预下载和传输 |

空缓存测速需要近期仍可下载的增量 Artifact 和旧仓公开镜像。两边各取 32 MiB，缺少样本时按大小选择。有缓存时跳过测速。自动模式在 Docker Hub 推送或匿名读取检查失败时改传 Artifact。接收失败不会自动再上传另一份。Summary 会列出实际通道和增量大小。

### 启用 Docker Hub

在 [Actions Secrets](https://github.com/MilesPoupart/OpenWrt-Builder/settings/secrets/actions) 添加 `DOCKER_USERNAME` 和 `DOCKER_TOKEN`。令牌需能读写公开仓库 `milespoupart/action-openwrt-cache`，无需删除权限。令牌仅供托管机登录。WSL 匿名读取，不需要 Docker 服务或登录凭据。

新流程循环使用 `builder-0` 至 `builder-15`，保留原来的设备标签。公开镜像不随 Actions 文件到期删除。编译机按本次推送的摘要读取，分段失败只重试该段。校验镜像清单和数据层后，再核对本次运行编号、Git 对象和依赖文件。若旧摘要已清理，需要新开一次运行。

### 数据如何传输

1. 检查本机缓存（`inventory`） 在编译机检查剩余空间，生成 Git 引用、下载文件名与 SHA256、兼容包池输入的清单。只扫描 Builder 自己的工作区。
2. 下载并中转缺失文件（`prefetch`） 在托管机更新所需分支，复用 Git 镜像缓存。兼容包池的输入未变时跳过依赖下载。否则按当前选包执行 make download，同名且配方校验值匹配的文件直接跳过。各组共用下载目录。
3. 接收并校验增量文件（`receive`） 将缺少的 Git 数据和下载文件导入编译机，校验后保留当次源码索引。GitHub 上的索引和增量 Artifacts 保留 1 天，公开仓库的产物可被下载，请勿往缓存里放私有文件。
4. 按源码和设备分组（如「ImmortalWrt · R5C」）。`build` 为每个编译组调用 [group.yml](group.yml)。同一组始终使用同一台持久化编译机。多个组串行执行，各自保存进度，一个组失败时其余组仍可继续。共享工作区的构建会排队，避免在两个阶段之间被另一条运行改写。

### 本机编译阶段

| Actions 作业 | 主要工作 | 完成后保留的内容 |
| --- | --- | --- |
| 同步源码并检查配置（`prepare`） | 更新源码、应用补丁、验证配置、用 make download 查漏 | 选定的工作目录、配置校验值、源码记录、共享下载 |
| 编译工具链（`toolchain`） | 宿主工具和交叉工具链 | 上游工具链完成标记 |
| 编译内核（`kernel`） | 编译目标平台和内核 | 目标平台完成标记 |
| 编译软件包和内核模块（`packages`） | 编译软件包和内核模块 | 包编译完成标记 |
| 生成打包工具并校验包池（`imagebuilder`） | 运行上游 world 收尾，生成索引、校验和与 ImageBuilder | 校验通过的包池记录 |
| 生成固件（`firmware`） | 按设备、插件版本和 Docker 选项逐组制镜像 | 每组已校验的 ext4、SquashFS、配置及安装清单 |
| 校验并上传固件（`upload`） | 再次核对文件哈希并上传 | Actions Artifact |

前三个编译目标使用源码自身的 Make 依赖和完成标记。上游规则可以按依赖要求补编。没有启用 IGNORE_ERRORS。每个阶段的步骤日志记录本机脚本耗时、磁盘可用量及变化（上传网络耗时看 upload-artifact 步骤），变化包括同一时段的其他磁盘活动。失败时如果日志包含 OpenWrt 的软件包失败标识，摘要会列出对应路径。软件包编译前会用宿主 apk 检查已选包中以数字开头、已展开的版本。LEDE 在已有索引中检查可转换的 LuCI 版本。LEDE 的 Rockchip 构建会额外检查已选的 DDNSTO、LinkEase 和 linkease-common-bin。这三个包的索引只记录发行号，实际版本从 Make 的 `APK_VERSION` 读取。首次出现明确的软件包失败时，日志会即时标红，已启动的并行任务可能稍后才退出。单包日志留在编译机源码目录的 `logs/package/` 下，无需重编才能查看。

「编译机直连」跳过中转，复用同一份下载缓存。「只检查配置和依赖」直接在编译机校验配置，「用已有软件包重新打包」使用原包池。托管机空间不足、网络受限或传输产物过期时，可以另开一次「编译机直连」运行。

### 磁盘与工作区

默认工作区为 `~/owrt-build`，可通过 `OWRT_WORK` 指定原生 Linux 目录。WSL 同时检查虚拟盘和宿主卷，`OWRT_HOST_DRIVE` 默认为 `/mnt/d`，应指向 VHDX 所在卷。

每个阶段都会比较 Linux 和宿主卷的可用空间，按较小值判断。准备阶段的摘要显示空间预算，逐阶段读数见步骤日志。无需为重用的下载缓存再腾出同样的空间。

| 单设备单组合 | 新建包池 | 已有包池需要更新或同次续编 |
| --- | ---: | ---: |
| Lite | 90 GiB | 30 GiB |
| Lite 带 Docker | 92 GiB | 31 GiB |
| Full | 94 GiB | 31 GiB |
| Full 带 Docker | 96 GiB | 32 GiB |

表中是没有历史样本时的初始估计，包含 10 GiB 安全余量。首次下载且缓存为空时，预检另留 4 GiB。两台 Rockchip 共用包池时额外估算 4 GiB。同一组内的多个版本共用编译树，按已生成镜像的根分区大小为两种文件系统预留空间。中转前还会累计不同编译组的保留空间。只验证配置或重新制镜像时，每次至少需要 15 GiB。

新建包池成功后，编译机会在工作区的 `space-history/` 按源码、设备集合、插件档位和 Docker 记录用量。每个样本取编译目录占用与 Linux 可用空间采样降幅的较大值。下次取最近三次成功样本的最大值加 10%，最低为初始包池估值的 75%，再加安全余量。增量编译按估计池大小的四分之一再加余量，最低 25 GiB。其他同时运行的 Linux 任务可能影响样本。

本机下载、编译和打包的主要 `make` 命令执行期间每 10 秒检查余量。任一卷低于 10 GiB 时停止当前命令，保留缓存和已有断点。采样不能保证拦住短时间内的大量外部写入，建议与其他高写入任务错峰。

## 发布和修改固件

每次运行按启动时的北京时间归入 `YYYY-MM-DD`。全部构建组成功后，`publish` 串行更新[当天的 Release](https://github.com/MilesPoupart/OpenWrt-Builder/releases)。首次发布先建草稿。每种组合保留 ext4 和 SquashFS 各一份，上传并核对两份的 SHA256 后，更新下载表，再删除该组合的旧镜像。其他组合和手动附件保留。请勿将手动附件命名成自动生成的镜像名。

- **修改说明**。在 Releases 点击编辑，手写内容放在 `<!-- builder:begin -->` 之前或 `<!-- builder:end -->` 之后。表格、登录提示和校验值由 [release.py](../../tools/release.py) 生成，下次发布时会重写标记内的内容。
- **替换当天某一档**。例如只想更新带 Docker 的 P2 Full，选「畅网 P2 · ImmortalWrt」「Full 完整版」「带 Docker」，勾选发布。新一天启动的工作流会新建当天记录。跨日重跑仍归原日期，较早的运行不能覆盖较新的完整组合。
- **查看构建细节**。点表格中的构建记录，在 Artifacts 下载 `firmware-组名-运行编号`。保留期为 7 天，内含安装清单、配置、日志和校验文件。发布要求仓库允许编辑已发布的 Release。

### 用最新脚本补发已有固件

如果 main 上的构建仅在「发布固件」失败，而且固件包仍在 7 天保留期内，打开 [补发固件](https://github.com/MilesPoupart/OpenWrt-Builder/actions/workflows/republish.yml)，选择 main，填入原构建链接中 `/runs/` 后的数字。例如第 21 次运行的链接末尾是 `/runs/53299329731`，填写 `53299329731`。

补发只使用 GitHub 托管机，下载原固件包并核验分组、镜像对与校验和，沿用原构建日期、提交和运行编号。选择了只存入 Actions 的构建不能通过该入口发布。

## 失败后如何重跑

网络或服务恢复后，在原运行页面点 **Re-run jobs → Re-run failed jobs**。GitHub 会沿用原提交和输入，只重跑失败作业及其下游。可在日志中核对检出提交、运行编号和断点路径。需要应用新提交或新参数时，另开一次增量运行。

构建器的自定义环境变量统一使用 `OWRT_` 前缀。调用上游 Make、feeds 和配置工具前，构建器会过滤这些变量以及旧版的 `GROUP` 等通用名称，避免软件包把设备组误作 Linux 用户组。GitHub 的 Docker Hub Secret 名称保持不变。

| 失败位置 | 重试时复用的内容 |
| --- | --- |
| 拉源码和下载 | Git、预置资源和 make download 最多尝试三次。准备源码失败时重新准备，保留下载缓存 |
| 工具链、内核、软件包或 ImageBuilder | 从失败作业继续。成功阶段独立保存，当前阶段内由 Make 判断剩余目标。即使选从头编译，同一次运行重试也先找断点 |
| 制镜像 | 复用校验通过的镜像对，重做未完成的组合 |
| 上传 Artifact | 只校验和上传本次文件。如果本机文件缺失或损坏，重跑 firmware 作业以重新生成 |
| 发布或清理旧镜像 | 只重跑托管的 publish，重新下载本次 Artifacts，跳过已上传且校验一致的镜像。上传中断可能在 Assets 暂留部分新文件，下载请以表格为准 |

**修复后另开增量运行**。选相同的源码、设备组、插件版本及 Docker 选项。没有对应成功包池时，prepare 会查找同组中断目录。新旧配置符号、rules.mk、include、tools、toolchain 和 target 内容匹配时，更新源码并重建索引，保留 build_dir、staging_dir、签名密钥及下载缓存。新运行从 prepare 开始，由 Make 根据当前源码重新检查各阶段。看到“跨运行复用”及旧运行编号即可确认接续。如果本次启用 Samba4、未选 ICU，而旧目录仍有 ICU 动态库，会保留旧目录并改用新包池。其他配置或关键输入不同会重新核对冷启动空间，再决定是否新建目录。选择从头编译会跳过跨运行恢复。

同一台机器要保留原工作区。旧运行的断点被后续运行接管后，请从最新运行继续。Artifacts 过期后可用兼容包池选择「用已有软件包重新打包」。编译中断的目录不能直接用于制镜像。

### LuCI 软件包版本

构建器从已下载的 Git 镜像读取导出提交的 UTC 时间和短提交号。LuCI 源码包和翻译包缺少显式版本时，使用各自来源的提交信息。单独替换的插件优先使用插件仓库的版本信息。

## 查看临时修复状态

在 main 新启动工作流后，打开当次运行的 **Summary → 临时修复 · 上游检查**。展开「生成计划并检查上游」里的明细即可查看两套源码，选「只预览计划」也能检查。只重跑失败任务时，已成功的检查沿用原结果。

- **仍命中** 表示上游代码仍符合旧条件。**可复核撤补丁** 表示旧条件已消失或上游出现对应改动。先在独立构建树撤掉相关逻辑再验证。
- **跟踪中** 的 fw4 按目标 Makefile 中的源码提交，逐项检查上游两个修复是否已合入。出现 **已包含修复提交** 后仍需在设备上验证 PPPoE 重拨、状态文件和转发规则。
- **需人工复核** 涉及配方差异、依赖循环或代码结构变化。**未能核验** 表示访问或解析失败。检查不自动撤补丁，不改变版本，也不阻塞编译。

“当前构建来源”按 Builder 使用的分支统计。“上游参考分支”单列 OpenWrt 主线、25.12 和 ImmortalWrt 对应仓库的进展。参考分支已有修复时，仍需核对实际使用的分支。

[LuCI APK 版本修复](../../patches/workarounds/luci-apk-version.py) 在建立索引前处理阿里云盘 WebDAV 翻译包的发行号和 Design 主题的日期。两项分别跟踪上游，原写法消失后自动跳过。

[LEDE ARM64 APK 版本修复](../../patches/workarounds/lede_apk.py) 仅对仍拼出 `-aa64` 的旧规则生效。三个包保留上游版本号、发行号和下载文件名，只有 APK 架构码分隔符改为 `~`。上游转换逻辑或配方变化后，先复核实际打包版本。

[LEDE nginx APK 临时修复](../../patches/workarounds/nginx-apk.py) 为 nginx-ssl 和 nginx-all-module 分别声明 nginx-ssl-util 的版本上下限，同时修正冲突包名末尾的逗号。保留 PCRE 选项和 IPK 原有写法。只匹配这两个本地配方中的旧声明。上游修改配方后，对应规则自动跳过。撤除前检查 APK 中的两个版本约束及互斥关系。

本机任务会列出包池源码树中实际改动的项目和配置选中的目标包。完成 packages 或 imagebuilder 后，对应步骤日志还会列出本次新增或修改时间变化的关联 APK。宿主工具、Kconfig 修复和未重新生成的缓存包不一定出现在 APK 清单中。查看单个固件安装内容请以 `installed.manifest` 为准。

ImmortalWrt 的虚拟包依赖处理采用 [OpenWrt #26444](https://github.com/openwrt/openwrt/pull/26444)。检查到相同修改时自动跳过，补丁上下文不匹配时停止并提示复核。Mihomo 和 IPsec 的循环依赖独立处理。

摘要反映检查时的上游分支。「用已有软件包重新打包」和中断续跑可能复用更早的包池。Release 表格的 Linux 版本取自本次成品 `installed.manifest`，校验失败或内核版本不唯一会停止发布。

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
