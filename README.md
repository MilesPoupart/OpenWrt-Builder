# OpenWrt 固件 · NanoPi R2S、R5C 与畅网 P2

OpenWrt Builder 合并了 [OpenWrt_RockChip](https://github.com/MilesPoupart/OpenWrt_RockChip) 的 `LuCI-25.12`、`immortal` 分支和 [OpenWRT_x86_x64](https://github.com/MilesPoupart/OpenWRT_x86_x64) 的 `immortal` 分支。三款设备都可以选 LEDE 或 ImmortalWrt，插件分为 `lite` 和 `full` 两版，Docker 单独可选。

## 选固件与首次登录

用网线将电脑接到路由器的 LAN 口，打开对应的管理地址，使用 **`root`** 登录 LuCI。下表列出各设备的默认固件组合和全新安装时的登录信息。

| 设备 | 默认固件 | 管理地址 | 初始密码 |
| --- | --- | --- | --- |
| NanoPi R2S | LEDE · lite | [192.168.2.1](http://192.168.2.1/) | `password` |
| NanoPi R5C | ImmortalWrt · full + Docker | [192.168.3.1](http://192.168.3.1/) | 留空 |
| 畅网 P2（x86-64） | ImmortalWrt · full + Docker | [192.168.4.1](http://192.168.4.1/) | 留空 |

**管理地址由设备决定，初始密码由系统决定。** 例如，R2S 换用 ImmortalWrt 后仍访问 `192.168.2.1`，密码留空即可。R5C 或 P2 换用 LEDE 时，初始密码为 `password`。切换插件版本或 Docker 选项不影响登录信息。

LEDE 全新安装后，可在局域网内通过 HTTP 或 HTTPS 打开 LuCI。HTTP 不会自动跳转。HTTPS 默认使用自签名证书，浏览器可能提示证书不受信任。HTTP 会明文传输登录信息，请仅在可信网络中使用。

首次登录后请立即设置自己的管理员密码。保留配置升级时，优先使用原来的管理地址和密码。登录信息依据 [LEDE](https://github.com/coolsnowwolf/lede#readme)、[ImmortalWrt](https://github.com/MilesPoupart/immortalwrt/tree/openwrt-25.12#readme) 和本仓的首次启动配置整理，尚待新镜像实机验证。

## 系统 → 固件设置

**备份与恢复** 可以按插件或单个文件选择。展开每组查看实际路径。预选项参考启用标记及与 `/rom` 的差异，刷机前请自己核对。旧的 `/rom` 也可能含有个人配置。

- 日常迁移先选需要的插件配置和 OpenClash 订阅。节点与规则文件可以按需保留。SmartDNS 缓存、OpenClash 核心和旧覆写脚本、系统密码及挂载表均排除。
- SSH 主机密钥、授权公钥、ZeroTier 身份、网络与防火墙配置需单独勾选。身份文件建议只恢复到原设备。恢复网络配置可能改变管理地址。
- 青龙只收录 `/root/ql/db` 和 `/root/ql/config`。请先停止容器。OpenList 的 SQLite 数据库使用快照备份。恢复数据库前请正常停止服务。旧备份中有未合并日志的数据库会跳过。
- 恢复时上传自己的备份，核对预览中的新增和覆盖路径，勾选后确认。仅支持标准短路径 tar.gz，压缩包和所选数据各限 32 MiB，解压总量限 128 MiB。某些旧包需先在电脑上整理。建议先下载一份当前配置，恢复后手动重启。

备份含敏感信息，文件未加密。请在可信网络操作，妥善保存，下载后点「清理临时文件」。请勿将备份上传到公开仓库。

**OpenClash** 默认沿用原 DNS 和分流，只为缺少 User-Agent 的 Provider 补充请求头。「增强」预设启用 SmartDNS、Google Play 国内 IP 直连、UDP 9993 直连和 GEOIP 国内规则解析。也可以逐项切换。保存后在 OpenClash 中重新应用配置。若保留了旧版覆写脚本，请先备份个人设置并确认新版入口仍在。

**网络加速** 显示 fw4 规则、已加载模块、实际卸载连接数和当前 TCP 算法。打开页面后每 15 秒刷新。硬件卸载开关只代表请求，连接数为零时还无法确认硬件是否生效。SQM 或 EQoS 限速异常时，可先关闭卸载再对比。IPv6 全锥形 NAT 还需相应防火墙区域启用 IPv6 地址伪装。

选择软件或硬件卸载、FullCone 和 TCP 算法后，点「应用更改」。TCP 算法只影响路由器本机的新连接。防火墙有待提交改动时，请先在 LuCI 中处理。可恢复上一次应用前的设置。若其他页面已更改相关选项，请重新核对。网络加速不会改写 DNS、SmartDNS 或 OpenClash 配置。

**存储与扩容** 仅支持原始 ext4 第二分区。先备份到其他设备，确认盘尾没有需要找回的数据，再选择下次启动扩容。系统保留分区起点，检查 4K 对齐，将末尾向下对齐至 1 MiB 边界。执行中请勿断电。内核不能立即识别新容量时，按页面提示再重启一次。已有第三分区、独立根挂载、SquashFS 或不支持的布局会跳过。扩容后再次刷机可能重写分区表，请提前备份。

**终端** 可以切换 root 的 Zsh 和 ash，下次 SSH 登录生效。

## lite 和 full 怎么选

日常上网、使用 OpenClash、异地组网或共享硬盘，选 **lite** 即可。需要在路由器上下载文件、运行媒体服务，或使用 PassWall、AdGuard Home 等插件，选 **full**。同一设备、系统和 Docker 选项下，full 包含 lite 的全部功能。

| 用途 | lite 和 full 都有 | full 额外提供 |
| --- | --- | --- |
| 网络代理与 DNS | OpenClash、SmartDNS | PassWall、PassWall 2、Nikki、ShadowsocksR Plus+、AdGuard Home、MosDNS |
| 远程访问与组网 | DDNS、FRP 客户端和服务端、Lucky、EasyTier、ZeroTier | IPsec 服务端、WireGuard 接口配置和原生状态页 |
| 文件共享与下载 | QuickFile 文件管理、Samba4、NFS、CIFS 挂载、OpenList、Dufs、FTP 服务 | qBittorrent、Aria2、阿里云盘 WebDAV、MiniDLNA |
| 流量与设备管理 | Bandix、实时流量统计、网速测试、设备限速、DiskMan、WOLPlus | 计划任务、应用商店、USB 打印共享、Design 主题及设置页 |

两版均支持 SSH 登录和 WinSCP 的 SFTP、SCP 连接，并保留 `fdisk`。需要运行容器时，选择文件名带 `-docker` 的镜像，包含 Docker、Docker Compose 和 LuCI 容器管理页。

### 设备和系统差异

- **R2S、R5C** 的两版都带 CPU 调频。OLED 显示仅用于 R2S full。
- **P2 full** 另有 HomeProxy、OpenVPN 服务端、SQM 队列管理、Transmission、Rclone、硬盘休眠和 nlbwmon 长期流量报表。其他版本也保留 nlbwmon 统计后台。启用 OpenVPN 服务端前，请将示例证书和私钥换成自己的。
- **LEDE** 带 OUI 设备厂商识别。R2S 和 R5C 的 LEDE full 还带 Adbyby Plus 和 VSSR。两套源码的实际 Linux 内核版本见每条发布记录的下载表。

在 Release 的「配套文件」中下载 `installed.manifest`，可以按包名和版本核对实际预装内容。`config.buildinfo` 和 `packages-server.zip` 对应编译组，同组多个版本可能共用软件源，ZIP 里的包不一定全部预装。预装插件仍需按用途配置和启用。

`sha256sums` 使用公开下载文件名。x86 另有根文件系统归档 `rootfs.tar.gz`，刷写整盘请选 `combined-efi` 镜像。

## 下载与识别镜像

打开 [Releases](https://github.com/MilesPoupart/OpenWrt-Builder/releases)，按设备、源码、插件档位和 Docker 选项找到对应的一行。点击 ext4 或 SquashFS 列的链接下载。刷写前请备份配置，并在发布说明里展开 SHA256 校验值核对文件。

同一天的固件合并在一条发布记录中。同一组合再次发布后，表格会指向新的镜像。当天没更新的机型可在更早的发布记录中查找。

例如，`immortal-x86-full-docker-r123456-squashfs-combined-efi-linux6.12.122.img.gz` 适用于畅网 P2，采用 ImmortalWrt、full、Docker、SquashFS 和 UEFI 启动。`r123456` 代表构建记录编号，`linux6.12.122` 是该镜像的内核版本。NanoPi 的镜像名包含 `r2s` 或 `r5c`，两款设备不能混刷。

原仓历史固件可在 [R2S / R5C](https://github.com/MilesPoupart/OpenWrt_RockChip/releases) 和 [x86-64](https://github.com/MilesPoupart/OpenWRT_x86_x64/releases) 下载，插件和登录信息以当时的发布说明为准。

[GitHub Actions 构建说明](.github/workflows/README.md)
