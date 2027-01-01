# 历史复盘 · 为什么原 lite 多出 35 种应用

以下为标注前的分析，最新分档以[确认结果](plugin-tiers.md)为准。

[复核页](review.html) · [新版逐项对照](plugin-apps.csv) · [装包与验证](plugin-tiers.md)

按 b75b7f0 的 LuCI 清单逐组扣除共同的 28 项，不计独立 Docker。各组多出 22、21、28、27 项，跨组去重后共 35 项。原逻辑先拿编译池的完整清单，只删除指定扩展，其他应用随种子和源码默认值进入 lite。x86 还单独要求 9 项。新版按正向清单选应用，并检查最终 manifest。

下表各列显示原版的入选原因。**必选** 表示 x86 额外指定，**种子** 表示对应配置显式选中，**默认** 来自 LEDE 的 include/target.mk 路由器默认包，**依赖** 来自 luci-mod-admin-full。多项重合时依次优先标记必选、种子。— 表示该组原 lite 没有此项。RK 指 Rockchip。

除 OUI 外，以下 34 项全部移到原支持平台的 full。移出 LuCI 页面不保证删除所有共用库或命令行工具。若之前偶尔使用磁盘管理、唤醒、定时任务、UPnP 等功能，升级前请核对。

|应用（省略 luci-app-）|LEDE RK|Immortal RK|LEDE x86|Immortal x86|新版处理及影响|
|---|---|---|---|---|---|
|adbyby-plus|种子|—|—|—|旧版广告过滤引擎。现网以 SmartDNS 与 OpenClash 为主，没有单独运行证据，保留在 LEDE Rockchip full。|
|autoreboot|默认|种子|默认|种子|定时重启与故障恢复用途不同。未见定时重启任务，lite 已有 Watchcat Plus 处理断线。|
|bandix|种子|种子|必选|必选|可查看终端速率，但现网已有 wrtbwmon、Netdata 和 nlbwmon 后台。额外采集器留给 full。|
|commands|种子|种子|种子|种子|用于创建 LuCI 命令按钮。未见自定义命令需求，日常命令可在 ttyd 执行。|
|cpufreq|种子|种子|—|—|用于手工调整 CPU 频率与调速策略。仅移出管理页，保留系统调频能力和板级配置。|
|design-config|种子|种子|默认|种子|只管理 Design 主题。当前使用 Argon，lite 不再带 Design 设置页及其主题包。|
|diskman|种子|种子|种子|种子|分区和格式化属于低频维护。保留挂载支持和共享服务，lite 不含图形化磁盘管理，需在线分区时用 full。|
|dufs|种子|种子|必选|必选|额外的 HTTP 文件服务。当前已有 QuickFile、Samba4 和易有云，未发现 Dufs 使用证据。|
|eqos|种子|种子|种子|种子|为单个终端限速。未见限速配置，按需在 full 设置，不动基本防火墙和转发。|
|filebrowser|—|—|种子|种子|另一套浏览器文件服务。lite 已有 QuickFile 文件管理入口。|
|filemanager|—|—|必选|必选|额外的 LuCI 文件管理界面。基础操作保留 QuickFile，不承诺两者权限功能完全一致。|
|filetransfer|种子|—|默认|—|单独上传下载入口。QuickFile 已能处理常用文件传输。|
|guest-wifi|—|—|—|种子|访客网络需要无线接口和单独策略，向导保留在 x86 full。|
|hd-idle|—|—|种子|种子|控制机械硬盘休眠。未见休眠策略，保留普通磁盘挂载。外接机械盘需要此功能时选 full。|
|ipsec-server|种子|种子|种子|种子|IPsec 服务端无配置证据。保留现用 EasyTier 和 ZeroTier。需要原生 IPsec 客户端接入时选 full。|
|mwan3|—|—|种子|—|多 WAN 故障切换和分流需要独立策略。现网未见使用，保留基础多网口与路由能力。|
|netspeedtest|种子|种子|必选|必选|网页测速为按需诊断，未见常驻需求。测速页和专用测速工具移至 full。|
|nlbwmon|—|—|默认|—|nlbwmon 后台列为全部设备必装。只有独立历史流量报表页移至 x86 full。|
|oled|—|种子|—|—|仅用于带屏设备。未发现显示服务使用证据，保留在 Rockchip full。使用屏幕时应选 full。|
|onliner|种子|种子|必选|必选|额外在线用户视图。基础客户端列表和现有流量监测仍在，专用实时速率视图移至 full。|
|openvpn-server|—|—|种子|种子|未发现服务端在用。只需现有组网工具时不必带另一套服务端与证书管理。|
|oui|依赖|—|依赖|—|LEDE 的 luci-mod-admin-full 强制依赖 OUI，DHCP 租约页使用其图标。两档都要保留。ImmortalWrt 没有对应页面集成，单独装资源包不会显示图标。|
|poweroffdevice|种子|种子|必选|必选|网页关机按钮不需要常驻服务。仍可经 ttyd 关机，习惯网页操作时选 full。|
|pptp-server|种子|种子|种子|种子|旧客户端兼容服务，未见使用。只在 full 保留其服务端及管理页。|
|ramfree|种子|种子|必选|必选|手动清理缓存的快捷入口。内核仍自行回收内存，lite 移除该按钮。|
|sqm|—|—|种子|种子|队列整形需要线路速率等设置。未见启用证据，x86 full 保留调优入口。|
|store|—|种子|—|种子|额外应用商店。lite 保留系统软件包管理器，商店专有应用和安装流程留给 full。|
|taskplan|—|种子|必选|必选|计划任务编辑界面。保留 cron 与插件生成的任务，编辑界面移至 full。|
|uhttpd|—|—|—|种子|仅管理 uHTTPd 设置。保留 LuCI 所需 Web 服务，移出单独配置页。|
|upnp|默认|种子|默认|种子|自动端口映射未见启用证据。保留防火墙静态转发和 Socat，需要动态映射时选 full。|
|usb-printer|种子|种子|种子|种子|网络打印需要 USB 打印机。未见打印服务使用证据，不影响其他 USB 外设。|
|wifischedule|—|—|—|种子|按时段开关无线，未见对应任务。保留基础无线功能，调度页放入 x86 full。|
|wireguard|种子|—|种子|—|移出独立状态页，保留协议支持的现有配置。未见活动隧道，使用专用管理界面时选 full。|
|wol|默认|种子|默认|种子|标准网络唤醒页可按需使用，快照无法判断是否偶尔点击。没有已保存的使用证据，暂放 full。|
|wolplus|种子|种子|必选|必选|批量目标和增强唤醒入口。未见已配置目标，连同标准唤醒页放入 full。|

## 两套源码的差异

|同一架构与档位|原 LEDE 独有|原 ImmortalWrt 独有|调整后的差异|
|---|---|---|---|
|Rockchip lite|adbyby-plus、filetransfer、oui、wireguard|oled、store、taskplan|仅 LEDE 有 oui|
|Rockchip full|adbyby-plus、filetransfer、oui、vssr、wireguard|nikki、oled、store、taskplan|仅 LEDE 有 adbyby-plus、oui、vssr|
|x86 lite|filetransfer、mwan3、nlbwmon、oui、wireguard|guest-wifi、store、uhttpd、wifischedule|仅 LEDE 有 oui|
|x86 full|filetransfer、mwan3、nlbwmon、oui、wireguard|guest-wifi、homeproxy、nikki、nps、ssr-mudb-server、store、uhttpd、unblockneteasemusic、wifischedule、xlnetacc|仅 LEDE 有 oui|

- OUI 是 LEDE 管理界面的直接依赖，ImmortalWrt 缺少对应的 DHCP 页面集成。多装一份图标资源不能补齐界面。
- LEDE Rockchip full 沿用原先的 Adbyby Plus 和 VSSR。ImmortalWrt 锁定包索引没有 adbyby 和 pdnsd-alt。未引入旧后端，也没有删除原有功能。
- full 对齐了文件传输、WireGuard 状态、任务计划、Nikki、应用商店、OLED 等功能。x86 还对齐了多线管理、流量报表、访客网络、HomeProxy 等。使用现有锁定源，优先采用原生实现。相同应用名不保证后端版本、编译选项或默认配置完全相同。
