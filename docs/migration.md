# 迁移设计：配置、上游、补丁和文件

[总览](README.md) · [构建方案](build.md)

## 目录与所有权

```text
.github/workflows/build.yml        # 手动入口、计划、按组调度、汇总
profiles/{r2s,r5c,x86}.toml        # 设备、允许组合、产物和验收
sources/{lede,immortal}.toml       # core、默认 feeds 和来源优先级
sources/community.toml             # repo、ref、稀疏目录、提供的包、使用条件
locks/<group>/<id>.json            # 解析后的不可变输入
config/{base,distro,target,device,features}/
images/{router,common,docker,nas}/ # 安装意图、负向清单、服务策略
overlay/{common,lede,immortal,r2s,r5c,x86}/
patches/policy/<scope>/            # 长期源码差异
patches/workarounds/<issue>/       # 有边界的临时修复
patches/series.toml                # 顺序、条件、校验、退场
tools/{plan,resolve,prepare,build,image,verify,release}
tests/{fixtures,manifests,boot}/
```

以 Python 标准库解析 TOML、验证输入和生成 JSON，Shell 只做调用。WSL 和 Actions 共用一组入口，去掉对 GITHUB_WORKSPACE、固定上级目录和隐式 cwd 的依赖。每次计划输出四份可检查结果：选哪些源、应用哪些补丁、编哪些包、每版装哪些包。失败时保留每一步输入与日志。

## 配置如何精简

|比较项|R2S|R5C|x86|三线相同|两条 Immortal 相同|
|---|---:|---:|---:|---:|---:|
|仓库主配置显式符号|417|456|776|182|257|
|最新 config.buildinfo 符号|1087|806|1002|467|643|
|最新成品包名|1202|867|1046|652|726|

符号按键和值比较，包按名字比较。主配置分别取 lede/lite、immortal/immortal 和 immortal/immortal，未加 workflow 动态插入的设备或 Docker 配置。buildinfo 是相对上游默认值的差异，可能比人工输入更长。652 个共同包中有大量依赖和模块，不要直接写入 common。分层抽取 182 项前也要区分“主动需求”和“偶然同值”。

**实际回放**。12-18 x86 树的 776 条输入加 9 条 Docker 动态配置为 785 条。逐组减少正向选择，不能整组移除就二分再试，每一步用现有 Kconfig 和同一份 tmp 元数据验证完整 .config，只接受逐字节相同的结果。删除 32 条翻译、65 条 lib 前缀、111 条 kmod、4 条 luci-lib、8 条 ruby 子包，共 220 条，减少 28.0%。[565 条样本](x86-docker.compact.config) 已含 Docker 段。原配置、原始 buildinfo 和精简样本均能回放到相同结果。以发布 buildinfo 整体删除 kmod 则产生 193 行配置增删，包括 KERNEL_RELAY 和 PAGE_POOL。不要批量删驱动。

```bash
cd ~/x86p2/_work/OpenWRT_x86_x64/OpenWRT_x86_x64/openwrt
t=$(mktemp -d)
seed=/mnt/d/backups/gitspace/OpenWrt_RockChip/docs/merge-audit/x86-docker.compact.config
scripts/config/conf --defconfig="$seed" -w "$t/out" Config.in >"$t/log" 2>&1
cmp .config "$t/out" && sha256sum "$t/out"
```

期望 SHA-256 为 `eb78166382016443f79c90825469f6c66eb0b945b8094f9c9d7460d54e4da6a6`。此次比较只证明同一元数据下等效。旧树的 conf 在返回成功时仍报告 recursive dependency，涉及 dnsdist、luci-app-ssr-plus、mihomo-alpha/meta、strongswan 等；原种子还有 SSR Plus choice override。先修生成元数据与 provider 冲突，记录原有诊断并阻止新增。不得靠隐藏 stderr 通过。换锁后必须在干净树重新 defconfig，复查包清单、安装文件和运行行为。若未来移除上层应用，之前隐含获得的驱动可能消失，因此网卡、磁盘与恢复能力另设 must-have。

**建议写法**。把“编译功能”和“装包意图”分开，按 base → distro → target → device → 选中功能合成。只展开选择的片段。相同键同值去重，冲突报两处来源，只有显式 overrides 可覆盖。保留 n、m、字符串、数值和 choice，禁用写成 `# CONFIG_… is not set`。不要排序后用最后一条静默覆盖。示意如下。

```toml
[device.r5c]
platform = "rockchip/armv8"
profile = "friendlyarm_nanopi-r5c"
host = "MagicWrt"
lan = "192.168.3.1"
size_mib = 1200
must_have = ["kmod-r8125", "kmod-gpio-button-hotplug"]

[feature.docker]
compile = ["cgroups", "namespaces", "seccomp", "macvlan", "ext4"]
install = ["luci-app-dockerman", "docker", "dockerd", "docker-compose"]
verify = ["containerd", "runc"]
```

这里 compile 为设计中的能力名，由适配器映射到实际 Kconfig。Docker 的 9 行追加段只维护一次；不同发行版的 Dockerman 依赖和 Btrfs/overlay 选项单独映射。x86 有 zh_Hans 生效，保留语言意图并验证所有预期翻译。R5C 同时出现新旧语言符号，按 locked LuCI 的定义选用。R2S 多语言裁剪属于产品变动，单设 zh 版。WWAN、mwan3、iptables/nft 选择中显式关闭的项先保留。

## 上游依赖如何管理

[逐条来源](sources.csv) 给出主入口与脚本位置；[远端调查](remote-heads.csv) 用 git ls-remote 核对了 86 个仓库。远端 HEAD 只是调研时信息。对照 [12-18 真实 SHA](x86-revisions.csv) 和 [实际包提供者](x86-providers.csv)，不能把今天的 HEAD 填回历史锁。所有下载需要保留许可证与原始署名。

|范围|实际关联和处理|
|---|---|
|核心与 feeds|LEDE 可切 coolsnowwolf/lede、MilesPoupart/lede，packages 与 luci 被替换为 MilesPoupart 对应仓，routing、telephony 和 helloworld 要从选中的 feeds.conf.default 解析。Immortal 两个 core 都配 immortalwrt/packages、immortalwrt/luci，另带 openwrt/routing、telephony、video。fork 选择不能自动替换所有 feeds|
|个人长期维护|MilesPoupart/immortalwrt 的 openwrt-25.12 调研时 2042dae9，x86 成功树 fff30d1f；MilesPoupart/luci 的 25.12 为 94c9161c，packages master 为 cc829f3b。Windows luci 的 e44fcabc、packages 的 4b07b68e 和 lede 的 k618 只代表本地状态。WSL lede 在 fix 分支，工作流 git clone 未传分支时不会选它。SmartDNS 核心来自个人 openwrt-smartdns，UI 来自 pymumu，另有个人 netdata、vssr|
|容器与宿主工具|两线都替换 sbwml 的 Go、docker、dockerd、containerd、runc，Immortal 另换 Rust。x86 的 docker-compose 仍来自基础 packages；Dockerman 实际依赖 docker、ttyd、dockerd、compose、ucode-mod-socket，dockerd 再引入 containerd → runc。R2S lite 未装容器却拉取这些源，可先在无容器计划里跳过并检查依赖闭包。LEDE 保留基础 Rust 和 dufs，luci-app-dufs 独立取源|
|代理与规则|x86 的 xray-core、sing-box 来自 openwrt-passwall-packages，mihomo-meta 来自 OpenWrt-nikki，SSR Plus 来自 fw876/helloworld。修改 helloworld 下同名目录不一定影响固件。OpenClash 另外预置 arm64 或 amd64-v2 core、Loyalsoldier 两份数据，不能只锁 LuCI 插件。核查与 v2ray-geoip/geosite 的格式、路径和更新策略后再决定能否共用|
|服务与 NAS|sbwml 的 mosdns、openlist2、diskman、qbittorrent、zerotier 与其他 LuCI 子包按功能选。LinkEase 的两个仓库分别提供客户端及 UI，DDNSTO 单列。Lienol 只取子目录，x86 额外有 guest-wifi、ssr-mudb-server。messense、EasyTier、timsaya、sirpdboy、destan19、gdy666 等各自声明 provider。禁止同名包靠扫描次序取胜|
|外观与裸文件|Argon、Design、zsh 插件、FriendlyWrt 风扇和 core 数据按 commit 或下载摘要锁定。Docker Hub 的 milespoupart/action-openwrt-cache 只做快照运输，记录不可变 digest；Actions 也锁提交。下载页链接和 urfave vendor 路径属于引用，不能当独立 clone|

当前先安装 feeds、再删改、重新扫描，解包后又 update -a，可能混入更新。新流程只在 resolve 联网解析一次。准备裸仓镜像或共享对象缓存，以 owner/repo + SHA 为键导出子目录，记录子路径和目标摘要。现有 hook-feeds.sh 会对同一仓多次 clone 后删除，另一个 helper 只按作者和仓名缓存，不能区分同仓不同 ref。统一处理后，一次生成 src-link，再索引和安装。解析 tmp/.packageinfo、真实链接和 ABI 后缀，要求每个选中包有唯一预期来源。缺包、同名冲突、目录为空或预期替换未生效都中止。记录已有 checkout 的脏 diff，不能只记 HEAD。

## 补丁的边界与开关

首批迁移以 [WSL 排障复盘](troubleshooting.md) 为准。TUIC 在拉源和恢复快照后都要检查。libidn2、AdGuardHome 保留为独立备选，不按目录通配符全量执行。

- 纯文件、默认值、服务开关、banner、LAN、主题放 overlay 或独立 settings 包。菜单位置、状态页下载链接、x86 特定主板匹配、OpenClash 自定义策略放 policy。与当前 API 兼容的修复拆出 workaround。OpenClash 的 Provider、UA、ISP 检测、DNS 与分流已确定为长期自定义，统一为一个可选包。fw4 单列临时版本跟进，不做本地回移。详见 [网络策略迁移与验收](openclash-fw4.md)。
- 内核稳定升级与公共 refresh 在核心 fork 维护。设备 OPP、风扇、PCIe 只给匹配的板和内核。OPP 独立开关，保留上游频点回退版。R2S 现脚本复制到所有存在的版本目录，应只处理选中的版本。LEDE 80_mount_root 整文件替换改为最小补丁并测 ext4 可写、squashfs overlay 及升级保留。
- 临时修复用独立条目记录来源、提交范围或前置文件摘要、作用阶段、测试和退出条件。示意条目如下，实际合并前补足上游链接及指纹。

```toml
[[patch]]
id = "lede-panfrost-shmem"
kind = "workaround"
stage = "before-kconfig"
scope = ["lede/rockchip/6.18"]
file = "package/kernel/linux/modules/video.mk"
when = "panfrost-defined-and-shmem-missing"
verify = "panfrost-selects-shmem"
retire = "all-supported-locks-pass-without-patch"
```

用条件筛选 → 验前置内容 → git apply --check → 应用 → 验后置条件。上游已有修复则记 upstreamed 并跳过；无目标需区分功能没选与选中却丢失。未知上下文必须失败。每个补丁可单独禁用，锁中记录实际启用顺序及摘要。定期针对新锁禁用单个补丁试编，双路径通过后退休。不要全局忽略失败。

|当前处理|建议|
|---|---|
|Panfrost 的 shmem helper|Windows k618 4bd2fadca、WSL fix 3ecbb53c6 已有类似修复，主线仍需按内容判断，不能按 fork 名判断|
|修复 GN HOSTCXX 与 netspeedtest|拆开 fix-python-package-compat.py，复用匹配计数和幂等判断；GN Result fallback 已由 407c155 移除，勿恢复|
|containerd 模板和 helloworld UPX|x86 成功树 containerd Makefile 已无 GO_PKG_INSTALL_EXTRA:= 锚点，现 sed 可能无操作。检查实际 vendor 模板和编译结果。UPX 按实际 provider 测 hostpkg 路径。两者分开退场|
|APK LuCI 版本、Bandix|禁止对所有版本连字符盲替换。只对已证实不合法的包修复并测升级顺序。11-28 两线均有固定后撤销 Bandix 的记录，以后短期固定写入 lock override|
|001-download-revert-mirror-hash-check.patch|该补丁移除 mirror 回退下载后的哈希复核。新稳定线恢复校验，定位具体失败包，核对来源、版本和独立摘要后只修该包。禁止按大小全删 dl 内小文件|
|首启和 shell|现有 `if [ ! -f "/boot/init.sh" ]` 在文件不存在时调用它。默认去掉自动执行，确需则显式启用并验证受信文件。用 UCI 精确处理 ULA，保留用户配置。只改 root 的 shell，确保 zsh 可用并保留 ash 恢复路径|

## 文件处置表

|分组|处置与依据|
|---|---|
|直接去重|三线 Dockerfile、feeds_settings.sh、.zshrc、preset-clash-core.sh、preset-terminal-tools.sh、两个 data/openclash 脚本内容一致。Immortal 两线 nginx.config、init-settings.sh 相同。LEDE 首启另有关闭服务操作。bg1.jpg 两个 RockChip 一致，x86 不同|
|优先归档候选|LEDE 的 create-acl.sh 和 remove-upx.sh 最后变动 2024-03-27，主链未找到调用。merge_config.py 引用缺失的 empty.config；full_old.config 不在主入口候选中。x86 bg2.jpg 未见主链引用。19.07 两套模板未见按名复制，x86 自 2021-11-09 未改。按 Actions 唯一入口完成[归档复核](file-mapping.md)，原仓保留|
|整组退出|旧的 immortalwrt_rockchip*、x86_64_openwrt*、x86-x64-openwrt-docker、openwrt-rockchip* 工作流与各自 diy-part、旧 defconfig、system-Information、旧 preset 等按引用一起迁移或归档。先停触发，再移出 .github/workflows。x86 build-compose_self_locally.yml 提供本地取源思路，吸收到新入口，不直接删除|
|跨分支副本|RockChip immortal 下 configs/lede 与 LuCI-25.12 不能按名字直接覆盖，full_old 的摘要就不同。x86 immortal 下 configs/lean 和旧 LuCI-24.10（最后提交 2025-10-22）先冻结。两个旧 main 不纳入日常矩阵。merged、lite、full 仍有输入入口，先导出与标准版的配置差异，wwan.config 单列可选功能|
|容易误删|R2S 仍复制 distfeeds-18.06-local/remote、packages-server 模板和 1035ac73cc4e59e3 公钥。模板内实际写 24.10-SNAPSHOT 与本机路径，应核对 ABI 和签名后换源。if "$KMODS_IN_FIRMWARE" = 'true' 实际把变量当命令执行，改为明确比较。Immortal APK 主链仅替换旧 opkg 模板字符，可在拆开旧入口后去掉该步骤|
|保留到功能退役|LEDE 的 999-fuck-rockchip-pcie.patch 被 r5c.sh 明确复制到 6.1，不能标死文件。6.1/6.6 OPP 仍有动态引用。6.12 近期有历史发行。5.x 菜单项缺少本次验证，先隐藏，按实际源码支持发现版本，禁止全局替换 6.18。data/emmc.md、x86 README 用的 20.png、许可证属于文档或授权资产|

近期样本能说明主发布链的使用情况，不能证明用户多年未手工调用。旧 workflow 有清理历史运行记录的步骤，缺少长期运行证据。归档采用原 tag 与迁移对照表，建议两轮稳定发布后再从新仓默认工作树移除。

## kernel refresh 和固件效果

WSL 的 ~/immortalwrt_kernel_update/update.py 限 6.12，支持 dry-run、目标选择、保存配置、串行 refresh 和失败状态。沿用它，指定 x86/64、rockchip/armv8 前先验证目标枚举。~/lede_kernel_update/full_kernel_update.sh 为另一条实现，存在 LINUX_KERNEL_HASH=skip；~/full_kernel_update.sh 也有跳过校验和只计算本地哈希的分支。统一外层接口与结果 JSON，保留内层差异，在独立 worktree 校验可信摘要与来源，禁止把跳过或 incomplete 结果作为发布成功。refresh 只说明补丁整理完成。下一步必须干净 prepare、target/linux/compile、驱动打包、实际成像后才能更新稳定锁。通用补丁目录串行写，同一工作树不得并发 refresh 和编译。

x86 实际包中 OpenList2 约 57 MiB、containerd 33、dockerd 30、rclone 28、mihomo-meta 22、sing-box 21，均为 APK 文件体积。files 约 83 MiB，其中 OpenClash 约 43、oh-my-zsh 约 40。rootfs tar 内未发现 .git/，不能把源目录中的 Git 对象虚报成已节省的固件空间。建议仅导出 ys 主题和已启用插件，先测补全、登录和离线恢复。R5C 实装标为 R2S Only 的 OLED，R2S 则没有；先核实外设，再移动开关。R2S 还装有 8822CE 无线、Panfrost 等，评估硬件用途及离线包池后再裁剪，保留必要 USB、恢复和网络能力。
