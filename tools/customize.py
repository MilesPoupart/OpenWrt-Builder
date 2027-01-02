"""Apply the selected feed layout before indexing. Only touch an isolated tree."""
from pathlib import Path
import shutil
import subprocess
import sys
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


def rockchip_defaults(tree):
    # LEDE forces router defaults to m for per-device rootfs. Let the
    # Builder app list select LuCI apps and the optional Design theme.
    file = tree/"target/linux/rockchip/Makefile"
    anchor = "$(eval $(call BuildTarget))"
    rule = "DEFAULT_PACKAGES := $(filter-out luci-app-% luci-theme-design,$(DEFAULT_PACKAGES))"
    text = file.read_text()
    if rule in text:
        return
    if text.count(anchor) != 1:
        raise ValueError("Review LEDE Rockchip default package selection")
    file.write_text(text.replace(anchor, rule+"\n"+anchor))


def luci_versions(tree, origins):
    """Archived sources have no Git history. Only replace LuCI's default lookup."""
    mk = tree/"customfeeds/luci/luci.mk"
    text = mk.read_text()
    anchor = "define findrev\n"
    if text.count(anchor) != 1 or "define builder_findrev" in text:
        raise ValueError("Review upstream LuCI version lookup")
    # Match nested recipes and feed symlinks. Prefer overlays to their parent feed.
    versions = {}
    lines = ["builder_path := $(patsubst $(realpath $(TOPDIR))/%,%,$(realpath $(CURDIR)))"]
    for path, source in sorted(origins.items(), key=lambda item: -len(item[0])):
        if source not in versions:
            versions[source] = sources.luci_revision(*source)
        lines.extend([f"ifneq ($(filter {path} {path}/%,$(builder_path)),)",
                      f"builder_rev ?= {versions[source]}", "endif"])
    lines.extend(["findrev = $(if $(builder_rev),$(builder_rev),$(call builder_findrev,$(1)))",
                  "define builder_findrev", ""])
    mk.write_text(text.replace(anchor, "\n".join(lines)))


def lede_nginx(file):
    """Serve LuCI on both LAN ports. Preserve certificate management and other servers."""
    text = file.read_text()
    sections = re.split(r"(?m)(?=^config\s)", text)
    def server(name):
        matches = [i for i,s in enumerate(sections) if s.splitlines()[:1] == [f"config server '{name}'"]]
        if len(matches) != 1:
            raise ValueError(f"Review LEDE nginx server {name}")
        return matches[0]

    lan = server("_lan")
    redirect = server("_redirect2ssl")
    if ("option return '302 https://$host$request_uri'" not in sections[redirect]
            or not file.with_name("restrict_locally").is_file()):
        raise ValueError("Review LEDE nginx redirect and LAN restrictions")
    lines = sections[lan].splitlines()
    required = {"list include 'restrict_locally'", "list include 'conf.d/*.locations'",
                "list listen '443 ssl default_server'", "list listen '[::]:443 ssl default_server'"}
    if not required.issubset(line.strip() for line in lines):
        raise ValueError("Review LEDE nginx LAN and HTTPS defaults")
    lines[1:1] = ["\tlist listen '80 default_server'", "\tlist listen '[::]:80 default_server'"]
    sections[lan] = "\n".join(lines)+"\n"
    sections[redirect] = ""
    file.write_text("".join(sections).rstrip()+"\n")


def link_chinese(folder):
    """Legacy LuCI translations use zh-cn. ImmortalWrt discovers zh_Hans only."""
    link = folder.with_name("zh_Hans")
    if folder.is_dir() and not link.exists() and not link.is_symlink():
        link.symlink_to("zh-cn")


def install_source(tree, path, repo, sub):
    dest = tree/path
    if dest.resolve()!=dest or tree not in dest.parents:
        raise ValueError(path)
    if path.startswith("customfeeds/") and dest.is_dir():
        shutil.rmtree(dest)
    if repo!="-":
        return sources.export(repo,dest,*sub)


def customize(g, tree, luci_source):
    origins = {"customfeeds/luci": luci_source}
    if g["distro"] == "lede" and g["board"] == "rockchip":
        rockchip_defaults(tree)
    for path, repo, sub in entries(g["distro"],g["board"]):
        source = install_source(tree,path,repo,sub)
        if source and path.startswith(("customfeeds/luci/", "package/community/")):
            origins[path] = source
            if g["distro"]=="immortal" and path.startswith("customfeeds/luci/"):
                link_chinese(tree/path/"po/zh-cn")
    luci_versions(tree, origins)
    before = workaround_report.snapshot(tree,g["distro"])
    if g["distro"] == "lede":
        for repo, part in sources.LEDE_RECIPES.values():
            install_source(tree,workaround_report.PACKAGES+part,repo,[part])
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
    shutil.copyfile(ROOT/"data"/("x86.jpg" if g["board"]=="x86" else "bg1.jpg"),
                    community/"luci-theme-argon/htdocs/luci-static/argon/img/bg1.jpg")
    for folder in community.glob("**/po/zh-cn"):
        link_chinese(folder)
    if g["distro"]=="immortal":
        shutil.copyfile(ROOT/"data/immortal/nginx.config",
                        tree/"customfeeds/packages/net/nginx-util/files/nginx.config")
    else:
        lede_nginx(tree/"customfeeds/packages/net/nginx-util/files/nginx.config")
        defaults = tree/"package/lean/default-settings/files/zzz-default-settings"
        date = subprocess.check_output(["git","log","-1","--format=%cs"],cwd=tree,text=True).strip()
        text = "".join(x for x in defaults.read_text().splitlines(True) if "http" not in x and "18.06" not in x)
        defaults.write_text(re.sub(r"(DISTRIB_REVISION='[^']+)'",rf"\1 ({date})'",text))
    passwd = tree/"package/base-files/files/etc/passwd"
    passwd.write_text(re.sub(r"(?m)^(root:.*:)/bin/ash$",r"\1/usr/bin/zsh",passwd.read_text()))
    return before
