# OpenWrt 双仓合并设计与发布审计

[当前逐文件迁移表](file-mapping.md) · [当前 Kconfig 修复结果](kconfig-fix.md)

2026-12-31 · 方案评审稿。保留旧仓、分支和发布入口，先在新仓的影子流水线验证。后续排查已在 x86 本地工作树接入 TUIC 修复，尚未提交或发布。

**建议建一个编排仓，一个默认分支，保留 LEDE 与 ImmortalWrt 两个源码适配器。一次 Action 按兼容性分组，每组编一次包池，用自己的 ImageBuilder 生成多份固件。** 初始只承诺已有三条发布线。保留其默认行为，再开放额外版本。最适合先做的是 x86，WSL 中有可回放的成功产物。

- [OpenClash 长期自定义与 fw4 临时版本跟进](openclash-fw4.md)
- [分支策略、双发行版六种设备组合、增量与冷编译](build.md)
- [源、配置、补丁与文件迁移明细](migration.md)
- [WSL 排障复盘、临时补丁及 refresh 清理](troubleshooting.md)
- [证据表与复验入口](#证据索引)

## 发布基线

取 [RockChip 发布页](https://github.com/MilesPoupart/OpenWrt_RockChip/releases) 的 R2S 6.18、R5C 各 5 版和 [x86 发布页](https://github.com/MilesPoupart/OpenWRT_x86_x64/releases) 的 9 版。按标签日期升序、同线相邻比较。时间范围 2026-09-21 至 12-18。x86 10-08 仅见 GitHub 源码归档，没纳入；R2S 09-26 的 6.12 单列为历史支持，不混入 6.18。19 份 manifest 与 19 份 config.buildinfo 的 SHA-256 均与同次发布的校验表相符。这里只验证元数据一致性，未下载所有固件或验证签名。

|最新可见成品|编排 tag 指向 / 调研时分支头|发布说明中的源码、实际内核|版本、分区 MiB|包 / kmod / LuCI 翻译|
|---|---|---|---|---|
|[R2S 11-28](https://github.com/MilesPoupart/OpenWrt_RockChip/releases/tag/2026.11.28-Lean-r2s-6.18)|78bf980 / LuCI-25.12 533e6fc|coolsnowwolf/lede，6.18.65，opkg|common-lite，1100|1202 / 257 / 370|
|[R5C 11-28](https://github.com/MilesPoupart/OpenWrt_RockChip/releases/tag/2026.11.28-immortalwrt-r5c)|05027c1 / immortal e085183|MilesPoupart/immortalwrt，6.12.119，apk-openssl|docker，1200|867 / 233 / 74|
|[x86-64 12-18](https://github.com/MilesPoupart/OpenWRT_x86_x64/releases/tag/2026.12.18-immortalwrt)|1e12a50 / immortal 1e12a50|MilesPoupart/immortalwrt，6.12.122，apk-openssl|docker-immortal，1680|1046 / 298 / 75|

**恢复旧版本要从 tag、源码版本和包清单一起入手。** Windows RockChip 当地检出为 ff72d74，另一分支 e426c29。11-28 之后的分支头已包含解除 Bandix 固定等变动，不能用于推断当天所有输入。x86 从 10-22 至 12-18 连续六个 tag 都指向同一编排提交，内核及依赖持续变化。12-07 和 12-08 内核同为 6.12.121，manifest 中 kernel 后缀却由 9f1f… 变成 3615…，129 个同名包版本变化。仅按内核版本号复用模块会漏掉这类差异。

R2S 近五版按发布说明使用 coolsnowwolf/lede 三次、个人 fork 两次。R5C 最近四版均写个人 fork。x86 九个有效样本中七次个人 fork、两次官方源。建议把来源设为已审核的 profile 参数，默认值按上表，保留官方对照构建。两条 Immortal 线的源码选择与 workflow 原有默认值不同。R2S 的 LuCI 分支缺少逐版锁定记录，不能凭编排分支名还原。

## 高频变化与维护重点

下表只统计前后都存在且版本字符串变化的次数。分母是 4、4、8 个间隔。新增与删除另计。版本变动可能由重新打包、ABI 或翻译批次引起，不能直接算成失败次数。

|包|R2S|R5C|x86|迁移策略|
|---|---:|---:|---:|---|
|kernel|4|3|6|按内核配置、补丁、完整 ABI 和签名快照绑定 kmod|
|luci-base|4|2|5|与 luci.mk、翻译、菜单、ACL 联测|
|v2ray-geosite|4|4|5|规则独立更新，锁数据摘要，避免重编工具链|
|luci-app-passwall / passwall2|4 / 4|3 / 3|5 / 4|与 passwall-packages 成组升级|
|luci-app-ssr-plus|3|3|5|与 helloworld、同名核心和 UPX 校验一起测|
|xray-core / sing-box|4 / 2|3 / 3|3 / 5|记录实际 Makefile，防止改错同名包|
|docker、dockerd 各自|未装|3|6|纳入容器功能组|
|containerd / runc / docker-compose|未装|2 / 2 / 0|4 / 2 / 1|检查 Go、模板文件、CLI 与守护进程|
|openlist2 / qbittorrent|3 / 3|2 / 1|4 / 1|按需加入 NAS 版|
|bandix / luci-app-bandix|2 / 2|2 / 2|2 / 2|短期固定版本应有移除条件|
|luci-app-openclash / smartdns|1 / 0|1 / 0|1 / 0|manifest 看不到裸下载的 core、数据和本地脚本变化|

**优先级判断**。高频依赖先管可重放性，低频但会中断构建的依赖先管测试。11-27 到 11-28 R5C 只变了 base-files、SSR Plus 翻译、sing-box 和两份规则，包数相同，分区却由 1100 增至 1200。不能凭包数决定分区大小。R2S 的 lite 含 370 个翻译包，其中 55 个以 -zh-cn 结尾、20 个以 -zh-tw 结尾。只留这两类可减少 295 个翻译条目，节省字节数需另测。

## 落地顺序和回退

1. **先封存**。保留原始标签和 Release，另存清单、编排 SHA、设备参数及可取得的依赖快照。关闭新流水线的自动删版。新仓用独立 runner 工作区，旧仓仍可发版。通过只读历史引用或保留前缀的历史导入保存来源和 LICENSE/COPYING。
2. **x86 影子验证**。先复现 docker-immortal，再同池出 common 与 router。先比较包名版本、内核、启动配置、文件和服务，后测冷构建与增量。禁止用开发版替换稳定版。
3. **接 R5C**。复用 Immortal 适配器，保留 1200 MiB、网卡、无线和现有默认应用。R5C 的 OLED 等可疑项单开裁剪实验。
4. **最后接 R2S**。独立跑 LEDE、opkg、U-Boot、OPP、挂载、风扇和本地包源测试。6.12 先留手动回归入口。旧版配置归档后仍可从 tag 构建。
5. **切换条件**。建议每线至少一次冷编、一次同锁增量、一次保留配置升级。任何必需包、镜像、网口或恢复能力不符，就继续使用旧流水线。确认新仓可恢复旧版后再迁移下载链接和默认入口，旧仓不强制改写历史。

## 证据索引

|附件|口径|
|---|---|
|[releases](releases.csv) · [frequency](frequency.csv) · [changes](changes.csv)|逐版链接、频次、6449 条变化事件。changes 含新增和删除|
|[manifest](manifest.csv) · [buildinfo](buildinfo.csv) · [seed](seed.csv)|各线最新成品包、发布差异配置、远端分支头的主输入。空白表示未出现，n 表示显式关闭|
|[files](files.csv)|三个活跃分支共 118 个文件条目。首父提交日期和换行归一化摘要便于筛查。最后一列仅标注跟踪入口与脚本，0 不代表无引用|
|[sources](sources.csv) · [remote-heads](remote-heads.csv)|入口行号、子目录、来源语句，及 86 个相关 GitHub 仓库在调研时的远端 HEAD 和部分分支。含 Actions、下载链接、vendor 引用及基础 feeds，不能直接当成要 clone 的清单|
|[x86-revisions](x86-revisions.csv) · [x86-providers](x86-providers.csv)|WSL 成功树 50 个 Git 路径、48 个不同仓库。1045 个非 kernel 包均按包名与 ABI 映射到 Makefile、实际路径、APK 字节数和依赖声明。声明含条件，实际选择以解析器为准|
|[精简样本](x86-docker.compact.config) · [离线回放](replay-x86.py)|仅适用于 12-18 的 x86 树，验证方法见两份专题|

WSL 的 ~/oprk/_work 已空，~/x86p2/_work 仍有完整构建。第二轮已从本机 Codex 对话索引及记录核对近期排障过程，并用保留的构建树复核。上游范围覆盖主构建链直接引用和额外基础 feeds，未穷举每个包的 Go、Rust 等传递源码仓库。表格为修改前的快照。没有运行完整编译、启动或实机刷写。
