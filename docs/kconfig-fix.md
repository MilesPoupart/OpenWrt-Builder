# Kconfig 修复及配置一致性

[32 行验证结果](kconfig-matrix.csv) · [修复前诊断](kconfig-cycles.md) · [临时修复与退出条件](../patches/workarounds/README.md) · [文件迁移表](file-mapping.md)

## 正式方案

长期保留 [解析检查](../tools/verify_config.py) 和 [关键选择检查](../tools/build.py)。配置生成后用同一源码树的 scripts/config/conf 再解析一次，输出到临时文件，检查退出码、错误文本和两次完整结果。发生循环、选择丢失或二次输出漂移时停止。增量复用和只出镜像前也检查。完整编译后再检查一次才登记成功池。不会自动用第二遍覆盖第一次输出。

[临时补丁](../patches/workarounds/kconfig.py) 在替换包来源之后、生成 feeds 索引之前执行。只匹配两套已锁定的源码及 Rockchip 和 x86。对上游原文或已应用结果核验 SHA-256。内容变化时中止，先检查上游是否已修复。每次改动都参与编译池指纹。

|范围|实际修改|保留的行为|
|---|---|---|
|两套源码|IPsec 应用直接依赖 strongswan-minimal，移除对其子模块的条件回指|保留 OpenSSL、XAuth、IPsec 和各来源的模块集合|
|LEDE|dockerd 明确依赖 firewall4，隔离 QCA NSS ECM Makefile，原文保存在同目录 Makefile.builder-disabled|只处理当前非 Qualcomm 目标。不修改 fw4 运行时或关闭 iptables、PPP|
|ImmortalWrt|仅在生成 Kconfig 时过滤指定包自引用且在 arm64 和 x86-64 恒满足的传递架构条件。Mihomo 只生成单向菜单互斥并额外检查双选|保留 LuaJIT 和 WeeChat 的候选实现及直接架构限制。没有删除任何 Mihomo 包或更改 APK 的双向冲突声明。当前 SSR Plus 使用已验证的 mihomo-meta|

原诊断曾试验取消 luajit2 别名、固定 WeeChat 变体。这些操作没有进入正式构建。旧 [replay-kconfig.py](replay-kconfig.py) 仅复现修复前的实验。当前仓请用 [check_matrix.py](../tools/check_matrix.py)。

## 测试方法和结果

1. 在独立 WSL 目录，用相同锁定依赖准备四个原始编译组，保留未修复的包元数据。复制原 Config.in，将其中的 tmp/.config-package.in 引用换成冻结副本的绝对路径。记录旧版第一次、第二次输出。
2. 应用修复并重新构建配置元数据。对每份输入比较修复后的第一次、第二次及旧版第二次输出。旧版第一遍的变化另记在 old_drift。
3. 再从干净目录准备四组，验证实际脚本调用顺序。三个主力配置种子均删除 SSR Plus 中选 Rust 时失效的 Libev 和 NONE 客户端与服务端、选 Xray 时失效的 V2ray 和 NONE_V2RAY。保留 ShadowsocksR 选项。实验 LEDE x86 没有同样的最终选择，不套用。对照精简前后的完整配置摘要。

|源码及设备|原循环数|修复后|lite / common 的 y 符号|docker / variants 的 y 符号|
|---|---:|---:|---:|---:|
|LEDE R2S|5|0|1235|1269|
|LEDE R5C|5|0|1236|1270|
|LEDE R2S + R5C|5|0|1236|1270|
|LEDE x86|5|0|1447|1480|
|ImmortalWrt R2S|9|0|919|932|
|ImmortalWrt R5C|9|0|920|933|
|ImmortalWrt R2S + R5C|9|0|921|934|
|ImmortalWrt x86|9|0|1100|1106|

32 种选择对应 16 个不同的输入。相同输入只解析一次。所有结果均稳定且与各自旧版第二次结果一致。旧 LEDE 三种 Rockchip 组合首次缺少 strongswan-mod-kdf 和 shadowsocksr-libev-ssr-check，修复后首遍即选中。LEDE x86 和两种架构的 ImmortalWrt 未观察到首遍漂移。

计数为 PACKAGE_ 开头且取值 y 的符号，包含软件包内部选项，不能等同于实际安装包数量。不同设备、发行版和 Docker 版本允许配置不同。lite / common 及 docker / variants 各自共用编译输入，装包清单在制镜像时区分。

## 复核

在 Linux 下对已经准备的任一组执行以下命令。TREE 为相应 prepare 输出的源码树。可选 --before 指向修复前保存且引用未修复包元数据的 Config.in，否则只检查当前配置。

```sh
python3 tools/build.py prepare --scope all --preset variants --group lede-rockchip
python3 tools/check_matrix.py lede-rockchip "$TREE"
python3 -m unittest discover -s tests -v
```

同一方法适用于 lede-x86、immortal-rockchip 和 immortal-x86。每次 prepare 都会建立独立目录，注意剩余空间。

## Actions 复验

[复验明细](actions-matrix.csv) 保留四组验证树的 32 种配置。每行的缺失依赖数来自所属组准备日志，四组均为零。所有配置无循环且二次解析稳定。相对上表，ImmortalWrt 16 份摘要相同，LEDE 16 份只多了 ustreamer 与 luci-app-ustreamer 两行未选中声明，启用及模块选择均不变。

LEDE 直接使用锁定 packages 的 ustreamer 6.67，依赖 kmod-video-core，取消同版本跨源覆盖。msd_lite 与 ImmortalWrt 四个 Go 配方见[临时修复](../patches/workarounds/README.md)。未执行完整编译、打包、启动或升级测试。
