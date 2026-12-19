#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""团子桌宠 · 自动更新脚本（纯标准库，无第三方依赖）。

职责：查远端最新 Release → 比对本地版本 → 下载匹配平台的包 → 校验 sha256。
默认只下载到 downloads/，**不自动覆盖安装**（安全）；--install 才打开安装器。

用法（在项目根目录跑）：
    python3 tools/auto_update.py --check                 # 只查有没有新版本
    python3 tools/auto_update.py --download              # 下载并校验
    python3 tools/auto_update.py --download --platform arm64
    python3 tools/auto_update.py --download --install    # 下载后打开安装器
    python3 tools/auto_update.py --download --dry-run    # 演练不落盘
    python3 tools/auto_update.py --force                 # 忽略版本比较强制下载

平台：自动检测（macOS arm64/x64、Windows），也可用 --platform 指定。
退出码：0 = 成功/已是最新；1 = 有更新可装（--check 时）；2 = 失败。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import ssl
import subprocess
import sys
import urllib.request

REPOS = {"mac": "davidchen312/tuanzi-desk-pet",
         "win": "davidchen312/tuanzi-desktop-pet"}
LATEST_API = "https://api.github.com/repos/%s/releases/latest"
UA = "TuanziDeskPet-AutoUpdater/1.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ctx():
    try:
        return ssl.create_default_context()
    except Exception:
        return None


def fetch_latest(repo_key, timeout=12):
    url = LATEST_API % REPOS[repo_key]
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": UA})
    ctx = _ctx()
    try:
        if ctx:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read()), None
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), None
    except Exception as e:
        return None, "连不上 GitHub：%s" % e


def norm(v):
    v = str(v or "").strip()
    return v[1:] if v.startswith("v") else v


def ver_tuple(v):
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", norm(v))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def local_version():
    for p in (os.path.join(ROOT, "src-mac", "pet_mac.py"),
              os.path.join(ROOT, "src-win", "pet.py")):
        try:
            s = open(p, encoding="utf-8").read()
            m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', s)
            if m:
                return norm(m.group(1))
        except Exception:
            pass
    return None


def detect_platform(arg=None):
    if arg:
        return arg
    if platform.system() == "Darwin":
        return "arm64" if platform.machine() == "arm64" else "x64"
    return "msi"


def pick_asset(release, plat):
    """按平台选资产名。"""
    ver = norm(release.get("tag_name"))
    pats = {
        "arm64": "macOS-arm64.dmg", "x64": "macOS-x64.dmg",
        "msi": "-Setup-%s.msi" % ver, "green": "-green.zip",
    }
    key = pats.get(plat, "")
    for a in release.get("assets") or []:
        if key and key in a["name"]:
            return a
    # 兜底：mac 找 arm64 dmg
    for a in release.get("assets") or []:
        if "macOS-arm64.dmg" in a["name"]:
            return a
    return None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def download(asset, outdir, dry_run=False, retries=3):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, asset["name"])
    if dry_run:
        print("  [dry-run] 将下载到：%s（%d 字节）" % (path, asset.get("size", 0)))
        return None
    ctx = _ctx()
    total = int(asset.get("size", 0) or 0)
    for attempt in range(1, retries + 1):
        have = os.path.getsize(path) if os.path.exists(path) else 0
        if total and have >= total:
            break
        headers = {"User-Agent": UA}
        if have:
            headers["Range"] = "bytes=%d-" % have
        req = urllib.request.Request(asset["browser_download_url"], headers=headers)
        print("  下载：%s（第 %d 次，已有 %d 字节）…" % (
            asset["name"], attempt, have))
        try:
            with urllib.request.urlopen(req, timeout=90, context=ctx) as r, \
                    open(path, "ab" if have else "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
        except Exception as e:
            print("  中断：%s" % e, file=sys.stderr)
            if attempt == retries:
                raise
    got = os.path.getsize(path) if os.path.exists(path) else 0
    if total and got != total:
        print("  警告：大小不符（%d/%d）" % (got, total), file=sys.stderr)
    return path


def main():
    ap = argparse.ArgumentParser(description="团子桌宠 · 自动更新")
    ap.add_argument("--check", action="store_true", help="只查有没有新版本")
    ap.add_argument("--download", action="store_true", help="下载匹配的包")
    ap.add_argument("--install", action="store_true", help="下载后打开安装器（仅 --download）")
    ap.add_argument("--dry-run", action="store_true", help="演练不落盘")
    ap.add_argument("--platform", choices=("arm64", "x64", "msi", "green"),
                    help="指定平台（默认自动检测）")
    ap.add_argument("--repo", choices=("mac", "win"), default="mac")
    ap.add_argument("--force", action="store_true", help="忽略版本比较")
    ap.add_argument("--current", help="本地版本号（默认从源码解析）")
    args = ap.parse_args()

    repo_key = args.repo if args.platform in ("msi", "green") else "mac"
    release, err = fetch_latest(repo_key)
    if err:
        print("查询失败：%s" % err, file=sys.stderr)
        return 2
    remote = norm(release.get("tag_name"))
    local = norm(args.current) if args.current else local_version()
    print("远端最新：%s（%s）" % (remote, release.get("name") or ""))
    print("本地版本：%s" % (local or "未知"))
    newer = ver_tuple(remote) > ver_tuple(local) if local else True
    if not newer and not args.force:
        print("已是最新版本。")
        return 0
    if newer:
        print("发现新版本 %s" % remote)
    if args.check:
        return 1 if newer else 0

    plat = detect_platform(args.platform)
    asset = pick_asset(release, plat)
    if not asset:
        print("没找到匹配平台（%s）的资产" % plat, file=sys.stderr)
        return 2
    print("选中资产：%s（%d 字节）" % (asset["name"], asset.get("size", 0)))
    if args.dry_run:
        download(asset, os.path.join(ROOT, "downloads"), True)
        print("[dry-run] 完成，未写盘。")
        return 0
    path = download(asset, os.path.join(ROOT, "downloads"))
    remote_digest = (asset.get("digest") or "").replace("sha256:", "")
    if remote_digest:
        got = sha256(path)
        print("  校验 sha256：%s" % ("通过" if got == remote_digest else "失败"))
        if got != remote_digest:
            print("  远端 %s / 本地 %s" % (remote_digest, got), file=sys.stderr)
            return 2
    print("下载完成：%s" % path)
    if args.install:
        try:
            if platform.system() == "Darwin":
                subprocess.Popen(["open", path])
            else:
                os.startfile(path)  # noqa: attribute on Windows
            print("已打开安装器。")
        except Exception as e:
            print("打开安装器失败：%s" % e, file=sys.stderr)
            return 2
    else:
        print("未自动安装（--install 可打开安装器）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
