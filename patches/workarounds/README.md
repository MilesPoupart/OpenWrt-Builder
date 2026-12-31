# 临时编译修复

ImmortalWrt 的 adguard_go.py 只适配已核对的 AdGuardHome 1.0.3-r1 配方与 Go 1.27，在上游改用正确的主机依赖后跳过。LEDE 单独调用 fix-python-package-compat.py。两套源码共用 tuic-client.py。它接收 OpenWrt 源码根目录，在准备好社区包后检查。只移除指定 SHA-256 的旧补丁，要求 TUIC 2.1.0 的 PKG_HASH 同时匹配。上游删除补丁后自动跳过。若有同名新补丁，先人工核对，不要更新摘要来强制删除它。退场时同步删除 tools/build.py 中的调用点。

optional 下的补丁默认关闭。它们修改的是 packages feed 的构建配方，不要放入上游包的 patches 子目录，也不要自动遍历本目录。仅在独立构建树的 customfeeds/packages 下对单个文件先运行 git apply --check，再按需要应用并重新生成元数据。

|补丁|启用条件|验收与撤销|
|---|---|---|
|libidn2-2.3.7-relink.patch|2.3.7-r1 的内部 libunistring.la 与外部 -lunistring 冲突|清该包后编译并触发二次链接。内部应使用 libunistring-compat.la，外部仍链接系统库。上游修复或不再复现后停用|
|adguardhome-1.0.1-go-host.patch|1.0.1-r2 声明 golang1.27/host，替换 Go 后缺少该 provider，且 golang/host 确实能满足源码版本|检查 host Go 版本和实际依赖图，单包重建。官方 provider 恢复或配方修正后停用|

这两份备用补丁仅在 12 月 18 日构建树的配方上做了应用检查。启用或撤销都应更新锁摘要并使旧包缓存失效。
