# 两档固件与独立 Docker 选项

[四组插件对照](plugin-apps.csv) · [48 项配置回放](tier-matrix.csv) · [选择规则](../profiles/targets.json)

## 建议与取舍

把有配置、运行或挂载证据的功能列为保留候选。多设备共用的联网和管理功能优先进入两档。单设备的存储及重服务先放 full。只看到进程可能是默认自启，只看到安装也不能排除按需使用。无需常驻进程的管理工具、网卡驱动和应急功能不按进程数裁剪。

- 两档必保 14 个 LuCI 应用。包括 OpenClash、SmartDNS、ARP 绑定、DDNS、DDNSTO、EasyTier、ZeroTier、Socat、微信推送、Watchcat Plus、QuickFile、ttyd、防火墙和软件包管理。x86 另要求 Bandix、Dufs、文件管理、测速、在线用户、关机、内存释放、TaskPlan 和 WolPlus。
- full 保留 lite，增加 OpenList2、Netdata。x86 full 还要求 CIFS、Samba4、FRP 客户端和服务端、Lucky、易有云、vlmcsd，以及下载、媒体和存储扩展。完整列表见 profiles/targets.json 的 x86_full_apps。其余扩展按各自种子和依赖解析，未强制两套源都安装同一个代理前端。
- Docker 独立选择。默认只对 ImmortalWrt R5C 与 x86 开启。enabled、disabled 覆盖默认，both 在同一个包池内各生成一份。包含 Docker 的镜像检查 docker、dockerd、containerd、runc、docker-compose、luci-app-dockerman。不带 Docker 的镜像排除这些包、LuCI Docker 库和对应翻译。此选项只控制镜像装包，升级前仍需备份容器数据。
- 两档是装包策略，部分精简通过排除 LuCI、翻译与指定服务实现。共享库、独立命令行核心及内核模块可能仍由其他包保留。不会自行关闭其他服务或清空升级配置。切换到 lite 前，先核对 full 独有功能。

## 配置验证

从四个 variants + both 池各取一份配置，用 tmp/.packageinfo 确认实际包名，过滤出解析后为 y 的 luci-app-*，再执行装包筛选。Rockchip 使用 R2S + R5C 合并池。以下数量不计独立的 Dockerman。表中短横线表示该池未选中，不能据此认定上游缺包。

|源码与架构|lite|full|
|---|---:|---:|
|LEDE Rockchip|40|57|
|ImmortalWrt Rockchip|37|53|
|LEDE x86|45|74|
|ImmortalWrt x86|42|77|

48 项覆盖 8 种设备分组、lite / full / variants 和 Docker 关 / 开。重复种子共享回放，18 份不同种子均经两遍解析。四组准备日志中的缺失依赖警告为零。以前的 actions-matrix.csv 记录三档时期的验证。新结果以 tier-matrix.csv 为准。

## 旧 x86 软件包仓离线模拟

[APK 回放工具](replay-x86.py) 使用旧仓公钥、索引及固定的基础包，关闭网络与脚本，逐项核对解算后的包名和版本。AriaNg 会拉回 aria2，精简时一并移除。

|组合|包数|估算安装占用 MiB|
|---|---:|---:|
|lite|934|696.2|
|lite + Docker|941|940.8|
|full|1039|1168.0|
|full + Docker|1046|1412.6|

旧仓同档开关 Docker 相差 7 包，约 245 MiB。实际新包池还会受依赖、翻译和文件系统影响。此表不能预测压缩镜像大小。正式构建使用 ImageBuilder 的 manifest 与成品安装清单逐包核对。同批同设备同 Docker 选项产出两档时，自动检查 full 包含 lite 全部包名。首次完整编译、两套系统的镜像可启动性和服务实测仍待验收。
