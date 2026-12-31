from pathlib import Path
import shutil
import sys

DATA=Path(__file__).resolve().parents[1]/"data/openclash"


def install(root):
    hook=root/"etc/openclash/custom/openclash_custom_overwrite.sh"
    share=root/"usr/share/openclash"
    s=hook.read_text()
    marker="# OpenWrt-Builder policy"
    if marker not in s:
        if not s.rstrip().endswith("\nexit 0"):
            raise ValueError("Unexpected OpenClash overwrite hook")
        hook.write_text(s.rstrip()[:-6]+marker+"\n"+(DATA/"openclash_provider_fix.sh").read_text()+"\nexit 0\n")
    share.mkdir(exist_ok=True,parents=True)
    for name in ("policy.rb","openclash_isp_block_test.sh"):
        shutil.copyfile(DATA/name,share/name)
        (share/name).chmod(0o755)


if __name__=="__main__":
    install(Path(sys.argv[1]))
