# 旧仓文件去向与复核

[118 条逐文件对应表](legacy-files.csv) · [历史 x86 main 附表](x86-historical-main.csv) · [配置实测](kconfig-fix.md)

## 范围

按三个分支的 Git 树逐路径核对，忽略 CRLF 差异后核对原审计表的 SHA-256 前 12 位。三个分支均无路径或内容摘要差异。RockChip 使用远端指定提交，本地的 e426c29 和 ff72d74 更旧。x86 用已核对与远端一致的本地提交，未将未提交修改混进分支统计。

|旧仓与分支|文件|有对应实现|未见调用|待迁移或确认|旧链退出或留档|
|---|---:|---:|---:|---:|---:|
|[RockChip LuCI-25.12](https://github.com/MilesPoupart/OpenWrt_RockChip/tree/533e6fcff429013a9c821402c092a2f0af7197b6) · LEDE 主线|39|21|6|1|11|
|[RockChip immortal](https://github.com/MilesPoupart/OpenWrt_RockChip/tree/e085183d706caebedcd763ae617d365c408dbd83) · R5C 主线|40|18|3|2|17|
|[x86 immortal](https://github.com/MilesPoupart/OpenWRT_x86_x64/tree/1e12a50cb37e74b5caff5b46e774162f139474bd) · 远端 HEAD|39|16|4|2|17|
|合计|118|55|13|5|45|

有对应实现包括 14 条部分迁移，不能视为完全等效。最后一列有独立工作流、文档、跨分支副本、旧包管理器资源及历史内核适配。所有未纳入文件均留在旧仓。RockChip main 不参与迁移。另附 x86 main 的 29 条历史路径，未计入主表。

静态命中列只列完全匹配文件路径的脚本、工作流和说明，含注释，不能代替调用分析。例如两个 RockChip 主入口均会运行由设备名展开的脚本，配置文件也按输入动态选择。最后变更来自 [files.csv](files.csv) 的 first-parent 记录，不能当作最后使用时间。未见调用仅表示当前入口和已检查的脚本中无有效调用证据，外部 raw 链接和手工运行仍有可能。

## LuCI-25.12 主线

|旧输入|新位置与处理|
|---|---|
|build-compose_self.yml、Dockerfile|[统一工作流](../.github/workflows/build.yml) 和 [构建入口](../tools/build.py)。旧容器快照改为同一 runner 上的编译池，输出 artifact。自动发布、私有软件源和旧缓存传输尚未接管|
|configs/lede/lite.config|[LEDE Rockchip 种子](../config/lede-rockchip.config)，设备、Docker、IB 与分区由 [计划生成](../tools/plan.py) 处理。保留实际生效的 SSR Plus 选择|
|scripts/lede.sh、hook-feeds.sh、feeds_settings.sh|[LEDE 适配](../scripts/lede.sh)、[补充 feed](../scripts/hook-feeds.sh)、[本地索引](../scripts/feeds_settings.sh) 和 [精确提交导出](../tools/sources.py)。去掉未选且上游搬迁的额外 MiniEAP 拉取，irqbalance LuCI 路径转 legacy|
|r2s.sh、r5c.sh|[设备定义](../profiles/targets.json)、build.overlay 和 [资源安装](../tools/assets.py)。按镜像设置地址、主机名、横幅。R2S 单独带风扇和 irqbalance，保留 R5C 自己的默认值|
|80_mount_root、data/patches-*|LEDE 保留 preinit。仅包含 R2S 的 LEDE 池复制 6.18 OPP 补丁。旧 6.1、6.6、6.12 有动态引用，R5C PCIe 旧补丁指向 6.1，不直接用于新内核|
|Panfrost、Python、mt76、libssh|锁定的 LEDE video.mk 已含 kmod-drm-shmem-helper，无需再补。其他临时适配移到 [workarounds](../patches/workarounds/README.md)|
|opkg 源与公钥|旧 LEDE 主流程复制过 18.06 名称的模板、server 与公钥。当前锁使用 APK，不复用历史签名或源地址|

## Immortal 两线和共有功能

- 两个 immortal.config 分别进入 [Rockchip](../config/immortal-rockchip.config) 和 [x86](../config/immortal-x86.config)，共用 [Immortal 适配器](../scripts/immortal.sh)。nginx.config 两线合一，仅整理空白。x86 的 board.d 网络适配保留在 build.prepare。实验 LEDE x86 取旧 LuCI-24.10 的 openwrt.config 调整，未套用历史 main。
- 两线共用 [OpenClash 策略](../data/openclash/policy.rb) 和安装 hook。旧 preset-clash-core.sh 改由工具直接安装锁定资源。本次仅移除新仓无调用的同名包装器。旧 /boot/init.sh 反向判断、全局注释 ULA、LEDE 删除两项启动链接不再照搬。旧设备 ASCII 横幅简化。
- 保留旧 .zshrc、终端工具及授权文件。RockChip 共用 bg1.jpg，x86 独立使用 x86.jpg。data/emmc.md、20.png 被旧文档引用，不能视为垃圾。旧镜像下载哈希绕过补丁不迁入。
- x86 工作区已有的未提交 TUIC 调用改动另行核对，新仓统一在 build.prepare 调用 [TUIC 检查](../patches/workarounds/tuic-client.py)，仅备用的两份补丁不自动应用。原仓不提交、不重置。

## 旧入口仍有选择权的配置

以下统计对比旧可选输入和同分支旧默认输入，仅比较显式符号。缺省不等于 n。差异较大时不能把同名固件版本当成旧配置的替身。

|旧可选文件|仅可选文件有|仅默认有|两者单值不同|处置|
|---|---:|---:|---:|---|
|LuCI-25.12 full.config|584|4|18|另有 1 处冲突，633 行开启 PassWall Shadowsocks Rust 客户端，1001 行又关闭。未擅自择一|
|RockChip immortal merged.config|454|1|5|包括 FileManager、HomeProxy、uHTTPd 等增量意图|
|x86 immortal merged.config|1043|48|4|历史合并结果，未等效复原|
|x86 immortal lite.config|159|487|35|新 lite 为镜像减包策略，不能代替这份独立配置|

另有 RockChip immortal 的 wwan.config 共 39 个符号，21 个不在旧默认配置。主入口未列出，单独保留为待确认扩展。

## 可优先归档的候选

- LuCI-25.12 的 create-acl.sh、remove-upx.sh 最近一次记录为 2024-03-27，主流程未调用。merge_config.py 依赖空缺的 empty.config，full_old.config 未列入输入。
- 三线的 19.07 模板共六份未见按名复制。x86 两份自 2021-11-09 未改。不能据此删除旧 LEDE 实际复制过的其余模板。
- 两份 sort_config.sh 可能是手工工具。x86 bg2.jpg 与 RockChip bg1.jpg 摘要一致，x86 入口取另一张图。
- 旧工作流按整组留档。即使没有其他脚本引用，仍可能通过手动事件触发，不归入“未见调用”。
