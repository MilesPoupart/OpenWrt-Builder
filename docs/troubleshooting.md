# WSL 编译排障复盘与迁移门槛

[总览](README.md) · [配置和补丁管理](migration.md) · [增量与冷编译](build.md)

2026-12-31 核对 WSL 中 9 至 12 月 OpenWrt 排障对话、refresh 代码、x86p2 成功树和公开 helloworld dev。以下历史成功指当时的记录。本轮验证单独列出。仓库文件清单以审计时远端为准，新加的补丁在 x86 仓本地工作树。

## 最高优先级：TUIC 重复回归

- 12-07 首次定位，12-08、11、18 重新拉取后再次出现。12-07 和 11 的记录显示去掉无效补丁后单包编译通过。12-18 成功树的 helloworld 为 32847d9，git status 仍有该补丁的本地删除，manifest 和 APK 都是 tuic-client 2.1.0-r1。它不属于 core 仓库自身的修改，重新 clone 或恢复旧快照就会丢失。
- 12-31 本轮再次取 [fw876/helloworld dev 的 3e29e74](https://github.com/fw876/helloworld/tree/3e29e74bea5145eb36058194156cc4eba3d18562/tuic-client)，用实际源码压缩包重放，patch --dry-run -p1 报 can't find file to patch。旧补丁要从 tuic-client/src/main.rs 去掉 Rust feature(ip)，而 2.1.0 已迁到 crates/tuic-client/src/main.rs，也已无该声明。改路径没有意义。
- 已接入 x86 仓 patches/workarounds/tuic-client.py。scripts/immortal.sh 在克隆成功后调用，.github/workflows/build-compose_self.yml 在解包后再检查，覆盖 build-only。只处理 package/community/helloworld/tuic-client。其他版本跳过，同版本源码或补丁摘要变化则停下复核。只删指定文件，不碰 tuic-server、Xray 的 TUIC 功能补丁或其他 Rust 包。
- 本轮实测通过原始失效补丁、二次调用、已修复快照、旧版本、源码摘要变化和补丁内容变化。Shell 语法和 workflow YAML 解析通过。未重新运行 Rust 编译或完整 CI。
- 合仓后注册为 prepare 阶段的 provider 专用规则。仅在选中该来源时执行，核对 tmp/.packageinfo 的实际来源。记录修改前后摘要，缓存键包含规则版本。发现同名新补丁时不得静默移除。上游删除旧补丁且最旧可恢复快照退役时移除规则。R2S、R5C 当前样本均未安装 TUIC，不给其现役脚本复制补丁。

## 网络运行故障

[三台设备的 OpenClash 分流与 x86 的 fw4 状态丢失](openclash-fw4.md) 分开跟踪。前者进入长期功能包，后者跟进发行版官方修复。

## 从历史故障提炼的测试

|时间|故障与证据|合仓处理|
|---|---|---|
|12-08|libidn2 2.3.7 的内部 libunistring.la 在二次链接时遮蔽系统库，改名后首次编译和重链均通过|x86 optional/libidn2-2.3.7-relink.patch。按需启用，触发一次增量链接后检查输出。首次成功不代表增量路径通过|
|12-11|AdGuardHome 声明 golang1.27/host，但替换后的 Go 目录仅有 golang。历史重编成功，原失败未复现|optional/adguardhome-1.0.1-go-host.patch。先检查 provider 和工具链版本。12-18 仍有旧声明却已生成包，不能据此认定原失败原因|
|12-07|ICU 中断后留下三个空 .o，重建后恢复|标记中断任务为 dirty，检查失败包输出并只重建受影响包。不可用通配符清空共享下载，也不要给 xray-plugin 等未完成包盲加补丁|
|11-28|LEDE 的 gettext-full 强加 -std=gnu23，GCC 13.3.0 不接受；改成 gnu2x 后通过|检查实际编译器能力及配方，必要时引用个人修复分支的对应提交。避免覆盖支持 gnu23 的工具链|
|11-28|dufs 新配方与 LEDE Rust 规则不兼容，原 feed 的 0.45.0 编译成功。Bandix 一度出现 null 版本|保留 dufs 来源选择；解析阶段拒绝空版本、null 和无效下载。Bandix 的短期固定已撤销|
|11-27|R5C 的 OpenList 在历史对比中增大约 52 MiB，原 1100 MiB 根分区不足|保留 1200 MiB，预检实际安装树加 overlay 的容量。单列增长最大的包和预置数据|
|10-24 至 12-08|mac80211 先遇 netns_immutable 字段变化，再遇 sk_requests_wifi_status 重复定义。12-08 对话确认新上游已修后者|每次 kernel refresh 增加 mac80211 编译；已上游化的修复只保留回归测试|
|10-24|NFS 缺 krb5.ko，Panfrost 漏 shmem helper。WSL lede/fix 有 607bf057f 和 3ecbb53c6|检查选中分支实际模块归属和依赖，检查内核模块成包。不可假设 master 已包含本地 fix 的提交|
|10-18 至 21|Argon 内置设置与旧插件、翻译冲突。重跑时还遇 config.buildinfo 缺失|单一 provider，重做索引时隔离旧 APK。制镜像时重新核验 make diffconfig 的输出|
|10-08 至 09|Mihomo 的 UPX 宿主路径错误，containerd 遗漏 go:embed 资源|按实际 Makefile 检测 host 工具和模板，不对新配方无条件 sed|
|09-25 至 26|LEDE 源码版 naiveproxy 依赖 GN；x86 使用另一 provider。netspeedtest 所依赖的 python3-pkg-resources 在部分 feed 已消失|按 provider 和依赖可用性执行；GN Result 旧补丁不重新启用，保留 HOSTCXX 检查|

两份 optional 补丁本轮对 12-18 的实际 packages 配方执行 git apply --check 通过，未写入 runner。合仓时把 optional 中每一项单独映射到功能、来源、锁版本、验证和退场条件。

## refresh 工作树清理记录

两轮按 WSL 文件系统可用字节差值共回收 15,170,293,760 字节，约 14.13 GiB。只处理 /home/miles/immortalwrt 与 /home/miles/lede 的生成内容。

- ImmortalWrt 6.12.124 的五个目标结果为 refreshed，无跳过。删除前核验 2,861 个工作副本补丁都能在 target/linux 找到相同内容。清理工作树、旧 6.12.119/121 展开目录、mac80211 临时展开、包元数据和可重下载的压缩包。
- 两仓清理了自动生成的 Kconfig 工具和对象、staging_dir 的宿主检查与目标元数据。LEDE 原本没有 build_dir。下次 refresh 会重新下载需要的内核并重建准备文件。
- 350 份早期数字日志按原目录归档为 ~/immortalwrt/tmp/kernel-update/refresh-logs-before-6.12.124.tar.gz，逐项核对 SHA-256 后清理原日志。保留本次结果、旧失败信息、备份、诊断小样及 .rej。
- 保留两个仓库的 Git 历史、分支、.config、.config.old、feeds 和独立更新脚本。LEDE 的 feeds/helloworld 仍有未提交的 gn/Makefile 与 050-fix-result-fallback-converting-constructor.patch。两仓主工作树干净，ImmortalWrt 更新工具 dry-run 仍识别五个目标。x86p2 成功编译树保留用于回放。
- 后续建议 refresh 成功后按本次生成目录逐个清理，失败或有未回写补丁则保留现场。日志与备份移到仓库 tmp 之外，避免将来 make clean 或清空 tmp 一并丢失。这里统计的是 WSL 内部可用空间，未压缩 Windows 侧 VHDX。
