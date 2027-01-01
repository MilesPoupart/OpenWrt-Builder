# Kconfig 循环依赖排查

这里保留修复前的对照实验。[正式修复和验证](kconfig-fix.md)采用更窄的适配，未取消提供者别名。下文复现命令仅适用于修复前的树。原排查只做诊断。未修改配方、源码锁、设备种子或生产构建入口。以下计数以 `recursive dependency detected!` 为单位，一条环可以包含多个符号。不能按 `symbol` 行数计数。

## 结论和验证边界

使用 [Git 锁](../locks/git.json) 在 WSL 重新准备 LEDE R2S lite 和 ImmortalWrt x86 docker。另在 12 月 18 日的 x86 成功树复现。前一轮四组的计数见[首轮验证](verification.md)。本轮没有可供比较的旧 LEDE 完整构建树，不能据此断言 LEDE 的问题出现于哪次提交。

Kconfig 扫描所有可见软件包的依赖表达式，未启用的包和其他平台的包也可能参与。`scripts/config/conf` 在本次诊断下仍返回 0，配置文件仍可生成。配置一致只能说明这份输入下的选择未改变，不能保证切换包、改平台或重新装包仍然正确。

### 两套源码共用的 IPsec 问题

[来自 Lienol 的配方](../scripts/lede.sh) 放入 `package/community/luci-app-ipsec-server/Makefile`。第 15–19 行先选 strongSwan 和 OpenSSL 模块，又在 KDF、OpenSSL 或 wolfSSL 任一模块启用时选择 strongswan-minimal。minimal 回选 LEDE 的 kdf，或 ImmortalWrt 的 openssl。因此报告出现的不同插件指向同一条件。两组都实际选中了 IPsec 和 minimal。

先试把应用对 minimal 的条件依赖改为直接依赖，保留其他模块。配方原本就选中了 OpenSSL，当前选择下对应条件成立。若准备落地，应只改这一份应用配方，覆盖应用关闭、模块化和其他加密后端的回归，不能全局删除 strongSwan 模块。

### LEDE 的另外四组

- `package/feeds/packages/dockerd/Makefile` 第 36 行起通过 `+uci-firewall` 选择提供者。firewall 和 firewall4 都提供它。LEDE 对旧 firewall 的传递依赖生成 `depends on !(PACKAGE_firewall4<PACKAGE_dockerd) || PACKAGE_iptables`。判断 dockerd 是否可选时又引用 dockerd。两个 LuCI 前端 luci-app-docker 和 luci-app-dockerman 分别继承该表达式，合计 3 组。R2S lite 没有选这三个包，Docker 版需要重点验证。当前构建器强制要求 firewall4，可按 LEDE 范围测试明确依赖 firewall4。不要改 fw4 的运行脚本。
- 第 4 组是长环。按诊断顺序，iptables ← ip6tables ← strongswan-mod-updown → strongswan ← luci-app-ipsec-server → kmod-ppp ← kmod-qca-nss-drv-l2tpv2 → kmod-qca-nss-drv ← kmod-qca-nss-ecm → iptables。箭头从依赖或选择者指向目标。IPsec 经 xl2tpd、ppp-mod-pppol2tp、kmod-pppol2tp 引入 PPP 约束。`package/qca/qca-nss-ecm/Makefile` 第 33 行按 iptables 条件选 iptables-mod-physdev，生成 `depends on !(PACKAGE_iptables) || PACKAGE_iptables`。即便是条件与自身的组合，图上仍有引用。单独移除这条边后仍有另一条环，详见下文。建议只在非 Qualcomm 构建中隔离 ECM 配方，保留 PPP、IPv6、iptables 和 IPsec。

### ImmortalWrt 的另外八组

|组数|源头及成因|当前 x86 影响与处理方向|
|---|---|---|
|1|OpenWrt-nikki 的 mihomo-alpha 和 mihomo-meta 均在各自 Makefile 第 40 行声明对方为 CONFLICTS，生成互相检查对方是否为 y 的 depends on|已选 meta。验证单向互斥或只引入稳定版，仍须禁止两个实现同时安装|
|1|helloworld 的 luci-app-ssr-plus 条件依赖虚拟名 mihomo。helloworld/mihomo 和 Nikki 两个实现都参与解析。生成的架构条件包含对 SSR Plus 自己的比较|SSR Plus 与 mihomo-meta 均已选。明确指向当前已选实现可消环，但会失去自由切换提供者的能力。与 OpenClash 自带的 clash_meta 文件分开看待|
|1|luci-app-weechat 依赖 weechat，候选 minimal/full 经 WEECHAT_PERL 继承 !arc 条件|当前未选。可验证明确选择 minimal，保留 full 需求时不应硬绑|
|5|luajit 有 !riscv64 限制，luajit2 又 PROVIDES luajit。dnsdist、dnsdist-full、snort3、knot-resolver 和经 snort3 继承的 openappid 均生成包含自身的条件|当前未选。不要删除 luajit2 或放宽 RISC-V 限制。优先观察上游元数据生成器修正，或只在固定目标显式选择实现|

自引用的共同位置是 `scripts/package-metadata.pl` 中的 `mconf_depends`。生成器先用候选提供者和当前包的三态值比较决定 select，再把提供者的限制递归传回当前包。例子是 `depends on !(PACKAGE_luajit2<PACKAGE_dnsdist) || !riscv64`。只看原始 Makefile 搜索“自己依赖自己”容易漏掉这类环。不要全局删除比较或传递检查，否则可能让不支持的架构也选中软件包。

## 逐步对照

复制 `tmp/.packageinfo` 到临时目录，调用每棵树自己的 `scripts/package-metadata.pl config`，让 `scripts/config/conf` 从同一个输入重新解析。每列操作在上一步基础上累加。对照实验会临时缩减提供者和修改冲突声明，不能直接当成生产补丁。

|LEDE 操作|环数|R2S lite 首次解析相对原始种子生成结果的变化|
|---|---:|---|
|原样重放|5|与 make defconfig 一致|
|直接依赖 strongswan-minimal|4|新增 strongswan-mod-kdf|
|dockerd 指向 firewall4|1|仍只新增 kdf|
|移除 ECM 中对 iptables-mod-physdev 的条件依赖|1|环改经 kmod-tls、OPENSSL_KTLS、libopenssl、luasec、knot-resolver、libprotobuf-c、libunbound、libreswan 回到 iptables|
|排除非目标的 qca-nss-ecm 配方|0|新增 kdf 和 shadowsocksr-libev-ssr-check|

**LEDE 需要优先处理。** R2S 原始种子首次解析已经选中 strongswan-minimal 和 luci-app-vssr，但没有选中前者直接选择的 kdf、后者直接选择的 ssr-check。将第一次输出再次输入原始 Kconfig，恰好这两个包从 n 变成 y，第三遍与第二遍一致。消环后的首次输出与原来第二遍逐字节一致。说明初次配置存在不稳定性。尚未检查后续 make 是否自动补齐，不能断言历史镜像缺包。

|ImmortalWrt 操作|剩余环数|
|---|---:|
|原样重放|9|
|直接依赖 strongswan-minimal|8|
|仅保留 meta 对 alpha 的冲突声明|7|
|SSR Plus 指向 mihomo-meta|6|
|LuCI WeeChat 指向 weechat-minimal|5|
|暂时取消 luajit2 提供 luajit 的别名|0|

新旧两套 x86 的每一步均与对应原 .config 逐字节一致。这里的 luajit2 和 Mihomo 改动仅用于证明成因，保留模块、可选实现以及包管理器冲突检查仍是正式方案的要求。

## 复查命令

在 Builder 根目录运行，TREE_LEDE 与 TREE_IMM 分别指向已经 prepare 完成的 R2S 和 x86 源码目录。仅对可信源码树运行。使用原始种子才能观察初次解析差异，直接传入已展开的 .config 会跳过该阶段。

```sh
python3 tools/build.py config --group lede-rockchip > "$HOME/r2s-audit.seed"
python3 docs/replay-kconfig.py lede "$TREE_LEDE" --seed "$HOME/r2s-audit.seed" --verbose
python3 tools/build.py config --group lede-rockchip --preset variants > "$HOME/r2s-docker-audit.seed"
python3 docs/replay-kconfig.py lede "$TREE_LEDE" --seed "$HOME/r2s-docker-audit.seed"
python3 docs/replay-kconfig.py immortal "$TREE_IMM"
```

工具按本次锁定配方匹配元数据，遇到不同内容应先复核。每次试验输出首遍差异与再解析差异。末轮要求零循环、再次解析稳定、与未改元数据的第二遍结果逐字节一致。R2S 的 variants 种子启用 Docker，在同一 R2S 元数据上也复现 5 → 4 → 1 → 1 → 0，最后与该种子的原始第二遍输出一致。没有编译 Docker 或验证实际安装。

## 落地顺序

1. 为所有主力构建增加两遍解析一致性检查，打印变化符号与其直接选择者。先处理 LEDE 的非目标 ECM 和 IPsec。不要简单屏蔽日志，也不要自动无上限重复 defconfig。
2. 按发行版拆开适配。LEDE 单独评估 dockerd 的 firewall4 依赖。ImmortalWrt 评估 Mihomo 稳定版和候选实现策略，未选的软件包优先跟踪上游。所有改动放临时修复层，按配方版本、目标与摘要限制适用范围。
3. 复核两套源码三台设备的初始种子、第二遍差异和新增循环。检查 Docker 版与精简版的实际安装清单，并验证 IPsec、VSSR、Docker 网络和 Nikki。现阶段没有编译或刷机结论。
