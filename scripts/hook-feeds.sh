#!/bin/bash
set -eo pipefail
source "$BUILDER/scripts/source.sh"
pushd customfeeds

# Function to clone and clean up
function clone_and_cleanup() {
    local dir_path="$1"
    local author="$2"
    local repo="$3"
    local branch="$4"
    local required="$5"
    local saved="$6"

    rm -rf "$dir_path"
    github_partial_clone "$author" "$repo" "$branch" "$required" "$saved"
}

# Add luci-app-eqos
clone_and_cleanup "luci/applications/luci-app-eqos" "immortalwrt" "luci" "use_default_branch" "applications/luci-app-eqos" "luci/applications/luci-app-eqos"

# Add luci-app-softethervpn
clone_and_cleanup "luci/applications/luci-app-softethervpn" "immortalwrt" "luci" "use_default_branch" "applications/luci-app-softethervpn" "luci/applications/luci-app-softethervpn"

# Add luci-proto-modemmanager
clone_and_cleanup "luci/protocols/luci-proto-modemmanager" "immortalwrt" "luci" "use_default_branch" "protocols/luci-proto-modemmanager" "luci/protocols/luci-proto-modemmanager"

# Add dufs
clone_and_cleanup "luci/applications/luci-app-dufs" "immortalwrt" "luci" "use_default_branch" "applications/luci-app-dufs" "luci/applications/luci-app-dufs"
# Keep dufs from the base packages feed; its Rust build rules match LEDE.

# Add tmate
fetch immortalwrt/openwrt-tmate tmate

# Add gotop
clone_and_cleanup "packages/admin/gotop" "immortalwrt" "packages" "use_default_branch" "admin/gotop" "packages/admin/gotop"


# Replace watchcat with the official version
clone_and_cleanup "packages/utils/watchcat" "openwrt" "packages" "use_default_branch" "utils/watchcat" "packages/utils/watchcat"

# Replace adguardhome
clone_and_cleanup "packages/net/adguardhome" "immortalwrt" "packages" "use_default_branch" "net/adguardhome" "packages/net/adguardhome"

# add missing packages
clone_and_cleanup "luci/applications/luci-app-wireguard" "MilesPoupart" "luci" "master" "applications/luci-app-wireguard" "luci/applications/luci-app-wireguard"
clone_and_cleanup "luci/applications/luci-app-adbyby-plus" "MilesPoupart" "luci" "master" "applications/luci-app-adbyby-plus" "luci/applications/luci-app-adbyby-plus"

# replace luci-app-smartdns
rm -rf luci/applications/luci-app-smartdns
fetch pymumu/luci-app-smartdns luci/applications/luci-app-smartdns
rm -rf packages/net/smartdns
fetch MilesPoupart/openwrt-smartdns packages/net/smartdns

popd
