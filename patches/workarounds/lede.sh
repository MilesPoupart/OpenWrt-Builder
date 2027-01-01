#!/bin/bash
set -eo pipefail
source "$BUILDER/scripts/source.sh"
python3 "$BUILDER/patches/workarounds/ext4.py"
# Fix mt76 wireless driver
pushd package/kernel/mt76
sed -i '/mt7662u_rom_patch.bin/a\\techo mt76-usb disable_usb_sg=1 > $\(1\)\/etc\/modules.d\/mt76-usb' Makefile
popd

# Fix libssh
pushd feeds/packages/libs
rm -rf libssh
github_partial_clone openwrt packages use_default_branch libs/libssh libssh
popd
