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

首次登录后请立即设置自己的管理员密码。保留配置升级时，优先使用原来的管理地址和密码。登录信息依据 [LEDE](https://github.com/coolsnowwolf/lede#readme)、[ImmortalWrt](https://github.com/MilesPoupart/immortalwrt/tree/openwrt-25.12#readme) 和本仓的首次启动配置整理，尚待新镜像实机验证。

## lite 和 full 怎么选

日常上网、使用 OpenClash、异地组网或共享硬盘，选 **lite** 即可。需要在路由器上下载文件、运行媒体服务，或使用 PassWall、AdGuard Home 等插件，选 **full**。同一设备、系统和 Docker 选项下，full 包含 lite 的全部功能。

| 用途 | lite 和 full 都有 | full 额外提供 |
| --- | --- | --- |
| 网络代理与 DNS | OpenClash、SmartDNS | PassWall、PassWall 2、Nikki、ShadowsocksR Plus+、AdGuard Home、MosDNS |
| 远程访问与组网 | DDNS、FRP 客户端和服务端、Lucky、EasyTier、ZeroTier | IPsec 服务端、WireGuard 管理页 |
| 文件共享与下载 | Samba4、NFS、CIFS 挂载、OpenList、Dufs、FTP 服务 | qBittorrent、Aria2、阿里云盘 WebDAV、MiniDLNA |
| 流量与设备管理 | Bandix、实时流量统计、网速测试、设备限速、DiskMan、WOLPlus | 计划任务、应用商店、USB 打印共享、Design 主题及设置页 |

两版均支持 SSH 登录和 WinSCP 的 SFTP、SCP 连接，并保留 `fdisk`。需要运行容器时，选择文件名带 `-docker` 的镜像，包含 Docker、Docker Compose 和 LuCI 容器管理页。

### 设备和系统差异

- **R2S、R5C** 的两版都带 CPU 调频。OLED 显示仅用于 R2S full。
- **P2 full** 另有 HomeProxy、OpenVPN 服务端、SQM 队列管理、Transmission、Rclone、硬盘休眠和 nlbwmon 长期流量报表。其他版本也保留 nlbwmon 统计后台。启用 OpenVPN 服务端前，请将示例证书和私钥换成自己的。
- **LEDE** 带 OUI 设备厂商识别。R2S 和 R5C 的 LEDE full 还带 Adbyby Plus 和 VSSR。两套源码的实际 Linux 内核版本见每条发布记录的下载表。

具体预装包可在镜像目录的 `installed.manifest` 中查看。预装插件仍需按用途配置和启用。

## 下载与识别镜像

打开 [Releases](https://github.com/MilesPoupart/OpenWrt-Builder/releases)，按设备、源码、插件档位和 Docker 选项找到对应的一行。点击 ext4 或 SquashFS 列的链接下载。刷写前请备份配置，并在发布说明里展开 SHA256 校验值核对文件。

同一天的固件合并在一条发布记录中。同一组合再次发布后，表格会指向新的镜像。当天没更新的机型可在更早的发布记录中查找。

例如，`immortal-x86-full-docker-r123456-squashfs-combined-efi-linux6.12.122.img.gz` 适用于畅网 P2，采用 ImmortalWrt、full、Docker、SquashFS 和 UEFI 启动。`r123456` 代表构建记录编号，`linux6.12.122` 是该镜像的内核版本。NanoPi 的镜像名包含 `r2s` 或 `r5c`，两款设备不能混刷。

原仓历史固件可在 [R2S / R5C](https://github.com/MilesPoupart/OpenWrt_RockChip/releases) 和 [x86-64](https://github.com/MilesPoupart/OpenWRT_x86_x64/releases) 下载，插件和登录信息以当时的发布说明为准。

[GitHub Actions 构建说明](.github/workflows/README.md)
