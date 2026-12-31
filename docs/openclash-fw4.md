# OpenClash 长期策略与 fw4 临时版本跟进

[返回总览](README.md) · [补丁和配置分层](migration.md) · [构建验收](build.md)

依据 2026-12-31 的三台设备排障记录及两仓现有脚本制定。这里记录合仓后的目标与验收方法。路由器上已验证的覆写尚未随本次文档更新写入固件。

|事项|合仓归属|生效范围与退出条件|
|---|---|---|
|OpenClash 订阅、Provider、DNS、分流、诊断|长期自定义，独立功能包与测试|R2S、R5C、x86 选择 OpenClash 后共用，同一策略可按设备关闭。升级上游后持续回归|
|fw4 状态丢失与规则加载错误|临时上游跟踪项，记录在源码锁与发布检查中|各构建组独立判定。目标发行版正式采用修复并通过回归后移除跟踪项，保留测试|

## 1. 长期保留的 OpenClash 行为

三台设备使用 Aethersailor 标准模板。此次以对话最后实际落地的组合为基准，保留规则模式、Fake-IP、订阅、现有策略组、非标准端口策略及 IPv6。不要把曾经讨论过的全局直连或把未知域名全部交给本地 DNS 的中间方案并入固件。

|阶段|要求|
|---|---|
|启动与引导|本地 SmartDNS 默认 127.0.0.1:6053，用于 default-nameserver、proxy-server-nameserver 和明确的订阅引导域名。引导域名从当前订阅或设备私有配置取得，不写入公共仓库。验证 SmartDNS 上游不会回指 OpenClash|
|已知国内与私有域名|nameserver-policy 中 geosite:cn,private 指向 SmartDNS；仅存在 oc-cn-domain 规则集时添加 rule-set:oc-cn-domain。保留其他自定义策略，检查冲突|
|未知域名|nameserver 使用 https://8.8.8.8/dns-query 与 https://1.1.1.1/dns-query，经已验证的纯代理选择组出站。解析组名由配置指定或按模板识别，不硬编码节点。检查嵌套组和 DIRECT 回退，代理不可用时不得静默改用本地明文解析|
|真实 IP 判断|仅移除目标 `GEOIP,cn,🎯 全球直连,no-resolve` 的末尾 no-resolve，允许解析后判断。保留其他规则的 no-resolve 与明示代理优先级。验证对应策略组实际选择直连|
|条件二次解析|判定 DIRECT 后用 `direct-nameserver: [127.0.0.1:6053]` 和 `direct-nameserver-follow-policy: false` 做本地优选。已知代理域名继续走原策略。参照 [Mihomo DNS 文档](https://wiki.metacubex.one/config/dns/)|
|Google Play|在 `RULE-SET,Custom_Proxy_Domain,…` 之前插入 `AND,((GEOSITE,google-play),(GEOIP,CN)),DIRECT`。只对命中国内地址的 Play 流量直连，商店海外接口继续代理|
|ZeroTier|在 `RULE-SET,Custom_Port_Direct,…` 前插入 `AND,((NETWORK,UDP),(DST-PORT,9993)),DIRECT`。这条规则匹配所有目标 UDP 9993，不按进程识别。保留 TCP 9993 和其他端口原策略，单列开关|

**模板适配边界**。现网方案会调整 fallback、fallback-filter、proxy-server-nameserver-policy。迁移时只对已识别模板中会改变上述解析路径的默认项做定向调整。用户自定义项冲突、代理组不存在、规则锚点缺失或顺序不明确时保留上次有效配置并给出脱敏诊断。不要直接清空策略表，也不要盲插到规则首位。对其他模板保留独立的 Provider 功能，不强加此套 DNS 策略。

## 2. 与现有自定义整合

当前两仓 data/openclash 下两个脚本相同。Immortal 的 scripts/immortal.sh 和 LEDE 的 scripts/lede.sh 都在构建时将逻辑拼入 openclash_custom_overwrite.sh，另安装独立检测脚本。迁移后仅保留一个公共实现，版本随包池锁定，按镜像选装。

1. **入口与持久化**。由单独的 OpenWrt 包安装公共代码到 /usr/share/openclash 下的项目专用目录。保留 /etc/openclash/custom/openclash_custom_overwrite.sh 作为薄入口，只管理带起止标记的一段调用。替代删除所有 exit 0 再追加文本的做法。保留用户其他覆写与退出语义。首次升级识别旧 Provider 片段和三台设备手工落地的 DNS、Play、ZeroTier 片段，先备份，已知内容只替换一次，未知修改输出差异交人工合并。分别测全新刷机与保留配置升级。
2. **一次解析和写回**。将 openclash_provider_fix.sh 内嵌 Ruby 拆成独立文件，运行时通过参数传入路径和 UA，避免把订阅内容拼进 Ruby 源码。一次读取生成后的配置，依次执行 Provider、DNS、规则变换，每个模块单独开关。只写候选文件，校验后原子替换，异常时不在 ensure 中写回半成品。用锁避免订阅更新与重载并发。配置、备份及日志不得暴露凭据、私有地址或订阅 URL。
3. **Provider 解析与 UA**。兼顾 proxy-providers 和 rule-providers 的 HTTP 类型。保留显式 User-Agent 及其他请求头，匹配时忽略大小写。优先采用当前订阅的 sub_ua，无对应值才用 clash.meta。取消固定读取第一个订阅。URL 按协议、主机、端口解析和去重，避免丢失非 443 端口。
4. **连通性检测**。现有开机检测将 curl 28、35 直接标为阻断，其他退出码归为可达。改为可达、可疑、未确认三类。DNS、超时、TLS 失败及本地网络尚未就绪分开记录；单次失败不改变路由。限制探测总时长，短期缓存，确认直连持续异常且存在可用替代路径后才移除对应 Provider 的显式 DIRECT，验证不会形成依赖自身的下载循环。下次从原订阅重新评估。保留 openclash_isp_block_test.sh 的手动入口，共用判断逻辑，诊断模式不改配置。
5. **包和数据依赖**。检查 OpenClash、实际使用的 Mihomo、Ruby/YAML、curl、CA、SmartDNS、GeoSite 和 GeoIP 数据。保持 arm64 与 amd64-v2 区分。按当前功能组检查 google-play 和 CN 数据可用。缺少 SmartDNS 或目标组时允许选择仅 Provider 模式，不能在精简版强写不可达的 DNS。不要默认安装两份同用途数据，也不要在未验证格式和更新路径前强行合并。

### 发布前测试

- 使用去除敏感信息的原始模板、旧手工覆写配置和用户自定义配置作为样本。连续执行两次、重新生成订阅、重启和保配置升级后，规则各一条且位置正确，非托管字段语义一致。覆盖 UA 已设置、多订阅、缺失规则集、探测超时和写入失败。执行 Ruby 语法检查和对应设备 Mihomo 配置校验。
- 隔离实例冷缓存测试。已知国内直连，未知国内先经代理 DoH、命中 CN 后以 SmartDNS 二次结果连接，GitHub 等代理域名不经本地业务解析。检查真实 DNS 请求路径、规则命中、出口及 IPv4/IPv6，不能只看路由器 curl 状态。
- 用享乐购、中钞主站与图片、Google Play 国内下载和海外接口、ZeroTier 双向 UDP 流量做回归。终端另测支付宝和建行小程序、完整应用下载。历史记录中的建行旧 TLS 协商问题单列，不能通过降低 TLS 校验解决。上述测试域名不作为长期直连白名单。

## 3. fw4 临时跟进官方修复版本

x86 曾出现路由器本机和代理可访问、LAN 直连失败，fw4.state 丢失，转发和 NAT 未覆盖实际 PPPoE 出口。恢复 fw4 后通信恢复。首次触发异常的原因仍未确定。该现象不归入 SmartDNS 二次解析故障，也不通过改 OpenClash 规则掩盖。

**暂定方案**。在更新源码锁时跟踪各目标发行版正式采用的 firewall4 包。当前不自行回移补丁、不把开发版强塞进稳定分支、不新增热插拔自愈、定时重启或替换 /sbin/fw4。发现候选版本后先做独立测试，再更新对应组的稳定锁。若长期未合入，保留跟踪状态，不自动切换到其他修复路线。

2026-12-31 读取各仓库包配方，并以官方 firewall4 Git 提交图核对。版本基线如下，实际构建还需检查所选个人 fork 和下游 patches。

|上游配方|源码版本|处理|
|---|---|---|
|[LEDE master](https://github.com/coolsnowwolf/lede/blob/master/package/network/config/firewall4/Makefile)|18fc0ead，2024-12-18|R2S 独立追踪|
|[ImmortalWrt 25.12](https://github.com/immortalwrt/immortalwrt/blob/openwrt-25.12/package/network/config/firewall4/Makefile)|b6e51575，2025-03-17|R5C、x86 共用跟踪结果，分别验收|
|[OpenWrt main](https://github.com/openwrt/openwrt/blob/main/package/network/config/firewall4/Makefile)|0aaebe8e，2026-12-29|包含两项修复的对照版本，不能据此认定目标分支已发布|

**跟进判据**。核对 [2a3a757 保留读取失败前的状态](https://github.com/openwrt/firewall4/commit/2a3a757d8c6f74070d486d385ddbe9bacfb207be) 和 [422ec08 返回并记录加载失败](https://github.com/openwrt/firewall4/commit/422ec082ea360bd048d1751f55ab44b9cfe9e19a)。记录源仓、精确提交、PKG_RELEASE、补丁摘要及成品 manifest。以提交祖先关系或发行版等效回移和行为测试为准，仅增加包 release 号不算已修复。

**验收与退场**。先在隔离测试环境验证正常加载、配置读取失败后旧状态仍可用、规则加载失败返回错误并记录、修正后再次 reload 成功。再验证 PPPoE 重连、接口热插拔、LAN 转发与 NAT、FullCone、流量卸载、IPv6、OpenClash 重载、EasyTier 与 ZeroTier。分别测 OpenClash 开关两种状态。三条发布线分别登记待跟进、候选、已验证、已退场。失败时回退该组上一个可用锁，不能同时回滚无关 DNS 策略。
