# 用 GitHub Actions 构建 OpenWrt

打开 [构建 OpenWrt 固件](https://github.com/MilesPoupart/OpenWrt-Builder/actions/workflows/build.yml)，点 **Run workflow**，分支选 `main`。默认只预览计划。需要固件时，任务选 **增量编译固件**，第一次也可以用。

## 常用组合

| 目标 | LEDE 设备 | ImmortalWrt 设备 | 插件版本 | 预装 Docker |
| --- | --- | --- | --- | --- |
| R2S 通用版 | R2S | 不编译 | Lite | 不带 Docker |
| R5C 带 Docker | 不编译 | R5C | Lite | 带 Docker |
| 畅网 P2 | 不编译 | P2 | Full | 带 Docker |
| 三台常用固件 | R2S | R5C + P2 | 按设备默认 | 按设备默认 |
| 两套源码各编三台、各出两个插件版本 | R2S + R5C + P2 | R2S + R5C + P2 | Lite + Full | 按设备默认 |

每套源码单独选设备和仓库。只编 ImmortalWrt 时，记得把默认的 LEDE 设备改成「不编译」。两栏都选「不编译」会在计划阶段停止。

| 源码 | 上游仓库 | 个人仓库 | 分支 |
| --- | --- | --- | --- |
| LEDE | **coolsnowwolf/lede** | MilesPoupart/lede | 所选仓库的默认分支 |
| ImmortalWrt | immortalwrt/immortalwrt | **MilesPoupart/immortalwrt** | openwrt-25.12 |

粗体为默认仓库。切换只影响该套主源码。

| 系列 | LuCI 主源 | packages 主源 |
| --- | --- | --- |
| LEDE | `coolsnowwolf/luci@openwrt-25.12` | `coolsnowwolf/packages` 默认分支 |
| ImmortalWrt | `immortalwrt/luci@openwrt-25.12` | `immortalwrt/packages@openwrt-25.12` |

单独覆盖的包见 [公共清单](../../profiles/sources/common.txt)、[LEDE 清单](../../profiles/sources/lede.txt) 和 [ImmortalWrt 清单](../../profiles/sources/immortal.txt)。

LEDE 的 [临时包来源](../../patches/workarounds/lede-packages.json) 单独维护。Screen、Socat、FreeType 跟随 `openwrt/packages@openwrt-25.12`，libssh 跟随 OpenWrt packages 默认分支，AdGuard Home 跟随 ImmortalWrt packages 默认分支。LEDE 的 EQoS 采用 ImmortalWrt 25.12，避开高通 NSS 专用依赖。每次构建按分支获取完整包目录，增量构建仅在所用目录内容变化时更新对应输入。上游检查比较整个目录，包含补丁和服务脚本。目录一致后，先撤除相应条目验证，再合并。

预览的 Summary 列出仓库链接、分支、设备、插件与 Docker。预览结束后需要重新打开菜单选择编译任务。

按设备默认时，仅 ImmortalWrt 的 R5C 和 P2 选 Full、带 Docker，其余组合选 Lite、不带 Docker。插件和 Docker 可以分别覆盖。选「Lite + Full」和「两版都要」，每台设备会得到四种组合，各有 ext4 和 SquashFS 两份镜像。

## 任务与固件设置

| 任务 | 用途 |
| --- | --- |
| 只预览计划 | 在托管机列出组合、运行测试和检查上游，保留计划 7 天 |
| 增量编译固件 | 复用兼容的编译现场，生成固件 |
| 从头编译固件 | 保留旧目录，另建编译树，复用下载缓存，需要更多空间 |
| 用已有包池打包 | 使用编译机上兼容的成功包池，适合只改固件设置 |
| 只检查配置和依赖 | 直接在编译机验证配置，检查报告保留 7 天 |
| 只编译包池（增量或从头） | 编译软件包和 ImageBuilder，供后续打包 |

**固件设置与发布方式** 只在生成固件时生效。默认「通用 · 发布 Release」。需要 SmartDNS 配合 OpenClash 分流时选「增强 OpenClash」。刷机后可在「系统 → 固件设置」调整。选「仅存 Actions」时不发布 Release，公开仓库的产物仍可供其他人下载。

**首启扩容只用于已备份、可独占整盘的全新 ext4 安装**，只存 Actions，产物带 `-autogrow`。SquashFS 跳过扩容。首次启动尝试扩展原始 p2，保留已对齐的起点。仅支持已识别的布局、512 字节逻辑扇区、物理扇区不超过 4096 字节且磁盘小于 2 TiB。写入整盘镜像后无法通过新分区表判断旧数据是否仍需恢复。

同一源码的 R2S 和 R5C 默认共享 Rockchip 包池。勾选独立包池会给每台设备单独建目录，P2 也会使用独立目录。只重打其中一台时保留原来的勾选状态。单编 Lite 时先排除 Full 专属插件、翻译和可省后端，再由 Kconfig 补足依赖。多个版本共用同组完整包池，制镜像时分别选包。

## 失败后怎么继续

打开原运行，查看失败阶段和首条错误。临时故障解除后点 **Re-run jobs → Re-run failed jobs**。工作流按准备、工具链、内核、软件包、ImageBuilder、制镜像、上传、发布分段。多组任务先完成同一阶段，任一组失败时，下一阶段等失败组重跑成功再继续。

| 失败位置 | 恢复方式 |
| --- | --- |
| 中转或编译 | 原运行重跑失败作业。增量文件保留 1 天，过期后需从对应上游作业恢复 |
| 制镜像或上传 | 在持久化编译机上复用已校验的镜像对。文件损坏或丢失时重跑「生成固件」 |
| 发布 | 固件 Artifact 保留 7 天。只重跑「发布固件」，无需启动本机 Runner。重跑时从 main 取发布脚本，仍按原运行的计划和提交校验原件，跳过已上传且哈希相同的文件 |

重跑沿用原工作流定义和输入。更改菜单、编译逻辑、源码或目标后，另开增量运行。尽量保留相同设备组、分组方式、插件和 Docker，查看日志中的复用提示。旧运行使用旧流程，无法追溯应用新工作流。原件过期后，先检查本机镜像和包池，再决定是否需要重新生成。

## 发布与更新

按原运行开始时间的北京时间日期合并到每天一条 Release。相同源码系列、设备、插件和 Docker 组合只保留最新运行的完整镜像对。切换主仓库或 OpenClash 设置时也会更新同一组合。先核对新文件和哈希、更新下载链接，再移除被替代的旧文件。旧运行重跑不会覆盖更新的完整组合。

每个组合发布两份镜像、实际安装清单、包池配置和按公开文件名生成的 SHA256 校验清单。x86 另外发布 ImageBuilder 为该组合生成的 rootfs.tar.gz。同一编译组只上传一份 packages-server.zip，包含 `packages-server/web/snapshots/` 下的软件包、目标平台内核包和 APK 索引。直到最后一个引用它的组合被替换，旧 ZIP 才会清理。

手动补充说明请写在 `<!-- builder:begin -->` 和 `<!-- builder:end -->` 标记之外。修改固件内容应提交更改后重新出包，保留原文件名与校验值的对应关系。

## 编译机和下载

正式构建仅限 main。使用独立、持久化的 Linux x64 自托管 Runner，标签为 `self-hosted`、`Linux`、`X64`、`12900F`。安装 OpenWrt 编译依赖、Python 3.10+、rsync、Ruby 和 YAML。公开仓库的 Runner 应与个人文件和凭据隔离。多仓共用一台机器时分目录注册、错峰使用。

默认工作区为 `~/owrt-build`，可用 `OWRT_WORK` 指定 Linux 原生目录。WSL 同时检查 Linux 和宿主卷，`OWRT_HOST_DRIVE` 默认是 `/mnt/d`，应指向 VHDX 所在卷。以本次预检的空间估算为准。

下载方式只影响编译。默认由托管机根据本机清单下载缺失依赖，传输变化的 Git 对象和文件。自动选择中转时，增量不足 32 MiB 或未配置 Docker Hub 凭据就用 GitHub Artifact。能测速时，Docker Hub 至少快 20% 才优先使用。也可指定通道或让编译机直连。

Docker Hub 中转需在 [Actions Secrets](https://github.com/MilesPoupart/OpenWrt-Builder/settings/secrets/actions) 设置 `DOCKER_USERNAME` 和 `DOCKER_TOKEN`，授予公开缓存仓库 `milespoupart/action-openwrt-cache` 读写权限。只有托管机使用令牌，WSL 匿名读取，无需启动 Docker 服务。固件是否预装 Docker 单独选择。

## 维护

Summary 的「临时修复 · 上游检查」分别列出实际构建来源和上游参考分支。命中修复后，在隔离目录撤下对应补丁验证。检查失败会保留提示，不阻塞编译。fw4 变更还需在设备上核对 PPPoE 重拨、状态文件和转发规则。

[设备与插件规则](../../profiles/targets.json)决定选包，实际安装以 `installed.manifest` 为准。[长期 OpenClash 策略](../../data/openclash/policy.rb)随固件安装。[临时兼容补丁](../../patches/workarounds/)在对应条件下启用。
