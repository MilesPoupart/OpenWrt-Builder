"""Temporary repairs on the unpacked ImageBuilder only. Never edit the pool."""
from pathlib import Path
import re
import shutil

OLD = "$(if $(IB),,awk -i inplace"
END = "$(1)/usr/lib/opkg/status) ;"


def affected(makefile, rootfs):
    # LEDE a97620fc set IB before prepare_rootfs. Retire when upstream
    # removes the empty command and both Rockchip sysupgrade images pass.
    return (re.search(r"(?m)^IB\s*:?=\s*1\s*$", makefile) is not None
            and OLD in rootfs and END in rootfs.partition(OLD)[2].split("fi;", 1)[0])


def ext4(ib, tree):
    # Retire after LEDE updates make-ext4fs and both boot and root pass e2fsck.
    recipe = tree/"tools/make-ext4fs/Makefile"
    if "PKG_SOURCE_VERSION:=5c201be7d72aff735da27e17c29852e0cefe3e52" not in recipe.read_text().splitlines():
        return
    wrapper = ib/"staging_dir/host/bin/builder-ext4"
    shutil.copyfile(Path(__file__).with_name("ext4.sh"), wrapper)
    wrapper.chmod(0o755)
    for name in ("include/image.mk", "scripts/gen_image_generic.sh",
                 "target/linux/rockchip/image/Makefile"):
        path = ib/name
        if path.is_file():
            text = path.read_text()
            fixed = text.replace("make_ext4fs -L rootfs ", "builder-ext4 -L rootfs ")
            fixed = fixed.replace("make_ext4fs -J -L ", "builder-ext4 -J -L ")
            if fixed != text:
                path.write_text(fixed)


def apply(ib, distro, tree=None):
    if distro == "lede" and tree is not None:
        ext4(ib, tree)
    path = ib/"include/rootfs.mk"
    text = original = path.read_text()
    if distro == "lede" and affected((ib/"Makefile").read_text(), text):
        text = text.replace(OLD, "$(if $(IB),:,awk -i inplace", 1)
        print("ImageBuilder: LEDE prepare_rootfs empty command repaired")
    # Both trees extract APK post-install scripts into the new root here.
    anchor = "for script in $$IPKG_POSTINST_PATH; do"
    hook = 'python3 "$(TOPDIR)/builder-apk.py" || exit 1; \\\n\t\t'
    if (anchor in text and hook not in text and "lib/apk/db/scripts.tar" in text
            and "CONFIG_USE_APK=y" in (ib/".config").read_text().splitlines()):
        shutil.copyfile(Path(__file__).with_name("apk.py"), ib/"builder-apk.py")
        text = text.replace(anchor, hook + anchor, 1)
    if original != text:
        path.write_text(text)
