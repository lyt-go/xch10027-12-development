#!/usr/bin/env python3
"""无 root 环境为 Playwright Chromium 补齐 Debian bookworm 运行库：
下载 Packages 索引 → 递归解析依赖 → 下载 deb → dpkg-deb -x 解压到本地目录。
不安装、不写系统目录；运行浏览器时用 LD_LIBRARY_PATH 指向解压出的多arch库目录。
"""
from __future__ import annotations

import gzip
import io
import lzma
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path("/tmp/ui-smoke")
DEBS = ROOT / "debs-arm64"
LIBS = ROOT / "libs-arm64"
DEBS.mkdir(parents=True, exist_ok=True)
LIBS.mkdir(parents=True, exist_ok=True)

ARCH = "arm64"  # 本机 uname -m = aarch64

INDEXES = [
    ("security", f"https://deb.debian.org/debian-security/dists/bookworm-security/main/binary-{ARCH}/Packages.xz",
     "https://deb.debian.org/debian-security/"),
    ("updates", f"https://deb.debian.org/debian/dists/bookworm-updates/main/binary-{ARCH}/Packages.xz",
     "https://deb.debian.org/debian/"),
    ("main", f"https://deb.debian.org/debian/dists/bookworm/main/binary-{ARCH}/Packages.xz",
     "https://deb.debian.org/debian/"),
]

TARGETS = [
    "libxcomposite1", "libxdamage1", "libxfixes3", "libxrandr2", "libasound2",
    "libatk1.0-0", "libatk-bridge2.0-0", "libatspi2.0-0", "libcups2",
    "libdbus-1-3", "libgbm1", "libnspr4", "libnss3", "libxkbcommon0",
]
# 基础运行库由系统提供/混用风险高，不下载不覆盖
BLOCK = {"libc6", "libc6-dev", "linux-libc-dev", "libgcc-s1", "libstdc++6",
         "libgcc-12-dev", "libc-bin"}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "lib-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def parse_index(data: bytes) -> dict[str, dict]:
    try:
        text = lzma.decompress(data).decode("utf-8", errors="replace")
    except lzma.LZMAError:
        text = gzip.decompress(data).decode("utf-8", errors="replace")
    pkgs: dict[str, dict] = {}
    for stanza in text.split("\n\n"):
        if not stanza.strip():
            continue
        fields: dict[str, str] = {}
        last_key = None
        for line in stanza.splitlines():
            if line[0].isspace() and last_key:
                fields[last_key] += " " + line.strip()
            else:
                if ":" in line:
                    key, val = line.split(":", 1)
                    fields[key.strip()] = val.strip()
                    last_key = key.strip()
        name = fields.get("Package")
        if name:
            pkgs[name] = fields
    return pkgs


def dep_names(dep_field: str) -> list[str]:
    names = []
    for part in dep_field.split(","):
        part = part.strip()
        if not part:
            continue
        first_alt = part.split("|")[0].strip()
        m = re.match(r"([A-Za-z0-9][A-Za-z0-9+\-.]+)", first_alt)
        if m:
            names.append(m.group(1))
    return names


def main() -> int:
    # package -> chosen (suite_rank, filename, base_url, version, deps)
    catalog: dict[str, tuple[int, str, str, str, str]] = {}
    for rank, (suite, index_url, base) in enumerate(INDEXES):
        print(f"fetch index {suite} ...", flush=True)
        pkgs = parse_index(fetch(index_url))
        print(f"  {len(pkgs)} packages", flush=True)
        for name, f in pkgs.items():
            entry = (rank, f["Filename"], base, f.get("Version", ""), f.get("Depends", ""))
            # rank 越小优先级越高；仅当同包在更高优先 suite 已存在时保留
            if name not in catalog or rank < catalog[name][0]:
                catalog[name] = entry

    resolved: set[str] = set()
    queue = list(TARGETS)
    while queue:
        name = queue.pop()
        if name in resolved or name in BLOCK:
            continue
        if name not in catalog:
            print(f"  [skip] 索引中无包：{name}（可能由系统提供或为虚拟包）", flush=True)
            resolved.add(name)
            continue
        resolved.add(name)
        _, _, _, _, deps = catalog[name]
        for dep in dep_names(deps):
            if dep not in resolved and dep not in BLOCK:
                queue.append(dep)

    print(f"resolved {len(resolved)} packages; downloading ...", flush=True)
    for name in sorted(resolved):
        if name in BLOCK or name not in catalog:
            continue
        rank, filename, base, version, _ = catalog[name]
        deb_path = DEBS / f"{name}_{version.replace(':', '_').replace('/', '_')}.deb"
        if not deb_path.exists():
            url = base + filename
            try:
                deb_path.write_bytes(fetch(url))
                print(f"  downloaded {name} {version} ({deb_path.stat().st_size // 1024} KB)", flush=True)
            except Exception as exc:
                print(f"  [WARN] download failed {name}: {exc}", flush=True)
                continue
        subprocess.run(["dpkg-deb", "-x", str(deb_path), str(LIBS)], check=False)

    libdir = LIBS / "usr" / "lib" / f"{ARCH}-linux-gnu"
    print(f"EXTRACTED_LIBDIR={libdir} exists={libdir.exists()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
