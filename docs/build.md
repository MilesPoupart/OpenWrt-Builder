# 一次 Action 选择发行版、设备和固件版本

[返回审计](README.md) · [依赖和补丁设计](migration.md)

## 分支与设备范围

**编排仓只维护一个长期主分支 main。** LEDE 和 ImmortalWrt 仍各自在自己的源码仓维护分支和内核 refresh，编排仓用 sources/lede.toml、sources/immortal.toml 和独立锁文件选择仓库、分支、精确提交与 feeds。源码分支表达上游历史，设备与固件版本由配置选择。不要把两个 core 仓合并到编排仓。

共用工作流、包池构建、OpenClash 长期功能、清单校验和发布逻辑。发行版适配器分别处理 opkg/APK、feeds、内核与补丁。fw4 跟进状态按发行版和锁版本记录。改动只影响一条线时只测相关组，共用代码变动跑全部主力组合。仅在需要冻结旧构建接口并持续维护时另开维护分支。发行版发布可独立打标签和回退，不要求同步更新。

|发行版|R2S|R5C|x86-64|
|---|---|---|---|
|LEDE|主力，默认选中|可选验证|可选验证|
|ImmortalWrt|迁移候选，优先试编|主力，默认选中|主力，默认选中|

可选组合允许手动试编，未通过实机验收前只生成测试制品。R2S 先同时保留两种发行版，按相同功能清单比较网口、吞吐、温度、内存、DNS 和代理分流、升级与恢复。跨发行版先用备用介质全新启动，单独验证配置迁移，不直接覆盖旧盘。通过后只调整默认组合，保留 LEDE 回退入口。

### 一次触发的范围与冷编预算

|scope|选中的发行版和设备|预计主体编译组|
|---|---|---:|
|primary（默认）|LEDE R2S，ImmortalWrt R5C、x86|3|
|lede-all|LEDE 三设备|2|
|immortal-all|ImmortalWrt 三设备|2|
|r2s-compare|两个发行版分别构建 R2S|2|
|all|两个发行版分别构建三设备|4|
|custom|仓内显式列出发行版、设备与版本组合|按兼容性计算|

先按 scope 展开设备，再按 preset 选择每台设备的版本，最后归并兼容组。primary 是三条明确的组合，不是两个发行版与设备的笛卡尔积。非主力目标若未配置所选版本，计划阶段明确报错。产物路径带发行版、设备、版本、文件系统和锁摘要。双发行版批量构建时，主力与试验制品分开汇总，试验版不得随正式版自动发布。

表中按每发行版一个 rockchip/armv8 组和一个 x86/64 组估算。同发行版 R2S 与 R5C 仅在源码、feeds、工具链、内核配置、补丁与包特性兼容时共用 ARM 包池。两块板独立生成引导、DTB、根文件系统和设备配置。若不兼容则拆组，全选六组合且每组合一种编译配置时可能需要六组。不同内核系列或互斥特性另计。仅新增能由已有包池满足的安装组合可跳过主体编译。

本地 LEDE 4bd2fadca 和 ImmortalWrt 78ec791eeb9 的 target/linux/rockchip/image/armv8.mk 均定义 R2S、R5C，target/linux/x86/image/64.mk 均定义 generic，scripts/target-metadata.pl 均有多设备配置逻辑。两树 R2S 都需 rtl8152；R5C 在前者选择 kmod-r8125-rss，在后者选择 kmod-r8125 及 8822CE 无线相关包。设备必需包应允许按发行版覆盖。以上为本地源码静态核对，实际锁定版本仍要检查 make defconfig 和 ImageBuilder 的 make info，并生成镜像验证。

## 先验证用户提出的全量编包、按需安装

直接在 WSL 12-18 x86 构建树上，复用本次构建的 host apk 3.0.5、public-key.pem、staging_dir/packages/x86/packages.adb 及 tmp/apk_install_list。只在临时根目录初始化空数据库，禁用网络和安装脚本，指定该树 base-files、libc、kernel 版本，执行 add --simulate。每版都比较全部包名和版本，若被依赖拉回或选择版本改变就失败。

|实验版|从原请求中去掉|解析包数|APK 估算安装量|相对原版|
|---|---|---:|---:|---:|
|full，现有 docker-immortal|无|1046|1412.6 MiB|基线|
|common|docker、dockerd、compose、containerd、runc、Dockerman 及中文翻译|1039|1168.0 MiB|−244.6 MiB|
|router|再去 OpenList2、rclone、qBittorrent、LinkEase、阿里云盘 WebDAV 及配套 20 包|1019|853.6 MiB|−559.0 MiB|

复验命令如下。只用于这一份未被覆盖的构建树，目录改变时应重新生成基线。

```bash
cd ~/x86p2/_work/OpenWRT_x86_x64/OpenWRT_x86_x64/openwrt
python3 /mnt/d/backups/gitspace/OpenWrt_RockChip/docs/merge-audit/replay-x86.py
```

实验验证同一包池可以解出三套一致的包清单。这里保留共享库和 kmod，router 仍含代理、监控及部分存储工具。APK 统计不含所有 files 覆盖、文件系统开销与压缩，不代表镜像能缩小 559 MiB。后续改为正向声明应用，加上设备默认包，由解析器补依赖。暂时不要按实验数字缩分区。现有 x86 配置未启用 CONFIG_IB，未实际制作新版镜像。

## 调度设计

Actions 手动表单用上表 scope 选设备范围，另给 preset=published / variants / custom，mode=incremental / clean，stage=all / pool / image，source_policy=locked / refresh，publish=false。custom 读仓内经过校验的目标列表。拒绝空列表、未知 profile 和重复输出名。现有 x86 的 full 表示未勾选 docker 追加段，另有 immortal/merged/lite 配置选择。迁移表要按最终清单核实，避免将 full 理解成所有插件。下表及流程图以 primary 为例。

|编译组|来源与平台|published|variants 示例|
|---|---|---|---|
|lean-rk618|LEDE rockchip/armv8 6.18，opkg|r2s-lite|r2s-lite、r2s-zh|
|imm-rk612|Immortal 25.12 rockchip/armv8 6.12，APK|r5c-docker|r5c-common、r5c-docker|
|imm-x86612|Immortal 25.12 x86/64 6.12，APK|x86-docker|x86-router、x86-common、x86-docker|

variants 理想情况为 3 次编译、7 套安装、两种文件系统共 14 份主镜像。每组一次生成 ext4 与 squashfs。只有确认相同内核和编译选项后才能按这个数量合并。若要加 R2S Immortal 版，可与 R5C 尝试同源同核多设备，必须编入两套设备所需的引导、DTB、驱动。现在的 R2S LEDE 与 R5C Immortal 不能共享二进制池。x86 和 ARM 也不能混用。

```text
plan（解析输入、锁、能力和冲突，输出 matrix.include）
  ├─ pool A → 独立 IB 根目录生成每个 R2S 版本 → 核验 → A 清单
  ├─ pool B → 独立 IB 根目录生成每个 R5C 版本 → 核验 → B 清单
  └─ pool C → 独立 IB 根目录生成每个 x86 版本 → 核验 → C 清单
collect（校验计划完整性、汇总摘要）→ 可选发布
```

- 用 `strategy.matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}`，粒度为编译组，`fail-fast: false`。同一台 WSL 初始 `max-parallel: 1`。一个组在同一 self-hosted job 内连续做 prepare、compile、image、verify，步骤独立记时。跨 job 只传带摘要的制品，禁止靠相同机器标签传递工作目录。当前多 job 仅传绝对路径，换 runner 就会找不到前一阶段产物。
- ~/oprk 和 ~/x86p2 是两套 Actions runner。合仓要先确认 runner 对新仓可见并检查唯一标签，避免误调度。两个进程共享同一 WSL 资源时用主机级 flock 限制大编译，另按组锁可写目录。仓库级 concurrency 不能替代跨仓主机锁。PR 不执行不可信的自托管构建或接触发布凭据。
- 默认发布整批全通过才创建 Release。每个目标一个子目录、清单、配置、校验和与测试结果，包池按组只打一次。由 collect 单点上传，按设备、发行版、内核、版本、文件系统、短锁摘要命名。标签附 run_id 与 attempt，避免同日覆盖。失败时保留已成功的测试制品，只重跑失败组。要跨 job 持久化时上传 IB/包池到受控存储，按 digest 下载。
- 保留 source-only 为准备快照；build-only 必须指定快照 digest；pool 生成可离线重制的包池和 IB；image 只接受精确匹配的成功包池，不隐式更新源码。禁止 clean+image 这种语义冲突。精确锁构建与升级依赖分开，重编不自动追最新。

## 建池与制镜像

依据本机两个源码树的 target/imagebuilder/Config.in、Makefile、files/Makefile、include/image.mk 和 target/Makefile。两树都提供 IB、IB_STANDALONE、manifest、PROFILE、PACKAGES、FILES、BIN_DIR、ROOTFS_PARTSIZE、DISABLED_SERVICES。x86 12-18 的 Immortal 树还支持 ROOTFS_FILESYSTEM，LEDE 这份不能假定支持。新锁要重新检查接口。

1. 按目标汇总所需插件和编译功能。公共底座与必要驱动选 y，可选应用尽量选 m，依赖提升到 y 时记录原因。不要开 ALL 或 ALL_KMODS。编译能力如 cgroups、namespace、seccomp、存储驱动、nft、Go 特性必须先满足上限。只从非 Docker 版去掉用户态不能消除内核成本。要求关闭这些内核能力就独立建组。不同 libc、TLS/防火墙实现冲突、同包不同编译特性和强互斥 provider 不能靠换 PACKAGES 解决。
2. 显式启用 `CONFIG_IB=y` 和 `CONFIG_IB_STANDALONE=y`。多设备时先用 menuconfig 验证 TARGET_MULTI_PROFILE、对应 TARGET_DEVICE、TARGET_PER_DEVICE_ROOTFS 和 TARGET_DEVICE_PACKAGES 的实际符号。前两项让单次编译覆盖所需板型，后两项适合同一设备只有一种根文件系统包集合、共享 overlay 的场景。同一设备多个版本优先用 IB。不能只在单设备配置后重复追加多个 DEVICE=y。
3. 固定 feeds 后 make defconfig，核查必需符号，再 make download 与正常 make world，保留全日志。若继续拆阶段，先验证 tools、toolchain、target/compile、package/compile、package/install、target/install、package/index、校验及 buildinfo 与正常 world 结果一致。现有流程只生成固件和包服务器，缺少 IB。审核离线包、签名、公钥、设备列表、内核和 boot 文件是否齐全，拒绝私钥入制品。
4. 一份 IB 归档按版本独立解包。核查 make info，按设备默认包和安装清单生成 PACKAGES。删除默认包用 -pkg，解析器仍可能把它作为依赖装回。离线执行 make manifest 检查必需、禁止包和冲突，再 make image，最后核对实际产物 manifest。不要共享 IB 的 tmp、root、bin，不要仅靠不同 BIN_DIR 实现并行。示意命令假定已进入独立 IB 目录，所有路径是绝对路径，PKGS 是审核过的空格分隔包名。

```bash
set -euo pipefail
make info
make manifest PROFILE="$PROFILE" PACKAGES="$PKGS" > "$REPORT/expected.txt"
make image PROFILE="$PROFILE" PACKAGES="$PKGS" FILES="$OVERLAY" \
  BIN_DIR="$OUT" ROOTFS_PARTSIZE="$SIZE" DISABLED_SERVICES="$DISABLE"
```

5. x86 用 generic，RockChip 用 friendlyarm_nanopi-r2s / friendlyarm_nanopi-r5c，以该 IB 的 make info 为准。IP、banner、首启、主题、Clash 数据按版本进 FILES，不能在建池时写进共享 base-files。现有 x86 board.d/02_network 机型匹配要保留并验证 WAN/LAN 顺序。LEDE 的 80_mount_root 与设备补丁须检查是否可共享。
6. 老 R2S 流程把 bin/targets 整树复制入 files/www/snapshots；增量下可能带入旧镜像和无关设备。改为只选该 ABI 需要离线安装的 kmod、索引及公钥，或按组发布外置包源。检查用 IB 生成的包源 URL 与签名，禁止从浮动在线源补缺包。

## 增量与从头编译

两种路径都须执行 [兼容性检查](troubleshooting.md)。恢复旧快照后先校验补丁状态和 provider，再判定缓存是否有效。增加 libidn2 二次链接、ICU 中断恢复和 TUIC 干净拉源测试。只有安装阶段重跑时也必须确保 config.buildinfo 已生成。

建议 WSL ext4 上另设 ~/owrt-build/{mirrors,dl,ccache,work,pools,out,locks}，不放 runner 的 _work 或 /mnt/d。现有初始化重拉 Docker 快照、删除 openwrt、tmp 和 build_dir，build-only 复用的是准备成果。x86p2/dl 在检查时为空，真正的树内 dl 约 9.4 GiB，build_dir 65 GiB、staging_dir 6.2 GiB、bin 2.7 GiB，CCACHE 关闭。WSL 24 逻辑核、31 GiB 内存、8 GiB swap。当日有失败后重跑，日志不足以归因于内存。

|模式 / 变化|执行与失效|
|---|---|
|clean|新建空工作树，从锁重新准备，重编 tools、toolchain、kernel、packages。默认只复用验哈希的下载和 Git 对象，关闭 ccache，不复用 staging、旧索引或产物。完全冷测再指定空下载目录。成功后原子切换，旧池保留供回滚|
|incremental，池指纹完全相同|确认所需包、IB、签名和摘要齐全，只按镜像指纹重做变动版本。仅文档变化直接跳过|
|incremental，新增包或改包|工具链和内核兼容时在受锁工作树重跑元数据、defconfig 和正常依赖图；外部复制覆盖缺少可靠时间戳时清对应 package 及依赖者。新增内核能力要升级到内核重建。旧包不允许进入新索引|
|内核、DTS、内核配置、kmod ABI 变化|重建 kernel、所有相关模块与引导产物，重新索引再制镜像。驱动外包也要重建。无法证明兼容时自动新建冷树并说明原因|
|工具链、libc、架构、宿主镜像、源码大版本或未知状态变化|换工作树。从头编译。上次中断留下 dirty 标记的缓存不晋升|

**分开工作树兼容键与制品精确键**。前者包括发行版、目标、子目标、架构、工具链配置和宿主环境。后者还包含 core 与所有 feed SHA、子目录内容、补丁序列、归一化配置、包变体及签名公钥指纹。镜像键再加 IB 摘要、设备、具体清单、overlay、大小、文件系统和发布元数据。不要把每次 run_id 写入编译键。未选包的变化只有能证明依赖闭包不变时才能跳过。对旧源强制记录源码包与编排脚本是否同一版本，禁止以当前 github.sha 代替未知来源。

**建议先测再调**。单组从 -j12 起，Go/Rust 大包并行受限，记录 wall time、最大 RSS、swap、磁盘、水位、下载/ccache 命中率和失败包。对同一锁测冷编、热编、仅换 overlay、升级单包四组。可试 -j8/12/16。避免全局 IGNORE_ERRORS=1；只对失败包 -j1 V=s 诊断。重跑大包前保留错误现场。以热编和冷编得到相同包版本、关键文件与 ABI 为门槛，时间戳、签名等单列。禁止全机 docker rmi，只清本流程拥有的缓存。

## 成品验收

按 [OpenClash 与 fw4 验收表](openclash-fw4.md) 分别验证长期策略和临时跟进项。发布记录保留 OpenClash 策略版本、验收状态和 firewall4 实际源码修订。

- 每次先落到空输出目录。必需两种主镜像、manifest、配置、SHA256、锁文件任一缺失就失败。可选附件单独声明，执行 gzip -t、分区表与文件系统检查，按最终文件名生成校验。x86 已发布约 585 MiB ext4、487 MiB squashfs、554 MiB 包池，另有 578 MiB targz-rootfs.tar.gz。当前清理文件名未匹配它。如不用容器 rootfs，关闭 TARGET_ROOTFS_TARGZ 并验证；仅删发布附件节省传输，不改变已刷固件大小。
- x86 用 UEFI 虚拟机测试启动、重启、DHCP、WAN/LAN、DNS、LuCI、SSH、Docker 网络与持久化。实体机复测 igc、e1000e、r8125、r8168 和 USB 网卡。amd64-v2 的 Clash 核心需匹配最低 CPU。R2S 必测 rtl8152 第二网口、风扇、温度和负载，R5C 必测 r8125、eMMC 与实际使用的无线模块。两者都要测断电重启、保配置升级及可回退。
- 测试默认服务监听与空闲 RSS、冷启动到可管理时间、WAN 吞吐、负载下延迟、DNS 超时、overlay 剩余和日志增长。多个 DNS/代理管理器只启一套默认组合，各自的启动顺序和端口要明确。确认不需要后再裁剪。分区按真实 rootfs、升级迁移空间与预留量决定，不能从 img.gz 大小反推。
