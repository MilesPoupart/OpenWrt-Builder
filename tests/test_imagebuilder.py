import runpy
from pathlib import Path
import tempfile
import unittest

FIXES = Path(__file__).resolve().parents[1]/"patches/workarounds/imagebuilder"


class ImageBuilder(unittest.TestCase):
    def test_empty_command_only_on_affected_lede(self):
        apply = runpy.run_path(str(FIXES/"prepare.py"))["apply"]
        old = "$(if $(IB),,awk -i inplace ... $(1)/usr/lib/opkg/status) ;"
        with tempfile.TemporaryDirectory() as tmp:
            ib = Path(tmp)
            (ib/"include").mkdir()
            path = ib/"include/rootfs.mk"
            for distro, flag, hit in (("lede", "IB:=1", True), ("lede", "", False),
                                      ("immortal", "IB:=1", False)):
                (ib/"Makefile").write_text(flag)
                path.write_text(old)
                apply(ib, distro)
                apply(ib, distro)
                self.assertEqual(path.read_text(), old.replace(",,", ",:,") if hit else old)

    def test_legacy_postinsts_only(self):
        repair = runpy.run_path(str(FIXES/"apk.py"))["repair"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            db = root/"lib/apk/db"
            db.mkdir(parents=True)
            init = root/"etc/init.d/easytier"
            init.parent.mkdir(parents=True)
            init.touch(mode=0o644)
            old = db/"luci-app-easytier-2.7.0.X1.post-install"
            old.write_text("#!/bin/sh\ndefault_postinst\nchmod +x /etc/init.d/easytier\n")
            new = db/"luci-app-onliner-2.0.X1.post-install"
            new.write_text("#!/bin/sh\ndefault_postinst\n")
            repair(root)
            repair(root)
            self.assertTrue(init.stat().st_mode & 0o100)
            self.assertEqual(old.read_text().count("IPKG_INSTROOT"), 1)
            self.assertIn('default_postinst\n[ -z "$IPKG_INSTROOT" ] || exit 0\n', old.read_text())
            self.assertEqual(new.read_text(), "#!/bin/sh\ndefault_postinst\n")
