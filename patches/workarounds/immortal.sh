#!/bin/bash
set -eo pipefail
source "$OWRT_BUILDER/scripts/source.sh"
pushd package/community
# UPX 是软件包的宿主工具，统一安装和调用 hostpkg 下的版本。
sed -i 's|$(STAGING_DIR_HOST)/bin/upx|$(STAGING_DIR_HOSTPKG)/bin/upx|g' \
    helloworld/mihomo/Makefile helloworld/xray-core/Makefile
sed -i 's|$(STAGING_DIR_HOST)/bin|$(HOST_BUILD_PREFIX)/bin|g' \
    helloworld/upx/Makefile

popd
