#!/bin/bash
set -eo pipefail
source "$BUILDER/scripts/source.sh"
#=================================================
# System Required: Linux
# Version: 1.0
# License: MIT
# Author: SuLingGG
# Blog: https://mlapp.cn
#=================================================



# Clone community packages to package/community
rm -rf package/base-files/files/lib/preinit/80_mount_root
cp -f "$BUILDER/80_mount_root" package/base-files/files/lib/preinit/80_mount_root

# Go
rm -rf feeds/packages/lang/golang
fetch sbwml/packages_lang_golang feeds/packages/lang/golang

# Docker ecosystem
rm -rf feeds/packages/utils/docker
rm -rf feeds/packages/utils/dockerd
rm -rf feeds/packages/utils/runc
rm -rf feeds/packages/utils/containerd
rm -rf feeds/luci/applications/luci-app-dockerman
fetch sbwml/packages_utils_docker feeds/packages/utils/docker
fetch sbwml/packages_utils_dockerd feeds/packages/utils/dockerd
fetch sbwml/packages_utils_runc feeds/packages/utils/runc
fetch sbwml/packages_utils_containerd feeds/packages/utils/containerd

mkdir -p package/community
pushd package/community

fetch sbwml/luci-app-dockerman@openwrt-24.10 luci-app-dockerman

# Add luci-app-watchcat-plus
rm -rf ../../customfeeds/luci/applications/luci-app-watchcat-plus
fetch 0x676e67/luci-app-watchcat-plus luci-app-watchcat-plus

# Add Lienol's Packages — 按需取用，避免与其它来源（sbwml / customfeeds）同名冲突
# 三个 LuCI 自带的同名版需要先删，留位给 Lienol 版
rm -rf ../../customfeeds/luci/applications/luci-app-kodexplorer
rm -rf ../../customfeeds/luci/applications/luci-app-ipsec-server
rm -rf ../../customfeeds/luci/applications/luci-app-openvpn-server
# 真正想用的 Lienol 子包（不再 clone 整个仓库，避免 other/luci-app-diskman、
# other/luci-app-dockerman、other/luci-app-adguardhome、other/parted 等同名包参与扫描）
github_partial_clone Lienol openwrt-package main luci-app-ipsec-server    luci-app-ipsec-server
github_partial_clone Lienol openwrt-package main luci-app-kodexplorer     luci-app-kodexplorer
github_partial_clone Lienol openwrt-package main luci-app-pptp-server     luci-app-pptp-server
github_partial_clone Lienol openwrt-package main luci-app-openvpn-server  luci-app-openvpn-server
github_partial_clone Lienol openwrt-package main other/luci-lib-docker    luci-lib-docker
# 清理 Lienol 默认带过来的旧 uci config，避免覆盖用户配置
rm -rf luci-app-openvpn-server/root/etc/config

# Add luci-app-socat
rm -rf ../../customfeeds/luci/applications/luci-app-socat
github_partial_clone sbwml openwrt_pkgs use_default_branch luci-app-socat luci-app-socat
# Move socat from services to network menu
sed -i 's|admin/services/socat|admin/network/socat|g' luci-app-socat/root/usr/share/luci/menu.d/luci-app-socat.json

# Add luci-app-irqbalance by QiuSimons https://github.com/QiuSimons/OpenWrt-Add
github_partial_clone QiuSimons OpenWrt-Add use_default_branch legacy/luci-app-irqbalance luci-app-irqbalance

# Add luci-app-passwall
rm -rf ../../customfeeds/luci/applications/luci-app-passwall
rm -rf ../../customfeeds/luci/applications/luci-app-passwall2
rm -rf ../../customfeeds/packages/net/chinadns-ng
rm -rf ../../customfeeds/packages/net/dns2socks
rm -rf ../../customfeeds/packages/net/geoview
rm -rf ../../customfeeds/packages/net/hysteria
rm -rf ../../customfeeds/packages/net/ipt2socks
rm -rf ../../customfeeds/packages/net/microsocks
rm -rf ../../customfeeds/packages/net/naiveproxy
rm -rf ../../customfeeds/packages/net/shadow-tls
rm -rf ../../customfeeds/packages/net/shadowsocks-libev
rm -rf ../../customfeeds/packages/net/shadowsocks-rust
rm -rf ../../customfeeds/packages/net/shadowsocksr-libev
rm -rf ../../customfeeds/packages/net/simple-obfs
rm -rf ../../customfeeds/packages/net/sing-box
rm -rf ../../customfeeds/packages/net/tcping
rm -rf ../../customfeeds/packages/net/trojan-plus
rm -rf ../../customfeeds/packages/net/tuic-client
rm -rf ../../customfeeds/packages/net/v2ray-geodata
rm -rf ../../customfeeds/packages/net/v2ray-plugin
rm -rf ../../customfeeds/packages/net/xray-core
rm -rf ../../customfeeds/packages/net/xray-plugin
fetch Openwrt-Passwall/openwrt-passwall openwrt-passwall
fetch Openwrt-Passwall/openwrt-passwall2 openwrt-passwall2
fetch Openwrt-Passwall/openwrt-passwall-packages openwrt-passwall-packages

# Add luci-app-netspeedtest
rm -rf ../../customfeeds/packages/net/ookla-speedtest
rm -rf ../../customfeeds/packages/net/homebox
rm -rf ../../customfeeds/luci/applications/luci-app-netspeedtest
fetch sirpdboy/netspeedtest netspeedtest

# Add luci-app-taskplan
rm -rf ../../customfeeds/luci/applications/luci-app-taskplan
fetch sirpdboy/luci-app-taskplan luci-app-taskplan
# 移除control菜单定义，只保留taskplan项到system菜单下
sed -i '/"admin\/control": {/,/^[[:space:]]*},$/d' luci-app-taskplan/luci-app-taskplan/root/usr/share/luci/menu.d/luci-app-taskplan.json
sed -i 's/"admin\/control\/taskplan"/"admin\/system\/taskplan"/g' luci-app-taskplan/luci-app-taskplan/root/usr/share/luci/menu.d/luci-app-taskplan.json

# Replace luci-app-netdata with sirpdboy's version (adds settings & config editor)
rm -rf ../../customfeeds/luci/applications/luci-app-netdata
fetch MilesPoupart/luci-app-netdata luci-app-netdata

# Add mosdns
rm -rf ../../customfeeds/packages/net/mosdns
rm -rf ../../customfeeds/packages/utils/v2dat
rm -rf ../../customfeeds/luci/applications/luci-app-mosdns
fetch sbwml/luci-app-mosdns luci-app-mosdns

# Add luci-app-ssr-plus
fetch fw876/helloworld helloworld

# Add luci-app-unblockneteasemusic
rm -rf ../../customfeeds/luci/applications/luci-app-unblockmusic
fetch UnblockNeteaseMusic/luci-app-unblockneteasemusic luci-app-unblockneteasemusic

# Add luci-app-vssr <M>
fetch jerrykuku/lua-maxminddb lua-maxminddb
fetch MilesPoupart/luci-app-vssr luci-app-vssr


# Add OpenClash
rm -rf ../../customfeeds/luci/applications/luci-app-openclash
github_partial_clone vernesong OpenClash use_default_branch luci-app-openclash luci-app-openclash

python3 "$BUILDER/tools/install_policy.py" luci-app-openclash/root


# Add ddnsto & linkease
# 统一取自 linkease 官方 monorepo：nas-packages（后端）+ nas-packages-luci（前端）。
# ddnsto-openwrt-package 与 nas-packages 内的 ddnsto 目前逐字节相同，但只有 monorepo 在持续维护。
github_partial_clone linkease nas-packages     use_default_branch network/services/ddnsto  ddnsto
github_partial_clone linkease nas-packages-luci use_default_branch luci/luci-app-ddnsto    luci-app-ddnsto
# 用经典版 linkease（1.7.5）。完整版 linkeasefull 装机约 207MB 且必须先在 LuCI 里选一块持久化数据盘才肯启动，
# 两者还互斥（linkeasefull.init 见到 linkease.enabled=1 会拒绝启动，且同占 8897），故只拉经典版。
# 1.7.5 起共用二进制拆到 linkease-common-bin，文件管理界面拆到 luci-lib-linkeasefile，两者缺一不可。
github_partial_clone linkease nas-packages     use_default_branch network/services/linkease            linkease
github_partial_clone linkease nas-packages     use_default_branch network/services/linkease-common-bin linkease-common-bin
github_partial_clone linkease nas-packages-luci use_default_branch luci/luci-app-linkease        luci-app-linkease
github_partial_clone linkease nas-packages-luci use_default_branch luci/luci-lib-linkeasefile    luci-lib-linkeasefile
# linkmount 已被上游删除（功能并入 linkeasefull），ffmpeg-remux 也不再被 linkease 引用，均不再拉取

# Add luci-app-onliner (need luci-app-nlbwmon)
fetch rufengsuixing/luci-app-onliner luci-app-onliner

# Add luci-app-oled (R2S Only)
fetch NateLol/luci-app-oled luci-app-oled

# add wrtbwmon
github_partial_clone brvphoenix luci-app-wrtbwmon use_default_branch luci-app-wrtbwmon luci-app-wrtbwmon
github_partial_clone brvphoenix wrtbwmon use_default_branch wrtbwmon wrtbwmon

# Add ServerChan
rm -rf ../../customfeeds/luci/applications/luci-app-serverchan
fetch tty228/luci-app-wechatpush luci-app-wechatpush

# Add luci-app-dockerman

# Add luci-theme
rm -rf ../../customfeeds/luci/themes/luci-theme-argon
rm -rf ../../customfeeds/luci/themes/luci-theme-argon-mod
rm -rf ../../customfeeds/luci/applications/luci-app-argon-config
fetch jerrykuku/luci-theme-argon luci-theme-argon
rm -rf ./luci-theme-argon/htdocs/luci-static/argon/img/bg1.jpg
cp -f "$BUILDER/data/$BACKGROUND" luci-theme-argon/htdocs/luci-static/argon/img/bg1.jpg
rm -rf ../../customfeeds/luci/themes/luci-theme-design
rm -rf ../../customfeeds/luci/applications/luci-app-design-config
fetch 0x676e67/luci-app-design-config luci-app-design-config
fetch 0x676e67/luci-theme-design luci-theme-design

# Add subconverter
fetch tindy2013/openwrt-subconverter openwrt-subconverter

# Add luci-app-lucky
rm -rf ../../customfeeds/packages/net/lucky
rm -rf ../../customfeeds/luci/applications/luci-app-lucky
fetch gdy666/luci-app-lucky luci-app-lucky

# Add openlist2
rm -rf ../../customfeeds/packages/net/openlist
rm -rf ../../customfeeds/luci/applications/luci-app-openlist
fetch sbwml/luci-app-openlist2 luci-app-openlist2
# Move openlist2 from services to nas menu
sed -i 's|admin/services/openlist2|admin/nas/openlist2|g' luci-app-openlist2/luci-app-openlist2/root/usr/share/luci/menu.d/luci-app-openlist2.json

# qbittorrent
rm -rf ../../customfeeds/packages/net/qBittorrent
rm -rf ../../customfeeds/packages/libs/rblibtorrent
rm -rf ../../customfeeds/luci/applications/luci-app-qbittorrent
fetch sbwml/luci-app-qbittorrent luci-app-qbittorrent

# Replace luci-app-diskman with sbwml's version
rm -rf ../../customfeeds/luci/applications/luci-app-diskman
fetch sbwml/luci-app-diskman luci-app-diskman

# ram free and quickfile
rm -rf ../../customfeeds/luci/applications/luci-app-ramfree
rm -rf ../../customfeeds/luci/applications/luci-app-quickfile
rm -rf ../../customfeeds/packages/utils/quickfile
rm -rf ../../customfeeds/packages/utils/ramfree
fetch sbwml/luci-app-ramfree luci-app-ramfree
fetch sbwml/luci-app-quickfile luci-app-quickfile

# easytier
rm -rf ../../customfeeds/luci/applications/luci-app-easytier
rm -rf ../../customfeeds/packages/net/easytier
fetch EasyTier/luci-app-easytier luci-app-easytier

# Add luci-app-smartdns & smartdns

# Add zerotier
rm -rf ../../customfeeds/packages/net/zerotier
rm -rf ../../customfeeds/luci/applications/luci-app-zerotier
fetch sbwml/feeds_packages_net_zerotier ../../customfeeds/packages/net/zerotier
github_partial_clone sbwml openwrt_pkgs use_default_branch luci-app-zerotier luci-app-zerotier
# Move zerotier from services to vpn menu
sed -i 's|admin/services/zerotier|admin/vpn/zerotier|g' luci-app-zerotier/root/usr/share/luci/menu.d/luci-app-zerotier.json

# Add luci-app-ustreamer
rm -rf ../../customfeeds/packages/multimedia/ustreamer
rm -rf ../../customfeeds/luci/applications/luci-app-ustreamer
github_partial_clone immortalwrt luci master applications/luci-app-ustreamer ../../customfeeds/luci/applications/luci-app-ustreamer
github_partial_clone immortalwrt packages master multimedia/ustreamer ../../customfeeds/packages/multimedia/ustreamer

# Add luci-app-wolplus
rm -rf ../../customfeeds/luci/applications/luci-app-wolplus
github_partial_clone sundaqiang openwrt-packages use_default_branch luci-app-wolplus luci-app-wolplus

# Add luci-app-poweroffdevice
fetch sirpdboy/luci-app-poweroffdevice luci-app-poweroffdevice

# Add bandix
fetch timsaya/openwrt-bandix openwrt-bandix
fetch timsaya/luci-app-bandix luci-app-bandix

# Add OpenAppFilter
rm -rf ../../customfeeds/luci/applications/luci-app-openappfilter
rm -rf ../../customfeeds/packages/net/open-app-filter
fetch destan19/OpenAppFilter OpenAppFilter

# Add luci-aliyundrive-webdav
rm -rf ../../customfeeds/luci/applications/luci-app-aliyundrive-webdav
rm -rf ../../customfeeds/packages/multimedia/aliyundrive-webdav
github_partial_clone messense aliyundrive-webdav use_default_branch openwrt/aliyundrive-webdav aliyundrive-webdav
github_partial_clone messense aliyundrive-webdav use_default_branch openwrt/luci-app-aliyundrive-webdav luci-app-aliyundrive-webdav

BASE_DIR="$(pwd)"

# 使用 find 查找所有以 /po/zh-cn 结尾的目录
find "$BASE_DIR" -type d -path "*/po/zh-cn" | while IFS= read -r zh_cn_dir; do
    # 获取 po 目录的路径
    po_dir=$(dirname "$zh_cn_dir")

    # 定义 zh_Hans 目录的路径
    zh_Hans_dir="zh_Hans"

    # 使用 pushd 进入 po 目录
    pushd "$po_dir" > /dev/null
    if [ $? -ne 0 ]; then
        echo "错误: 无法进入目录: $po_dir"
        continue
    fi

    # 检查 zh_Hans 是否已经存在（包括文件、目录或链接）
    if [ ! -e "$zh_Hans_dir" ]; then
        # 创建指向 zh-cn 的软链接 zh_Hans
        ln -s "zh-cn" "$zh_Hans_dir"
        if [ $? -eq 0 ]; then
            echo "✅ 创建软链接: $po_dir/$zh_Hans_dir -> zh-cn"
        else
            echo "❌ 错误: 无法创建软链接: $po_dir/$zh_Hans_dir"
        fi
    fi

    # 使用 popd 返回原工作目录
    popd > /dev/null
    if [ $? -ne 0 ]; then
        echo "❌ 错误: 无法返回到原工作目录"
        exit 1
    fi
done

popd

# Add Pandownload
pushd package/lean
rm -rf ../../customfeeds/packages/net/pandownload-fake-server
# This package is no longer available on master.
github_partial_clone immortalwrt packages openwrt-24.10 net/pandownload-fake-server pandownload-fake-server || exit 1
popd

# Mod zzz-default-settings
pushd package/lean/default-settings/files
sed -i '/http/d' zzz-default-settings
sed -i '/18.06/d' zzz-default-settings
export orig_version=$(grep DISTRIB_REVISION= zzz-default-settings | awk -F "'" '{print $2}')
export date_version=$(git log -1 --format=%cs)
sed -i "s/${orig_version}/${orig_version} (${date_version})/g" zzz-default-settings
popd

# Fix mt76 wireless driver
pushd package/kernel/mt76
sed -i '/mt7662u_rom_patch.bin/a\\techo mt76-usb disable_usb_sg=1 > $\(1\)\/etc\/modules.d\/mt76-usb' Makefile
popd

# Fix libssh
pushd feeds/packages/libs
rm -rf libssh
github_partial_clone openwrt packages use_default_branch libs/libssh libssh
popd

# Change default shell to zsh
sed -i '/^root:/s/\/bin\/ash/\/usr\/bin\/zsh/g' package/base-files/files/etc/passwd
