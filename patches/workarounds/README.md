# 临时编译修复

feeds.py 在索引前处理临时依赖。ImmortalWrt 缺少版本化目录且 golang 确认为 1.27 时，将 AdGuardHome、cloudflared、tailscale、telegraf 的 golang1.27/host 改为 golang/host。LEDE 缺少 luci-app-xupnpd 时，只去掉 luci-app-msd_lite 配方的该声明，保留 msd_lite 和 rtp2httpd。只修改摘要匹配的旧声明。声明消失或提供者恢复时跳过，旧声明仍在但摘要变化则中止复核。上游修复后移除对应条目并运行 verify。

LEDE 单独调用 fix-python-package-compat.py。两套源码共用 tuic-client.py。它接收 OpenWrt 源码根目录，在准备好社区包后检查。只移除指定 SHA-256 的旧补丁，要求 TUIC 2.1.0 的 PKG_HASH 同时匹配。上游删除补丁后自动跳过。若有同名新补丁，先人工核对，不要更新摘要来强制删除它。退场时同步删除 tools/build.py 中的调用点。

optional 下的补丁默认关闭。它们修改的是 packages feed 的构建配方，不要放入上游包的 patches 子目录，也不要自动遍历本目录。仅在独立构建树的 customfeeds/packages 下对单个文件先运行 git apply --check，再按需要应用并重新生成元数据。

|补丁|启用条件|验收与撤销|
|---|---|---|
|libidn2-2.3.7-relink.patch|2.3.7-r1 的内部 libunistring.la 与外部 -lunistring 冲突|清该包后编译并触发二次链接。内部应使用 libunistring-compat.la，外部仍链接系统库。上游修复或不再复现后停用|
|adguardhome-1.0.1-go-host.patch|1.0.1-r2 声明 golang1.27/host，替换 Go 后缺少该 provider，且 golang/host 确实能满足源码版本|检查 host Go 版本和实际依赖图，单包重建。官方 provider 恢复或配方修正后停用|

这两份备用补丁仅在 12 月 18 日构建树的配方上做了应用检查。启用或撤销都应更新锁摘要并使旧包缓存失效。

## Kconfig 和其他来源适配

[复核结果](../../docs/kconfig-fix.md) · [排查记录](../../docs/kconfig-cycles.md)

|文件|生效点|退出条件|
|---|---|---|
|kconfig.py 中的 IPSEC|两个来源的 Lienol IPsec 应用|上游不再按子模块反向选择 minimal，双遍结果稳定后撤掉对应 rewrite|
|kconfig.py 中的 DOCKER 和 ECM|LEDE 独立树，索引前|分别验证 dockerd、两个 Docker 前端和非目标 QCA 依赖不再形成循环。仅在新工作树撤销，不在缓存上叠加反向修改|
|kconfig.py 中的 GENERATOR|ImmortalWrt 的 scripts/package-metadata.pl|上游修复虚拟提供者循环或单向处理互斥时逐项退场。变更时复核菜单和包管理器仍能阻止同时安装两个实现|
|lede.sh|原适配器结束后，索引前|mt76 已提供 USB 选项或默认 libssh 已满足要求后分别移除。仅对全新树运行一次|
|immortal.sh|原适配器结束后，索引前|UPX 宿主安装、调用路径已统一后移除。旧 containerd 的 GO_PKG_INSTALL_EXTRA 替换没有命中锁定配方，现为 GO_PKG_INSTALL_ALL:=1，已撤销空操作|

临时脚本按文件名显式调用，不扫描目录。调整适配时更新对应调用与验证记录。锁定源码变化后不应机械刷新摘要。先在独立目录撤下对应分支，重新准备、核对循环数量和最终选择，再决定是否保留。长期的工具检查、设备覆盖、OpenClash 不随补丁撤销。fw4 运行时故障继续跟进上游发行，未引入本地规则覆盖。

## LuCI 菜单

luci-menu/openvpn-server.py 仅修正 Lienol 20250227-r2 的 conffiles 名称，匹配控制器和默认文件，保留默认禁用。上游修正后自动跳过，更新锁验证后删除该文件和 scripts/lede.sh、scripts/immortal.sh 的调用。旧脚本删除默认配置造成的缺页直接在脚本中纠正。TaskPlan 的系统菜单归类属于长期偏好，见 scripts/luci_menus.py。nlbwmon 是选包问题，无需打补丁。
