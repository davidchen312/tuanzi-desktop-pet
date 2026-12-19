#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""团子桌宠 · 远端 Release 检验脚本（纯标准库，无第三方依赖）。

用途：验证 GitHub 上的最新 Release 是否真实、版本对不对、资产齐不齐、
本地包和线上包是否一致。发布后、排查"更新检查"时都能用。

用法（在项目根目录跑）：
    python3 tools/check_release.py                    # 查 Mac 统一发布页
    python3 tools/check_release.py --all              # Mac + Win 两端都查
    python3 tools/check_release.py --repo win         # 只查 Win 独立仓
    python3 tools/check_release.py --expected 2.6.0   # 校验版本号
    python3 tools/check_release.py --local build-mac-arm64/团子桌宠-v2.6.0-arm64.dmg \
                                   --asset TuanziPet-2.6.0-macOS-arm64.dmg  # 比对本地包哈希

退出码：0 = 全部通过；1 = 有校验失败（可给 CI 用）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import ssl
import sys
import urllib.error
import urllib.request

REPOS = {
    "mac": "davidchen312/tuanzi-desk-pet",
    "win": "davidchen312/tuanzi-desktop-pet",
}
LATEST_API = "https://api.github.com/repos/%s/releases/latest"
TAG_API = "https://api.github.com/repos/%s/releases/tags/%s"
UA = "TuanziDeskPet-ReleaseChecker/1.0"


def _ssl_ctx():
    """尽量验证证书；某些老系统证书库不全时退回不验证（只读取公开 API）。"""
    try:
        return ssl.create_default_context()
    except Exception:
        return None


def _get_json(url, timeout=10):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": UA})
    ctx = _ssl_ctx()
    try:
        if ctx:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read()), None
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return None, "被 GitHub 限流（60 次/小时），稍后再试"
        if e.code == 404:
            return None, "没找到 Release（404）"
        return None, "GitHub 返回 %d" % e.code
    except Exception as e:
        return None, "连不上 GitHub：%s" % e


def norm_ver(text):
    """'v2.6.0' / '2.6.0' -> '2.6.0'；解析不出返回原串。"""
    t = str(text or "").strip()
    return t[1:] if t.startswith("v") else t


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_repo(key, expected=None, local=None, asset=None, tag=None):
    """检验一个仓库；返回 (通过:bool, 报告:list[str])。"""
    repo = REPOS[key]
    report = []
    ok = True
    url = (TAG_API % (repo, tag)) if tag else (LATEST_API % repo)
    data, err = _get_json(url)
    if err:
        return False, ["[%s] 查询失败：%s" % (key, err)]

    ver = norm_ver(data.get("tag_name"))
    report.append("[%s] %s" % (key, repo))
    report.append("  版本      : %s  (%s)" % (
        data.get("tag_name"), data.get("name") or ""))
    report.append("  发布时间  : %s" % data.get("published_at"))
    report.append("  draft=%s  prerelease=%s" % (
        data.get("draft"), data.get("prerelease")))

    if data.get("draft") or data.get("prerelease"):
        report.append("  ✗ 该 Release 是草稿/预发布，客户端看不到")
        ok = False
    if expected and norm_ver(expected) != ver:
        report.append("  ✗ 版本不符：期望 %s，实际 %s" % (norm_ver(expected), ver))
        ok = False
    else:
        report.append("  ✓ 版本校验通过" if expected else "  （未指定期望版本）")

    assets = data.get("assets") or []
    report.append("  资产数    : %d" % len(assets))
    if not assets:
        report.append("  ✗ 没有任何可下载资产")
        ok = False
    for a in assets:
        digest = (a.get("digest") or "").replace("sha256:", "")
        report.append("    - %-44s %10d  %s" % (
            a.get("name"), a.get("size") or 0, digest[:16] + "…" if digest else "(无 digest)"))

    if local and asset:
        match = next((a for a in assets if a.get("name") == asset), None)
        if not match:
            report.append("  ✗ 资产 '%s' 不在 Release 里" % asset)
            ok = False
        else:
            remote_digest = (match.get("digest") or "").replace("sha256:", "")
            local_digest = sha256_file(local)
            report.append("  本地比对  : %s" % local)
            report.append("    本地 sha256: %s" % local_digest)
            report.append("    远端 sha256: %s" % remote_digest)
            if remote_digest and local_digest == remote_digest:
                report.append("  ✓ 本地与远端包完全一致")
            else:
                report.append("  ✗ 本地与远端包不一致（或远端无 digest）")
                ok = False
    return ok, report


def main():
    ap = argparse.ArgumentParser(description="团子桌宠 · 远端 Release 检验")
    ap.add_argument("--repo", choices=("mac", "win"), default="mac",
                    help="查哪个仓库（默认 mac 统一发布页）")
    ap.add_argument("--all", action="store_true", help="两端都查")
    ap.add_argument("--expected", help="期望版本号，如 2.6.0")
    ap.add_argument("--local", help="本地包路径（与 --asset 一起用，比对哈希）")
    ap.add_argument("--asset", help="要比对的远端资产名")
    ap.add_argument("--tag", help="查指定 tag（默认查 latest）")
    args = ap.parse_args()

    if args.local and not args.asset:
        print("错误：--local 需要同时指定 --asset", file=sys.stderr)
        return 1

    keys = ("mac", "win") if args.all else (args.repo,)
    all_ok = True
    for key in keys:
        # 本地包只对第一个仓库比对（一般就是 mac）
        ok, report = check_repo(
            key, args.expected,
            args.local if key == keys[0] else None,
            args.asset if key == keys[0] else None,
            args.tag)
        print("\n".join(report))
        print()
        all_ok = all_ok and ok
    print("结果：%s" % ("全部通过 ✓" if all_ok else "有校验失败 ✗"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
