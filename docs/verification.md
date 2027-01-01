# 首轮 WSL 验证

本轮使用独立源码树与本仓锁定的 Git 提交。只跑到 feeds、make defconfig、关键配置检查和旧包池模拟。没有执行 make world、ImageBuilder 打包或实机升级。

|验证项|结果|
|---|---|
|LEDE rockchip 和 ImmortalWrt rockchip|两组均启用 R2S、R5C 和独立设备 rootfs。R5C 驱动分别为 kmod-r8125-rss 和 kmod-r8125，多设备配置为 m，单设备为 y。R2S 的 kmod-usb-net-rtl8152 为 y|
|LEDE x86 和 ImmortalWrt x86|均选中 generic、EFI、两种文件系统和独立 ImageBuilder。四组实际均启用 APK|
|六个单设备组合|在同一发行版和架构的准备树中重新生成各自配置，关键项存在。实验组合仍需编译和上机|
|ImmortalWrt x86 配置对照|在旧树中不启用新增 IB 选项时，生成结果与旧 .config 摘要一致。新树与旧树各有 1106 个 PACKAGE_ 开头且为 y 的选项。旧树独有 libdouble-conversion、libtorrent-rasterbar，新树独有 dkjson、rblibtorrent|
|旧 x86 APK 仓离线回放|用当前选包函数、旧仓索引和公钥模拟安装，逐包核对版本。lite 1019 包约 853.6 MiB，common 1039 包约 1168.0 MiB，docker 1046 包约 1412.6 MiB。数值是包管理器估算的安装占用，不能用作压缩镜像大小|
|修复|irqbalance 路径更新为 legacy，去掉未选且上游已移除的 MiniEAP 额外拉取。TUIC 旧补丁在测试树命中。AdGuardHome 的 Go 依赖修复二次运行跳过，重新生成配置后对应警告消失|
|空间门槛|WSL 可用空间远高于宿主机。宿主机约 55.7 GiB 时 clean 在检出源码前停止|

## 正式发布前

1. 处理 Kconfig 循环诊断。LEDE 每组观察到 5 处，涉及 iptables、strongSwan、Docker LuCI 等。ImmortalWrt 每组 9 处，涉及 SSR Plus、多个 Mihomo 提供者、strongSwan 和部分未选软件。make defconfig 退出码为 0，关键选择仍在。构建入口保留 defconfig 日志。首轮时尚未消除，后续[四组验证](kconfig-fix.md)已清零。
2. 复核未选配方警告。ImmortalWrt 的 cloudflared、tailscale、telegraf 仍引用 golang1.27/host。LEDE 的 msd_lite 和 ustreamer 需检查可选依赖。不能将针对单个配方的修复全局替换。
3. 首先在空间充足的 runner 做 ImmortalWrt x86 variants 全量编译，核对独立 ImageBuilder 的 APK 签名、manifest 和实际镜像大小。随后对照增量和全新结果，再验证两个 Rockchip 组及单设备回退。检查网口、风扇、首次启动、保留配置升级、OpenClash 解析和 fw4 重载。
4. 在现有成功的 x86 编译树根目录执行 `python3 /path/to/OpenWrt-Builder/docs/replay-x86.py` 可复查历史装包结果。脚本只使用本地 APK 仓，在临时目录建立模拟根。
