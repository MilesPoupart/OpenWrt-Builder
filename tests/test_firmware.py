import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "data/firmware/usr/share/builder"
sys.path.insert(0,str(ROOT / "tools"))
sys.path.insert(0,str(ROOT / ".github"))
import build
from dispatch import CHOICES, resolve
from plan import plan, render


class Firmware(unittest.TestCase):
    def test_targets(self):
        groups = plan("all", "variants", docker="both")
        self.assertEqual(sum(len(g["images"]) for g in groups),24)
        for group in groups:
            for pkg in ("ruby-json","ruby-tmpdir","ruby-zlib","sqlite3-cli","sfdisk","partx-utils","resize2fs","fdisk","openssh-sftp-server"):
                self.assertIn("CONFIG_PACKAGE_"+pkg+"=y", render(group))
                for item in group["images"]:
                    self.assertIn(pkg,item["required"])

    def test_overlay(self):
        g = plan("custom","lite","immortal/r5c")[0]
        for startup in ("standard","enhanced-grow"):
            with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, OWRT_STARTUP=startup), patch.object(build.assets,"install"):
                tree = Path(tmp)
                (tree/"files").mkdir()
                root = tree/"overlay"
                build.overlay(g,"r5c",tree,root)
                self.assertEqual((root/"etc/builder-grow.once").exists(),startup.endswith("grow"))
                self.assertEqual("smartdns" in (root/"etc/config/firmware").read_text(),startup.startswith("enhanced"))
                self.assertTrue((root/"etc/rc.d/S14builder-grow").is_file())
                for f in root.rglob("*.json"):
                    json.loads(f.read_text(encoding="utf8"))

    def test_no_publish_grow(self):
        form = {k:next(iter(v)) for k,v in CHOICES.items()}
        form.update(task="增量编译固件", lede="R2S", split=False,
                    output="增强 OpenClash + 首启扩容 · 仅存 Actions")
        env, groups = resolve(form)
        self.assertEqual(env["PUBLISH"], "false")
        self.assertEqual(env["STARTUP"], "enhanced-grow")
        self.assertTrue(all(i["name"].endswith("-autogrow") for g in groups for i in g["images"]))

    @unittest.skipUnless(shutil.which("ruby") and os.name=="posix","Ruby and Unix")
    def test_archive(self):
        subprocess.run(["ruby","-I",LIB,"-rbackup","-rtmpdir","-e",r"""
Dir.mktmpdir do |root|
  src,tmp,dst,old = %w[src tmp dst old].map { |x| File.join(root,x) }
  [src,tmp,dst,old].each { |d| Dir.mkdir(d) }
  data = %w[etc/config/ddns etc/config/network etc/config/fstab etc/shadow etc/zerotier/identity.secret
    etc/zerotier/networks.d/ab.conf etc/zerotier/peers.d/a etc/openclash/proxy_provider/nodes.yaml
    etc/smartdns/smartdns.cache root/ql/config/__pycache__/test.pyc root/ql/config/task_before.sh]
  data << 'etc/openclash/config/测试.yaml'
  data.each do |p|
    path=File.join(src,p)
    FileUtils.mkdir_p(File.dirname(path))
    File.write(path,"test")
  end
  ids = Selective.groups(Selective.paths(src),src).map { |row| row[:id] }
  file = root+'/export.tar.gz'
  raise unless Selective.export(src,ids,tmp,file) == 7
  files,verified = Selective.scan(file)
  raise unless verified && files.length == 7 && files.key?(data.last)
  raise unless Selective.restore(dst,files,['uci_ddns','clash'],old) == 2
  raise if File.exist?(dst+'/etc/config/network')
  raise unless File.read(dst+'/etc/config/ddns') == 'test'
  File.symlink(src+'/etc/shadow',dst+'/etc/config/network')
  begin
    Selective.restore(dst,files,['uci_network'],old)
    raise 'unexpected success'
  rescue RuntimeError => e
    raise unless e.message.include?('链接')
  end
  raise if Selective.group('etc/openclash/config/../evil.yaml')
  raise if Selective.group('/etc/passwd')
  system('tar','-czf',file,'-C',src,'.',exception:true)
  imported,verified = Selective.scan(file)
  raise if verified || imported.length != 7 || imported.key?('etc/config/fstab')
  File.write(tmp+'/etc/config/ddns','changed')
  system('tar','-czf',file,'-C',tmp,'.',exception:true)
  begin
    Selective.scan(file)
    raise 'unexpected success'
  rescue RuntimeError => e
    raise unless e.message.include?('校验')
  end
end
"""],check=True)

    @unittest.skipUnless(shutil.which("ruby") and shutil.which("sfdisk"), "Linux disk image tools")
    def test_disk_files_only(self):
        for label in ("dos","gpt"):
            with tempfile.TemporaryDirectory() as tmp:
                disk = Path(tmp)/"image"
                with disk.open("wb") as f:
                    f.truncate(64*1024**2)
                subprocess.run(["sfdisk",disk],input=f"label: {label}\nstart=2048,size=2048\nstart=8192,size=81920\n",
                               check=True,text=True,stdout=subprocess.DEVNULL)
                with disk.open("ab") as f:
                    f.truncate(128*1024**2)
                subprocess.run(["ruby","-I",LIB,"-rgrow","-e",r"""
disk = ARGV.fetch(0)
raise unless File.file?(disk) && !File.blockdev?(disk)
t = Grow.table(disk)
p = Grow.plan(t,262144,disk+'2')
raise unless p[:target] > p[:size] && (p[:target]+p[:start])%2048 == 0
Grow.change(disk,p[:target],true)
raise unless Grow.table(disk) == t
Grow.change(disk,p[:target],false)
after = Grow.table(disk)
t['partitions'][1]['size'] = p[:target]
raise unless t['id']==after['id'] && t['partitions']==after['partitions']
after['partitions'] << {'node'=>disk+'3'}
begin
  Grow.plan(after,262144,disk+'2')
  raise 'unexpected success'
rescue RuntimeError => e
  raise unless e.message.include?('额外分区')
end
""",disk],check=True)
