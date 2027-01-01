# 两档固件与独立 Docker 选项

[P2 安装体积与后端审计](x86-size-audit.md) · [35 项旧版取舍和两源差异](lite-audit.md) · [四组插件对照](plugin-apps.csv) · [48 项配置回放](tier-matrix.csv) · [选择规则](../profiles/targets.json)

## 建议与取舍

任一台设备有配置、启用、运行或挂载证据，对应插件就进入全部设备的 lite。full 继承同一组必装项。仅安装或配置与出厂值相同且未运行，不单独作为必装依据。进程可能来自默认自启，按保留原则计入。此策略决定装包，不复制私有配置，也不要求每台设备启用全部服务。Docker 继续单独选择。

共同必装清单在 profiles/targets.json 的 base_apps。新仓在配置和成品检查阶段同时核对管理插件、base_packages 与 required_backends。nlbwmon 以后台服务纳入，保留 Argon 主题。逐机证据保存在本地，生成本地复核页时检查有证据的应用是否在四组中都进入两档。

- 两档必保 28 个 LuCI 应用，其中 26 项来自使用并集，另保留防火墙与软件包管理。共同清单包括 OpenClash、SmartDNS、ARP 绑定、DDNS、DDNSTO、EasyTier、ZeroTier、Socat、微信推送、Watchcat Plus、QuickFile、ttyd、防火墙和软件包管理。原先 x86 另行要求的 9 项现已全部归入 full。
- 共同清单还包括 CIFS、Samba4、NFS、vsftpd、FRP 客户端和服务端、Lucky、易有云、OpenList2、Netdata、vlmcsd、IRQBalance、OAF 和 wrtbwmon。某些应用先前已由部分平台选中，现在统一要求。
- full 额外保留备用代理前端、下载及媒体等扩展。同架构共用 full_apps 和对应架构的扩展表。LEDE 使用 source_base_apps 保留 OUI，另用 source_full_apps 记录两项 Rockchip 专属扩展。
- Docker 独立选择。默认只对 ImmortalWrt R5C 与 x86 开启。enabled、disabled 覆盖默认，both 在同一个包池内各生成一份。包含 Docker 的镜像检查 docker、dockerd、containerd、runc、docker-compose、luci-app-dockerman。不带 Docker 的镜像排除这些包、LuCI Docker 库和对应翻译。此选项只控制镜像装包，升级前仍需备份容器数据。
- 两档从同一包池按清单选 LuCI 应用，同时移除对应翻译与指定服务。ImageBuilder 默认包也按同一规则过滤。共享库、独立命令行核心及内核模块可能仍由其他包保留。不会自行关闭其他服务或清空升级配置。切换到 lite 前，先核对 full 独有功能。

## 配置验证

从四个 variants + both 池各取一份配置，用 tmp/.packageinfo 确认实际包名，过滤出解析后为 y 的 luci-app-*，再执行装包筛选。Rockchip 使用 R2S + R5C 合并池。以下数量不计独立的 Dockerman。表中短横线表示该池未选中，不能据此认定上游缺包。

|源码与架构|lite|full|
|---|---:|---:|
|LEDE Rockchip|29|68|
|ImmortalWrt Rockchip|28|65|
|LEDE x86|29|85|
|ImmortalWrt x86|28|84|

48 项覆盖 8 种设备分组、lite / full / variants 和 Docker 关 / 开。重复种子共享回放，26 份不同种子均经两遍解析。四组准备日志中的缺失依赖警告为零。以前的 actions-matrix.csv 记录三档时期的验证。新结果以 tier-matrix.csv 为准。

## 旧 x86 软件包仓离线模拟

[APK 回放工具](replay-x86.py) 使用旧仓公钥、索引及固定的基础包，关闭网络与脚本，逐项核对解算后的包名和版本。AriaNg 会拉回 aria2，精简时一并移除。

|组合|包数|估算安装占用 MiB|
|---|---:|---:|
|lite|899|918.3|
|lite + Docker|906|1162.9|
|full|1039|1168.0|
|full + Docker|1046|1412.6|

以上仅为旧仓能提供的子集。旧 manifest 缺少 luci-app-irqbalance、luci-app-oaf、luci-app-vsftpd 以及 irqbalance、kmod-oaf、vsftpd，full 还缺少 FileTransfer、MWAN3、nlbwmon 管理页、OUI 与 WireGuard 状态页。以上模拟不能作为新版完整装包验收。尤其需要核验 Rockchip 的分区余量，x86 模拟不能外推到 ARM。

旧仓同档开关 Docker 相差 7 包，约 245 MiB。实际新包池还会受依赖、翻译和文件系统影响。此表不能预测压缩镜像大小。正式构建使用 ImageBuilder 的 manifest 与成品安装清单逐包核对。同批同设备同 Docker 选项产出两档时，自动检查 full 包含 lite 全部包名。首次完整编译、两套系统的镜像可启动性和服务实测仍待验收。
