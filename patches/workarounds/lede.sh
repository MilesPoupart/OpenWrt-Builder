#!/bin/bash
set -eo pipefail
source "$OWRT_BUILDER/scripts/source.sh"
python3 "$OWRT_BUILDER/patches/workarounds/ext4.py"
# Fix mt76 wireless driver
pushd package/kernel/mt76
if ! grep -Fq 'disable_usb_sg=1' Makefile; then
    [[ $(grep -Fc 'mt7662u_rom_patch.bin' Makefile) == 1 ]] || { echo "Review mt76 USB install rule"; exit 1; }
    sed -i '/mt7662u_rom_patch.bin/a\\techo mt76-usb disable_usb_sg=1 > $\(1\)\/etc\/modules.d\/mt76-usb' Makefile
fi
popd

# Use the complete upstream recipe, including its patches, until the feed catches up.
(
    cd feeds/packages/libs
    scratch=$(mktemp -d .libssh.XXXXXX)
    candidate="$scratch/new"
    github_partial_clone openwrt packages use_default_branch libs/libssh "$candidate"
    if ! diff -qr libssh "$candidate" >/dev/null; then
        mv libssh "$scratch/old"
        mv "$candidate" libssh
    fi
    rm -r -- "$scratch"
)
