# P2 标注前的历史 APK 回放

本文“现 lite”指 98d8c6d。标注后已调整部分媒体和下载依赖，见[当前回放](plugin-tiers.md)。

[逐包对账表](x86-size-audit.csv) 包含原清单的 1,046 个包、版本、安装字节、两次选择、候选组与依赖线索。虚拟提供者匹配可能有多个，不能直接认定每个都是必需包。

将 b75b7f0 和 98d8c6d 的 x86 lite（关闭 Docker）选择规则用于同一份 P2 历史清单。对照本地 packages.adb 的版本与 installed-size，用 apk add --simulate --no-network --no-scripts --usermode 在空数据库中核对依赖求解结果。两次都与预期包集合一致。旧包库缺少 irqbalance、oaf、vsftpd 等相关包。下表只比较已有包，不外推到新源码或 ARM 设备，也不含额外放入镜像的文件、压缩率或分区预留。

| 选择 | 包数 | 安装量 MiB |
|---|---:|---:|
| 旧 lite | 966 | 954.003 |
| 现 lite | 899 | 918.313 |
| 合并试删 41 包，仅模拟 | 858 | 552.075 |

## 现 lite 少了什么

跨设备移到 full 的 34 项中，P2 旧 lite 有 27 个对应应用包。共移除 37,423,798 字节，含 27 个 LuCI 应用包（1,310,381 字节，可能自带脚本）、25 个翻译包（65,181 字节）和 15 个程序与工具（36,048,236 字节）。

程序与工具为 npc、homebox、bandix、dufs、ookla-speedtest、openvpn-openssl、nikki、miniupnpd-nftables、openvpn-easy-rsa、pptpd、sqm-scripts、p910nd、etherwake、wifischedule 和 hd-idle。npc 与 nikki 的界面此前已不在旧 lite，单是 npc 就占 12.81 MiB。两个唤醒界面共用的 etherwake 只算一次。

## 为什么有些后台还在

当前从完整清单过滤应用和指定的 full 包，剩余包逐个请求安装。删除应用后，显式请求的后台不会自动消失。还有一部分是其他包需要的依赖，例如 LuCI 需要 uhttpd，SQLite 和 OpenSSL 的 Qt 插件会拉回 Qt6Core、Network 或 Sql。nlbwmon 的采集功能也可以独立于报表页使用。

| 额外试删组 | 包数 | MiB | 需要验证 |
|---|---:|---:|---|
| strongSwan 系列、xl2tpd | 21 | 1.817 | 隧道、拨号与启动脚本 |
| kmod-usb-printer | 1 | 0.022 | USB 打印 |
| libtorrent-rasterbar、libQt6Xml | 2 | 3.871 | 下载器和 Qt 插件 |
| node127、owntone、libffmpeg-full | 3 | 76.002 | Node 脚本、媒体服务与转码 |
| 代理程序 | 12 | 257.679 | 按节点协议验证核心和插件调用 |
| v2ray-geoip、v2ray-geosite | 2 | 26.847 | 规则路径和离线启动 |

合计 366.238 MiB 仅表示 APK 依赖能解出，不能证明功能等效。尤其要核对 tools/assets.py 另行写入的 OpenClash 核心和数据库与代理插件用到的实际路径。上述试删未应用。

建议先分别验证前三组，再检查媒体和代理。Actions 可分别记录显式请求、求解后清单、额外资产、最终压缩镜像大小，按同源同设备同 Docker 选项比较。对需要保留的脚本调用显式列包，避免只依据 APK 反向依赖自动裁剪。
