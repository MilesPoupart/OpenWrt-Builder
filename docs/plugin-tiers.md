# 两档固件与独立 Docker 选项

[完整应用表](plugin-apps.csv) · [48 组 Kconfig 验证](tier-matrix.csv) · [选包规则](../profiles/targets.json) · [标注前的安装体积](x86-size-audit.md)

## 已确认的 34 项

下面的决定只适用于对应平台已有的插件。全设备共同应用由 28 增至 42 个，Rockchip 另有 CPU 调频。LEDE 还保留 OUI，LEDE Rockchip full 另有 Adbyby Plus 和 VSSR。Docker 维持独立开关，默认开启的设备仍为 ImmortalWrt R5C 和 P2。

| 安装范围 | 应用 |
|---|---|
| 两档 15 项 | autoreboot、bandix、commands、cpufreq（仅 Rockchip）、diskman、dufs、eqos、filetransfer、netspeedtest、onliner、poweroffdevice、pptp-server、ramfree、upnp、wolplus |
| 仅 full 14 项 | adbyby-plus、design-config、hd-idle、ipsec-server、nlbwmon、oled（仅 R2S）、openvpn-server、sqm、store、taskplan、uhttpd、usb-printer、wifischedule、wireguard |
| 两档均排除 5 项 | filebrowser、filemanager、guest-wifi、mwan3、wol |

四列应用表按源码和架构给出并集，OLED 是 R2S 例外。下表按设备计数，均不计 Dockerman。

|设备|LEDE lite|LEDE full|ImmortalWrt lite|ImmortalWrt full|
|---|---:|---:|---:|---:|
|R2S|44|67|43|64|
|R5C|44|66|43|63|
|P2|43|80|42|79|

## 后端、管理和体积

- 安装 Dropbear 并检查 SCP 与 SFTP 子系统，保留 OpenSSH SFTP 客户端和服务端。fdisk、terminfo、libfdisk、libblkid、libsmartcols、libuuid、libncurses 在配置和最终清单分别检查。两套源码均由 libncurses 提供 libncursesw，清单允许 ABI 数字后缀。DiskMan 同时检查 parted、smartmontools 和 wipefs。
- 两档保留 bandix、dufs、pptpd、miniupnpd-nftables、etherwake、homebox、ookla-speedtest、iperf3。删除普通 WOL 不影响 WOLPlus。LEDE Rockchip 合并配置的普通 WOL 仍可能为 m，ImageBuilder 显式排除它和翻译，并检查实际 manifest。MWAN3、辅助页面和 FileBrowser 后台也在排除列表。
- lite 不再显式要求 Node、owntone、libffmpeg-full、libQt6Xml、rblibtorrent、libtorrent-rasterbar 和 luci-lib-chartjs。其他包声明需要时 APK 可以重新安装。外部脚本动态调用不在依赖解算范围。未裁剪代理核心、地理库或原有语言范围。
- 两档共享包池。应用、翻译和明确排除的服务按镜像筛选。成品清单必须符合 ImageBuilder 的预期清单。同批同设备同 Docker 状态时，还会校验 full 包含 lite 全部包名。

## 长期配置及临时修复

- 统一公共配置放在 config/common.config，源码共有项放在 config/lede.config 或 config/immortal.config，其余保留在对应源码和架构的文件。冲突项直接报错。由清单统一控制的包不再重复写进四套种子。配置符号行从 2459 行降至 1793 行。两套源码的语言选择未更改。
- TaskPlan 属于长期菜单偏好。scripts/luci_menus.py 把父项和 scheduled、startup、log 一并移至 admin/system/taskplan。构建检查实际 JS 视图文件。
- nlbwmon 两档均保留统计后台。旧 P2 缺少独立应用，P2 full 要求 luci-app-nlbwmon 与 luci-lib-chartjs，核对 admin/services/nlbw/display。旧设备的现状不会自动改变。
- OpenVPN Server 仅 P2 full。旧脚本删除了控制器检查的 UCI 文件，现在保留默认关闭的文件。上游配方对 conffiles 的路径拼写错误，临时修复放在 [luci-menu](../patches/workarounds/luci-menu/openvpn-server.py)。锁定版本附带示例证书和服务端密钥，启用前使用设备独有的证书与私钥，不要沿用样例。
- Argon 的锁定版本自带设置页。Design 的主题和设置页仍为两个包，仅 full 一起安装。

## 验证范围

WSL 在锁定提交上分别准备四个 variants + both 池，复查两套源码各三台设备的 24 份选包结果、菜单和两档包含关系。48 组覆盖 8 种设备分组、lite / full / variants 和 Docker 关 / 开，32 份不同种子各解析两遍。四组缺失依赖警告和循环均为零。抽取源码共享配置前后 48 组解析摘要一致。这一对照针对相同的新分档，不代表更改插件前后固件相同。

[历史 P2 回放](replay-x86.py) 用旧仓公钥、索引及相同版本模拟 APK 安装。恢复勾选后 lite 为 939.4 MiB，按需解算可选依赖后减少约 79.9 MiB。

|组合|包数|估算安装占用 MiB|
|---|---:|---:|
|lite|925|859.5|
|lite + Docker|932|1104.1|
|full|1031|1167.9|
|full + Docker|1038|1412.4|

旧清单缺少 irqbalance、kmod-oaf、vsftpd 和 FileTransfer、IRQBalance、OAF、vsftpd 的 LuCI 包。full 还缺 nlbwmon 与 WireGuard 页面及 Design 主题。旧仓回放只能核对已有包，不能用来预测 ARM 或压缩镜像体积。新源码的完整编译、ImageBuilder 安装和实机登录仍需实测。
