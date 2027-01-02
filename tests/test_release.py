import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
sys.path.insert(0,str(ROOT/"patches/workarounds"))
import build
import customize
import ext4
import release
import resume
import sources


def pair(name, run):
    kind = "combined-efi" if "-x86-" in name else "sysupgrade"
    return [dict(name=f"{name}-r{run}-{fs}-{kind}.img.gz",digest="sha256:"+"a"*64,
                 size=100,state="uploaded",id=run*10+i) for i,fs in enumerate(release.PAIR)]


class Release(unittest.TestCase):
    def test_companion_files_and_integrity(self):
        import hashlib
        import zipfile
        for device in ("r2s","x86"):
            with self.subTest(device=device), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                g = build.plan("custom","variants","lede/"+device)[0]
                group = g["id"]
                out = root/f"firmware-{group}-5"
                out.mkdir()
                tree = root/"tree"
                for repo in ("packages/test/base",f"targets/{g['board']}/{g['sub']}/packages"):
                    feed = tree/"bin"/repo
                    feed.mkdir(parents=True)
                    (feed/"test.apk").write_bytes(b"package")
                    (feed/"packages.adb").write_bytes(b"index")
                    (feed/"private.key").write_text("exclude")
                digest = release.archive_feed(tree,g,out)
                self.assertEqual(release.archive_feed(tree,g,out),digest)
                with zipfile.ZipFile(out/release.FEED_ZIP) as z:
                    self.assertEqual(len(z.namelist()),4)
                    self.assertTrue(all(n.startswith("packages-server/web/snapshots/") and
                                        n.endswith((".apk","packages.adb")) for n in z.namelist()))
                names = [i["name"] for i in g["images"]]
                matrix = {"include":[dict(group=group,core=g["core"],images=names,attachments=True)]}
                resume.save(out/"complete.json",dict(group=g,server_sha256=digest))
                for item in g["images"]:
                    variant = item["name"]
                    folder = out/variant
                    folder.mkdir()
                    resume.save(folder/"profile.json", item)
                    (folder/"installed.manifest").write_text("kernel - 6.18.71~abi-r1")
                    (folder/"config.buildinfo").write_text("CONFIG_IB=y")
                    kind = "sysupgrade" if device=="r2s" else "combined-efi"
                    if device == "x86":
                        (folder/"rootfs.tar.gz").write_bytes(b"root")
                    for fs in release.PAIR:
                        (folder/f"{variant}-{fs}-{kind}.img.gz").write_bytes(b"firmware")
                    sums = [build.digest(f)+"  "+f.name for f in folder.iterdir()]
                    (folder/"sha256sums").write_text("\n".join(sums))
                    self.assertTrue(resume.valid(folder,item,build.digest))
                files = release.verified(root,matrix,5)
                self.assertEqual(len({n for v in files.values() for n in v if n.endswith(".zip")}),1)
                for name, parts in files.items():
                    self.assertEqual(len(parts),7 if device=="x86" else 6)
                    sums = parts[name+"-r5-sha256sums"][0].read_text().splitlines()
                    self.assertEqual(len(sums),len(parts)-1)
                    for line in sums:
                        sha, filename = line.split("  ")
                        self.assertEqual(sha,hashlib.sha256(parts[filename][0].read_bytes()).hexdigest())
                damaged = folder/("rootfs.tar.gz" if device=="x86" else "config.buildinfo")
                damaged.write_bytes(b"bad")
                self.assertFalse(resume.valid(folder,item,build.digest))
                with self.assertRaisesRegex(ValueError,"Damaged artifact"):
                    release.verified(root,matrix,5)
                (out/release.FEED_ZIP).write_bytes(b"bad")
                with self.assertRaisesRegex(ValueError,"package repository"):
                    release.verified(root,matrix,5)
                (feed/"packages.adb").unlink()
                with self.assertRaisesRegex(ValueError,"APK index"):
                    release.archive_feed(tree,g,out)

    def test_preserve_shared_server_until_last_variant_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            key="lede-r2s-lite"
            sibling="lede-r5c-full"
            old,other=pair(key,1),pair(sibling,1)
            old_index=dict(name="lede-rockchip-r1-packages-server.zip",id=67,state="uploaded")
            old_manifest=dict(name=key+"-r1-installed.manifest",id=68,state="uploaded")
            assets=[old_index,old_manifest,*old,*other,*pair(key,2)]
            rel=dict(id=10,draft=False,body="",tag_name="2027-01-02")
            with patch.object(release.subprocess,"check_output",return_value=json.dumps([[rel]])), \
                 patch.object(release,"current_assets",return_value=assets), \
                 patch.object(release,"api",return_value=rel) as api:
                def deleted():
                    api.reset_mock()
                    release.publish(rel["tag_name"],2,"u/r",{key:{a["name"]:(Path(tmp)/"f",a["digest"])
                                    for a in pair(key,2)}},"commit")
                    return [int(c.args[0].split("/")[-1]) for c in api.call_args_list
                            if len(c.args)>1 and c.args[1]=="DELETE"]
                deleted_first=deleted()
                self.assertNotIn(67,deleted_first)
                self.assertIn(68,deleted_first)
                assets.extend(pair(sibling,2))
                self.assertIn(67,deleted())

    def test_x86_imagebuilder_rootfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            config = tree/".config"
            config.write_text("CONFIG_IB=y\n# CONFIG_TARGET_ROOTFS_TARGZ is not set\n")
            build.enable_rootfs(tree)
            build.enable_rootfs(tree)
            self.assertEqual(config.read_text(),"CONFIG_IB=y\nCONFIG_TARGET_ROOTFS_TARGZ=y\n")
            with self.assertRaises(ValueError):
                build.collect_rootfs(tree,tree)
            (tree/"lede-x86-generic-rootfs.tar.gz").write_bytes(b"generic")
            build.collect_rootfs(tree,tree)
            self.assertEqual((tree/"rootfs.tar.gz").read_bytes(),b"generic")
            (tree/"immortal-x86-generic-targz-rootfs.tar.gz").write_bytes(b"variant")
            build.collect_rootfs(tree,tree)
            self.assertEqual((tree/"rootfs.tar.gz").read_bytes(),b"variant")

    def test_manifest_kernel(self):
        for v in ("6.18.65-1-abc","6.18.65~abc-r1","6.18.65"):
            self.assertEqual(release.kernel_version("kernel - "+v+"\nkmod-usb - 1"),"6.18.65")
        with self.assertRaises(ValueError):
            release.kernel_version("kmod-usb - 6.12.122")
        key = "lede-r2s-lite"
        files = pair(key,2)
        for asset in files:
            asset["name"]=asset["name"].replace(".img.gz","-linux6.18.65.img.gz")
        self.assertIn("6.18.65 | lite",release.notes("",files,{key:2},"u/r","tag"))
        files[0]["name"]=files[0]["name"].replace("6.18.65","6.18.66")
        self.assertEqual(release.inventory(pair(key,1)+files)[key],1)

    def test_daily_release_keeps_sources_separate(self):
        a = pair("lede-r2s-lite", 1)
        b = pair("immortal-r5c-full-docker", 2)
        for owner, assets in [("MilesPoupart", a), ("immortalwrt", b)]:
            for item in assets:
                item["name"] = item["name"].replace(".img.gz", f"-linux6.18.71-src-{owner}.img.gz")
        text = release.notes("", a+b, release.inventory(a+b), "user/repo", "day")
        self.assertIn("github.com/MilesPoupart/lede", text)
        self.assertIn("github.com/immortalwrt/immortalwrt/tree/openwrt-25.12", text)
        self.assertEqual(release.inventory(a[:1]+pair("lede-r2s-lite",1)[1:]), {})

    def test_all_variants_and_manual_notes(self):
        images = [i for g in build.plan("all","variants",docker="both") for i in g["images"]]
        assets = [a for item in images for a in pair(item["name"],123)]
        winners = release.inventory(assets)
        self.assertEqual(len(winners),24)
        text = release.notes("manual",assets,winners,"user/repo","2026-01-01")+"\nfooter"
        self.assertEqual(text,release.notes(text,assets,winners,"user/repo","2026-01-01"))
        self.assertEqual(text.count("/releases/download/"),48)
        self.assertTrue(text.startswith("manual") and text.endswith("footer"))
        with self.assertRaises(ValueError):
            release.notes(text.replace(release.END,""),assets,winners,"repo","date")

    def test_draft_checks_existing_tag(self):
        tag = "2027-01-02"
        ref = {"ref":"refs/tags/"+tag,"object":{"sha":"original"}}
        for refs, sha in (([], "original"), ([ref], "original"), ([ref], "other")):
            with patch.object(release.subprocess,"check_output",return_value="[[]]"), \
                 patch.object(release,"api",side_effect=[refs, {"immutable":True}]) as api:
                conflict = bool(refs) and sha != "original"
                with self.assertRaisesRegex(ValueError,"different commit" if conflict else "immutable"):
                    release.publish(tag, 5, "u/r", {}, sha)
                if conflict:
                    api.assert_called_once()
                else:
                    self.assertEqual(api.call_args.kwargs.get("target_commitish"), None if refs else sha)

    def test_publish_retry_and_out_of_order(self):
        key = "lede-r2s-lite"
        old = pair(key,1)
        extra = pair("immortal-x86-full-docker",1)
        new = pair(key,2)
        existing = old + extra + new[:1]
        rel = dict(tag_name="2026-01-01",id=10,draft=False,body="manual")
        with tempfile.TemporaryDirectory() as tmp, patch.object(release.subprocess,"check_output",
                return_value=json.dumps([[rel]])),patch.object(release,"api",return_value=rel) as api, \
                patch.object(release,"current_assets",return_value=existing), \
                patch.object(release.subprocess,"run") as upload,patch.object(release.os,"link"):
            files = {key:{a["name"]:(Path(tmp)/"file",a["digest"]) for a in new}}
            def send(run):
                release.publish(rel["tag_name"],run,"u/r",files,"commit")
            with self.assertRaises(ValueError):
                send(2)
            upload.assert_called_once()
            api.assert_not_called()
            existing.append(new[1])
            send(2)
            upload.assert_called_once()
            calls = api.call_args_list
            self.assertEqual(calls[1].args[1],"PATCH")
            self.assertIn("immortal-x86-full-docker",calls[1].kwargs["body"])
            self.assertEqual([c.args[0].split("/")[-1] for c in calls[2:]],["10","11"])
            existing[:]=extra+new
            api.reset_mock()
            send(1)
            self.assertIn("-r2-",api.call_args_list[1].kwargs["body"])
            self.assertEqual(api.call_count,2)

    def test_group_directories_do_not_fall_back_to_other_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for group in ("lede-rockchip", "immortal-x86"):
                folder = root/("firmware-"+group+"-5")
                folder.mkdir()
                self.assertEqual(release.artifact_dir(root,group,5,2),folder)
            (root/"complete.json").touch()
            for count in (1,2):
                with self.assertRaises(ValueError):
                    release.artifact_dir(root,"lede-rockchip",5,count)

    def test_multiple_groups_and_missing_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            groups = []
            for group,variant,kind in (("lede-rockchip","lede-r2s-lite","sysupgrade"),
                                       ("immortal-x86","immortal-x86-full","combined-efi")):
                out = root/f"firmware-{group}-5"
                out.mkdir()
                groups.append(dict(group=group,images=[variant]))
                resume.save(out/"complete.json",{"group":{"id":group,"images":[{"name":variant}]}})
                folder = out/variant
                folder.mkdir()
                (folder/"installed.manifest").write_text("kernel - 6.18.71~abc-r1")
                for fs in release.PAIR:
                    image = folder/f"{variant}-{fs}-{kind}.img.gz"
                    image.write_bytes(b"firmware")
                sums = [build.digest(f)+"  "+f.name for f in folder.iterdir()]
                (folder/"sha256sums").write_text("\n".join(sums))
            matrix = {"include": groups}
            self.assertEqual(len(release.verified(root,matrix,5)),2)
            image.unlink()
            with self.assertRaises((ValueError, FileNotFoundError)):
                release.verified(root,matrix,5)

    def test_resume_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            group = "lede-rockchip"
            out = root/"firmware-lede-rockchip-5"
            out.mkdir()
            item = {"name":"lede-r2s-lite","device":"r2s"}
            matrix = {"include":[dict(group=group,images=[item["name"]])]}
            resume.save(out/"complete.json",{"group":{"id":group,"images":[item]}})
            def make(folder):
                resume.save(folder/"profile.json",item)
                for name in ["installed.manifest","config.buildinfo",
                             "lede-r2s-lite-ext4-sysupgrade.img.gz","lede-r2s-lite-squashfs-sysupgrade.img.gz"]:
                    (folder/name).write_text("kernel - 6.12.122~abc-r1" if name=="installed.manifest" else "ok")
                (folder/"sha256sums").write_text("".join(build.digest(f)+"  "+f.name+"\n" for f in folder.iterdir()))
            gen = Mock(side_effect=make)
            resume.render(out,item,build.digest,gen)
            resume.render(out,item,build.digest,gen)
            gen.assert_called_once()
            self.assertEqual(len(release.verified(root,matrix,5)[item["name"]]),2)
            self.assertEqual(len(release.verified(out,matrix,5)[item["name"]]),2)
            wrong = {"include":[dict(group="immortal-x86",images=[item["name"]])]}
            with self.assertRaises(ValueError):
                release.verified(out,wrong,5)
            with self.assertRaisesRegex(ValueError, "Wrong artifact variants"):
                release.verified(out, {"include":[dict(group=group, images=["lede-r2s-full"])]}, 5)
            next(out.glob("*/*.img.gz")).write_text("damaged")
            with self.assertRaises(ValueError):
                release.verified(out,matrix,5)
            with self.assertRaises(ValueError):
                release.verified(root,matrix,5)
            resume.render(out,item,build.digest,gen)
            self.assertEqual(gen.call_count,2)

    def test_pending_make(self):
        g = build.plan("primary")[0]
        args = build.argparse.Namespace(stage="pool",mode="clean",jobs=1)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,GITHUB_RUN_ID="52"), \
                patch.object(build,"capacity"),patch.object(build,"check_config"), \
                patch.object(build,"prepare") as prep,patch.object(build,"outputs",return_value=[]), \
                patch.object(build,"run",side_effect=[None,None,None,None,RuntimeError("world"),None,None]):
            def prepare(group,tree):
                tree.mkdir()
                (tree/".config").write_text("CONFIG_TEST=y\n")
                (tree.parent/"inputs.jsonl").write_text("")
                if os.name=="nt":
                    # This test exercises make resume. Windows lacks symlink privileges.
                    (tree/"dl").mkdir()
                    (tree/"dl"/"cached").touch()
            prep.side_effect=prepare
            with self.assertRaisesRegex(RuntimeError,"world"):
                build.execute(g,args,Path(tmp).resolve())
            build.execute(g,args,Path(tmp).resolve())
            prep.assert_called_once()

    def test_lede_nginx_preserves_tls_and_other_servers(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"nginx.config"
            file.with_name("restrict_locally").write_text("deny all;\n")
            extra = "config server 'custom'\n\tlist listen '8080'\n"
            template = """config server '_lan'
    list listen '443 ssl default_server'
    list listen '[::]:443 ssl default_server'
    list include 'restrict_locally'
    list include 'conf.d/*.locations'
    option uci_manage_ssl 'self-signed'
config server '_redirect2ssl'
    list listen '80'
    option return '302 https://$host$request_uri'
""" + extra
            file.write_text(template)
            customize.lede_nginx(file)
            result = file.read_text()
            self.assertNotIn("_redirect2ssl",result)
            self.assertNotIn("302 https",result)
            self.assertTrue(result.endswith(extra))
            for line in template.split("config server '_redirect2ssl'")[0].splitlines():
                self.assertIn(line,result)
            for addr in ("80","[::]:80"):
                self.assertEqual(result.count(f"list listen '{addr} default_server'"),1)
            for bad in ("restrict_locally","443 ssl default_server","302 https"):
                file.write_text(template.replace(bad,"changed"))
                with self.assertRaises(ValueError):
                    customize.lede_nginx(file)

    def test_feed_layout_and_ext4(self):
        for distro in ("lede","immortal"):
            for board in ("rockchip","x86"):
                entries = list(customize.entries(distro,board))
                self.assertEqual(any("mudb-server" in e[0] for e in entries),board=="x86")
                for _,repo,_ in entries:
                    if repo!="-":
                        sources.remote(repo)
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/"80_mount_root"
            file.write_text("\t[ -f /sysupgrade.tgz -o -f /tmp/sysupgrade.tar ] && {\n")
            ext4.apply(file)
            ext4.apply(file)
            self.assertEqual(file.read_text().count("remount,rw"),1)
