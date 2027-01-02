"""Apply the selected feed layout before indexing. Only touch an isolated tree."""
from pathlib import Path
import shutil
import subprocess
import sys
import os
import re
import sources
import workaround_report
from plan import ROOT


def entries(distro, board):
    seen = set()
    for section in ("common", distro):
        for line in (ROOT/"profiles/sources"/(section+".txt")).read_text().splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            path, repo, *sub = line.split()
            if not re.fullmatch(r"(customfeeds|package/community|package/lean)/[\w+./-]+",path):
                raise ValueError(path)
            if ".." in Path(path).parts or path in seen or len(sub)>1:
                raise ValueError(path)
            seen.add(path)
            if path.endswith("/luci-app-ssr-mudb-server") and board!="x86":
                continue
            yield path, repo, sub


def customize(g, tree):
    for path, repo, sub in entries(g["distro"],g["board"]):
        dest = tree/path
        if dest.resolve()!=dest or tree not in dest.parents:
            raise ValueError(path)
        if path.startswith("customfeeds/") and dest.is_dir():
            shutil.rmtree(dest)
        if repo!="-":
            sources.export(repo,dest,*sub)
    before = workaround_report.snapshot(tree,g["distro"])
    community = tree/"package/community"
    for script in ("patches/workarounds/luci-menu/openvpn-server.py","scripts/luci_menus.py"):
        subprocess.run([sys.executable,ROOT/script],cwd=community,check=True)
    subprocess.run([sys.executable,ROOT/"tools/install_policy.py","luci-app-openclash/root"],
                   cwd=community,check=True)
    for app, menu in (("socat","network"),("zerotier","vpn"),("openlist2","nas")):
        name = "luci-app-"+app
        base = community/name
        if app=="openlist2":
            base /= name
        file = base/"root/usr/share/luci/menu.d"/(name+".json")
        text = file.read_text().replace("admin/services/"+app,"admin/"+menu+"/"+app)
        if "admin/"+menu+"/"+app not in text:
            raise ValueError(file)
        file.write_text(text)
    shutil.copyfile(ROOT/"data"/os.environ["BACKGROUND"],
                    community/"luci-theme-argon/htdocs/luci-static/argon/img/bg1.jpg")
    for folder in community.glob("**/po/zh-cn"):
        link = folder.with_name("zh_Hans")
        if folder.is_dir() and not link.exists() and not link.is_symlink():
            link.symlink_to("zh-cn")
    if g["distro"]=="immortal":
        shutil.copyfile(ROOT/"data/immortal/nginx.config",
                        tree/"customfeeds/packages/net/nginx-util/files/nginx.config")
    else:
        nginx = tree/"customfeeds/packages/net/nginx-util/files/nginx.config"
        if nginx.is_file() and (nginx.parent/"restrict_locally").is_file():
            nginx.write_text(nginx.read_text().replace("#list include 'restrict_locally'", "list include 'restrict_locally'"))
        defaults = tree/"package/lean/default-settings/files/zzz-default-settings"
        date = subprocess.check_output(["git","log","-1","--format=%cs"],cwd=tree,text=True).strip()
        text = "".join(x for x in defaults.read_text().splitlines(True) if "http" not in x and "18.06" not in x)
        defaults.write_text(re.sub(r"(DISTRIB_REVISION='[^']+)'",rf"\1 ({date})'",text))
    passwd = tree/"package/base-files/files/etc/passwd"
    passwd.write_text(re.sub(r"(?m)^(root:.*:)/bin/ash$",r"\1/usr/bin/zsh",passwd.read_text()))
    return before
