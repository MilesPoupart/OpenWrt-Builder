"""Route the existing delta through Actions or a public, single-layer OCI image."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from http.client import HTTPException
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from relay import files, message, valid

REPO = "milespoupart/action-openwrt-cache"
BASE = "https://registry-1.docker.io/v2/" + REPO
MIB = 1024 ** 2
CHUNK = 32 * MIB
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def fetch(url, token="", start=None, length=None):
    request = urllib.request.Request(url)
    if token:
        # CDN redirects get only the signed URL, never a registry or Actions token.
        request.add_unredirected_header("Authorization", "Bearer " + token)
    if "/manifests/" in url:
        request.add_header("Accept", "application/vnd.oci.image.manifest.v1+json, "
                           "application/vnd.docker.distribution.manifest.v2+json, "
                           "application/vnd.oci.image.index.v1+json, "
                           "application/vnd.docker.distribution.manifest.list.v2+json")
    if start is not None:
        end = start + length - 1
        request.add_header("Range", f"bytes={start}-{end}")
    with urllib.request.urlopen(request, timeout=25) as response:
        if start is None:
            return response.read(2 * MIB)
        if response.status != 206 or not response.headers.get("Content-Range", "").startswith(
                f"bytes {start}-{end}/"):
            raise ValueError("Unexpected byte range")
        data = response.read(length + 1)
        if len(data) != length:
            raise ValueError("Incomplete byte range")
        return data


def anonymous():
    url = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:" + REPO + ":pull"
    return json.loads(fetch(url))["token"]


def checked(data, digest):
    if "sha256:" + hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Manifest digest mismatch")


def manifest(ref, token):
    raw = fetch(BASE + "/manifests/" + ref, token)
    if DIGEST.fullmatch(ref):
        checked(raw, ref)
    data = json.loads(raw)
    if "manifests" in data:
        child = next(m["digest"] for m in data["manifests"]
                     if m.get("platform", {}).get("architecture") == "amd64")
        if not DIGEST.fullmatch(child):
            raise ValueError("Bad child manifest")
        return manifest(child, token)
    return data["layers"]


def probe(root):
    # Only sample on a cold start, using existing public data, never a second delta upload.
    path = root / "inventory.json"
    inventory = json.loads(path.read_text())
    if inventory["refs"] or inventory["downloads"]:
        return
    try:
        api = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + "/actions/artifacts"
        gh = os.environ["GH_TOKEN"]
        artifacts = json.loads(fetch(api + "?per_page=50", gh))["artifacts"]
        aid = next(int(a["id"]) for a in artifacts if a["name"].startswith("delta-")
                   and not a["expired"] and a["size_in_bytes"] >= CHUNK)
        token = anonymous()
        layer = max(manifest("oprk_r5c_docker_lite", token), key=lambda x: x["size"])
        samples = {}
        for name, url, key in [("artifact", f"{api}/{aid}/zip", gh),
                               ("docker", BASE + "/blobs/" + layer["digest"], token)]:
            start = time.monotonic()
            fetch(url, key, 0, CHUNK)
            samples[name] = round(CHUNK / MIB / (time.monotonic() - start), 3)
        inventory["speeds"] = samples
        path.with_suffix(".probe").write_text(json.dumps(inventory))
        path.with_suffix(".probe").replace(path)
        message(f"首次测速 · Artifact {samples['artifact']} MiB/s，Docker Hub {samples['docker']} MiB/s")
    except (OSError, HTTPException, ValueError, KeyError, StopIteration, TimeoutError):
        message("没有可用的对照样本或测速失败，改按增量大小选择。")


def choose(route, size, configured, speeds):
    if route == "artifact":
        return "指定使用 GitHub Artifact"
    if route == "auto" and size < CHUNK:
        return "增量不足 32 MiB"
    if not configured:
        if route == "docker":
            raise ValueError("请先配置 Actions Secrets 中的 DOCKER_USERNAME 和 DOCKER_TOKEN")
        return "未配置 Docker Hub 凭据"
    if route == "auto" and speeds and speeds["docker"] < speeds["artifact"] * 1.2:
        return "当前 Docker Hub 测速优势不足 20%"
    return ""


def push(root, delta):
    user = os.environ["OWRT_DOCKER_USERNAME"]
    password = os.environ.pop("OWRT_DOCKER_TOKEN")
    # Keep a bounded set of new tags. Each receiving job uses its exact immutable digest.
    tag = "builder-" + str(int(os.environ["GITHUB_RUN_NUMBER"]) % 16)
    with tempfile.TemporaryDirectory() as config:
        env = dict(os.environ, DOCKER_CONFIG=config)
        subprocess.run(["docker", "login", "-u", user, "--password-stdin"],
                       input=password.encode(), env=env, check=True, timeout=60)
        meta = root / "image-meta.json"
        subprocess.run(["docker", "buildx", "build", "--push", "--provenance=false",
                        "--sbom=false", "--metadata-file", str(meta), "-t", REPO + ":" + tag,
                        "-f", "-", str(delta)], env=env, input=b"FROM scratch\nCOPY . /delta/\n",
                       check=True, timeout=1800)
        digest = json.loads(meta.read_text())["containerimage.digest"]
        if not DIGEST.fullmatch(digest) or len(manifest(digest, anonymous())) != 1:
            raise ValueError("Expected one public Docker layer")
        return digest


def send(root):
    delta = root / "delta"
    route = os.environ["OWRT_ROUTE"]
    size = sum(p.stat().st_size for _, p in files(delta))
    speeds = json.loads((root / "inventory.json").read_text()).get("speeds")
    configured = bool(os.getenv("OWRT_DOCKER_USERNAME") and os.getenv("OWRT_DOCKER_TOKEN"))
    reason = choose(route, size, configured, speeds)
    if not reason:
        try:
            digest = push(root, delta)
        except (OSError, HTTPException, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
            if route != "auto":
                raise
            reason = "Docker Hub 推送或匿名读取检查失败"
        else:
            with open(os.environ["GITHUB_OUTPUT"], "a") as out:
                print("channel=docker", file=out)
                print("digest=" + digest, file=out)
            message(f"中转 · Docker Hub，增量 {size/MIB:.2f} MiB。仅上传本次缺少的文件和索引。")
            return
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("channel=artifact", file=out)
    message(f"中转 · GitHub Artifact，增量 {size/MIB:.2f} MiB。{reason}。")


class Blob:
    """Stream bounded ranges, retrying just the missing range."""
    def __init__(self, layer):
        self.size = layer["size"]
        self.digest = layer["digest"]
        if not DIGEST.fullmatch(self.digest) or self.size <= 0:
            raise ValueError("Invalid layer")
        self.offset = 0
        self.buffer = memoryview(b"")
        self.sha = hashlib.sha256()
        self.token = ""

    def read(self, n):
        if not self.buffer and self.offset < self.size:
            length = min(CHUNK, self.size - self.offset)
            for attempt in range(4):
                try:
                    if not self.token:
                        self.token = anonymous()
                    data = fetch(BASE + "/blobs/" + self.digest, self.token, self.offset, length)
                    break
                except (OSError, HTTPException, ValueError) as exc:
                    if attempt == 3:
                        raise RuntimeError(f"下载分段失败，偏移 {self.offset}") from exc
                    self.token = ""
                    time.sleep(2 ** attempt)
            self.sha.update(data)
            self.offset += length
            self.buffer = memoryview(data)
            print(f"Docker Hub {self.offset/MIB:.1f}/{self.size/MIB:.1f} MiB", flush=True)
        result = self.buffer[:n].tobytes()
        self.buffer = self.buffer[n:]
        return result


def extract(stream, dest):
    with tarfile.open(fileobj=stream, mode="r|*", bufsize=256*1024) as archive:
        for entry in archive:
            path = Path(entry.name)
            if not valid(path) or path.parts[0] != "delta":
                raise ValueError("Unexpected file path")
            if entry.isdir():
                continue
            if not entry.isfile() or len(path.parts) < 2:
                raise ValueError("Unexpected archive entry")
            target = dest.joinpath(*path.parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(entry) as data, target.open("xb") as out:
                shutil.copyfileobj(data, out)


def pull(root):
    digest = os.environ["OWRT_DIGEST"]
    if not DIGEST.fullmatch(digest):
        raise ValueError("Missing digest")
    layer, = manifest(digest, anonymous())
    from disk_budget import check, GIB, RESERVE
    import math
    check(root, RESERVE + math.ceil(layer["size"]/GIB) + 1, "接收前检查")
    stream = Blob(layer)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        target = Path(tmp) / "delta"
        extract(stream, target)
        while stream.read(256*1024):
            pass
        if "sha256:" + stream.sha.hexdigest() != stream.digest:
            raise ValueError("Layer digest mismatch")
        target.rename(root / "delta")
    message(f"Docker Hub · 已校验镜像清单与 {stream.size/MIB:.2f} MiB 数据层。")


if __name__ == "__main__":
    {"probe": probe, "send": send, "pull": pull}[sys.argv[1]](Path(os.environ["RUNNER_TEMP"]))
