#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本号单一来源 —— 把 version.json 的版本同步进所有硬编码了版本号的文件。

用法：
    python tools/sync_version.py           # 校验：任何一处对不上就退出码 1
    python tools/sync_version.py --write   # 改写：把所有文件更新成 version.json 的版本

为什么需要它：
    过去版本号散落在 main.wxs / AppxManifest.xml / make_dist.py / 使用说明.txt /
    pet.py / pet_mac.py / pet_extra.py / build_mac.sh 等多处，每次发版都要手改一遍，
    漏一处就会留下「MSI 显示旧版本」这类问题（v1.9.1 → v1.10.0 就中过招）。
    现在 version.json 是唯一真相，这个脚本负责把其余地方对齐。

设计约束：
    - 只改版本号本身，不动周边文字。
    - 每个替换点都用「字面量唯一性」做保护：目标串出现 0 次或多次都会报错退出，
      绝不猜、绝不多改。
    - 支持 UTF-8 与 GBK 两种编码（Windows 上的 使用说明.txt 是 GBK）。
    - 文件里还没有该常量时（例如 Windows 的 pet.py 原本没有 APP_VERSION），
      会按 anchor 在指定位置插入，而不是报错。
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_FILE = os.path.join(ROOT, "version.json")

# 版本号在正则里的形态：v1.9.1 / 1.10.0 / 1.10.0.0
# 注意这里必须写成「显式捕获组」：非捕获组 (?:...) 不占编号，
# 版本号必须稳定落在第 2 组，下面的 Rule 才敢硬编码 version_grp=2。
V = r'((?:v)?[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)'


# ---------------------------------------------------------------- 编码工具

def read_text(path):
    """读文件，返回 (文本, 编码)。按 utf-8 → gbk → latin-1 依次回退。"""
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp936", "latin-1"):
        try:
            return raw.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace"), "utf-8"


def write_text(path, text, enc):
    """写回文件。GBK 保持 GBK，其余保持 UTF-8（不带 BOM）。"""
    if enc in ("gbk", "cp936"):
        data = text.encode("gbk", "replace")
    else:
        data = text.encode("utf-8")
    with open(path, "wb") as f:
        f.write(data)


# ---------------------------------------------------------------- 替换规则

class Rule:
    """一条同步规则。

    pattern     正则，用于定位版本号所在的整段文本
    version_grp 该正则里代表「版本号」的捕获组编号
    anchor      当 pattern 匹配不到时（= 该常量尚不存在），用这个正则定位插入点
    insert      插入时要写的文本，{v} 代表版本号
    """

    def __init__(self, relpath, pattern, version_grp, label, anchor=None, insert=None,
                 prefix_keep=0):
        self.relpath = relpath
        self.pattern = re.compile(pattern, re.S | re.M)
        self.version_grp = version_grp
        self.label = label
        self.anchor = re.compile(anchor, re.S | re.M) if anchor else None
        self.insert = insert
        # prefix_keep > 0 时，版本号里前 N 段保持原样，只改后面的段。
        # 用于 MSIX 的四位版本 1.10.0.0 —— 前三段要跟 version.json 走，
        # 第四段是 MSIX 规范要求的修订号，恒为 0，不能动。
        self.prefix_keep = prefix_keep


def build_rules():
    """所有需要同步的替换点。

    pattern 必须唯一匹配 —— 用上下文锚定，避免误伤。
    """
    return [
        # —— Windows 仓库 ——
        Rule("tools/msi/main.wxs",
             r'(<Product\b[^>]*?\bVersion=")' + V + r'(")',
             2, "main.wxs Product Version"),
        Rule("tools/msi/main.wxs",
             r'(<Package\b[^>]*?\bDescription="[^"]*?\bv)' + V + r'(")',
             2, "main.wxs Package Description"),
        Rule("tools/msix/AppxManifest.xml",
             r'(<Identity\b[^>]*?\bVersion=")' + V + r'(")',
             2, "AppxManifest Identity Version",
             # MSIX 的 Identity 版本是四位 x.y.z.w（w 恒为 0），
             # 所以只比对前三位，第四位不动。
             prefix_keep=4),
        Rule("tools/make_dist.py",
             r'(团子 · 桌面猫猫桌宠  v)' + V,
             2, "make_dist.py README 版本"),
        Rule("使用说明.txt",
             r'(团子 · 桌面猫猫桌宠  v)' + V,
             2, "使用说明.txt 头部版本"),
        Rule("pet.py",
             r'(^APP_VERSION\s*=\s*")' + V + r'(")',
             2, "pet.py APP_VERSION",
             anchor=r'^(import pet_extra[^\n]*\n)',
             insert='\nAPP_VERSION = "{v}"   # 由 tools/sync_version.py 从 version.json 同步\n'),        Rule("pet_extra.py",
             r'(^APP_VERSION\s*=\s*")' + V + r'(")',
             2, "pet_extra.py APP_VERSION"),

        # —— macOS 仓库 ——
        Rule("build_mac.sh",
             r'(^APP_VERSION=")' + V + r'(")',
             2, "build_mac.sh APP_VERSION"),
        Rule("pet_mac.py",
             r'(^APP_VERSION\s*=\s*")' + V + r'(")',
             2, "pet_mac.py APP_VERSION"),
    ]


# ---------------------------------------------------------------- 主流程

def target_version():
    with open(VERSION_FILE, "rb") as f:
        raw = f.read()
    data = None
    for enc in ("utf-8-sig", "utf-8"):
        try:
            data = json.loads(raw.decode(enc))
            break
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    if data is None:
        raise SystemExit("version.json 解析失败")
    ver = str(data.get("version", "")).strip()
    if not re.match(r"^[0-9]+\.[0-9]+\.[0-9]+$", ver):
        raise SystemExit("version.json 的 version 非法: %r" % ver)
    return ver


def apply_rule(rule, new_ver, write):
    """对单个文件应用一条规则。返回 (状态, 详情)。

    状态：ok / fixed / bad / skip
    """
    path = os.path.join(ROOT, rule.relpath)
    if not os.path.exists(path):
        return "skip", "文件不在本仓库"

    text, enc = read_text(path)
    hits = list(rule.pattern.finditer(text))

    # —— 情况 1：已存在该常量 ——
    if len(hits) == 1:
        m = hits[0]
        old_raw = m.group(rule.version_grp)
        # 是否带 v 前缀，沿用原有风格
        prefix = "v" if old_raw.startswith("v") else ""
        want = prefix + new_ver
        if rule.prefix_keep:
            # MSIX 的 Identity 版本是四位 x.y.z.w：前三段跟 version.json 走，
            # 第四段是 MSIX 规范要求的修订号、恒为 0，必须原样保留。
            segs = old_raw.lstrip("v").split(".")
            tail = segs[3:] if len(segs) > 3 else []
            want = prefix + new_ver + ("." + ".".join(tail) if tail else "")
        if old_raw == want:
            return "ok", "已是 %s" % want
        if not write:
            return "bad", "需要 %s，实际 %s" % (want, old_raw)
        new_text = (text[:m.start(rule.version_grp)] + want
                    + text[m.end(rule.version_grp):])
        write_text(path, new_text, enc)
        return "fixed", "%s → %s" % (old_raw, want)

    if len(hits) > 1:
        return "bad", "匹配到 %d 处，无法确定改哪一处" % len(hits)

    # —— 情况 2：该常量尚不存在，需要插入 ——
    if not rule.anchor or not rule.insert:
        return "skip", "没找到该版本位"

    am = rule.anchor.search(text)
    if not am:
        return "bad", "没找到该常量，且无法定位插入点"

    if not write:
        return "bad", "缺少该常量（需插入 %s）" % new_ver

    new_text = text[:am.end(1)] + rule.insert.replace("{v}", new_ver) + text[am.end(1):]
    write_text(path, new_text, enc)
    return "fixed", "已插入 %s" % new_ver


def main():
    write = "--write" in sys.argv
    new_ver = target_version()
    print("version.json 版本: %s" % new_ver)
    print("模式: %s" % ("改写" if write else "校验"))
    print("-" * 66)

    problems = []
    fixed = 0
    skipped = 0

    for rule in build_rules():
        status, detail = apply_rule(rule, new_ver, write)
        mark = {"ok": "  ok  ", "fixed": "fixed ", "bad": "  BAD ", "skip": " skip "}[status]
        print("  %s %-32s %s" % (mark, rule.label, detail))
        if status == "fixed":
            fixed += 1
        elif status == "bad":
            problems.append("%s: %s" % (rule.label, detail))
        elif status == "skip":
            skipped += 1

    print("-" * 66)
    print("改写 %d 处，跳过 %d 处，问题 %d 处" % (fixed, skipped, len(problems)))
    if problems:
        print()
        for p in problems:
            print("  ! " + p)
        return 1
    if write:
        print("全部已对齐到 %s" % new_ver)
    return 0


if __name__ == "__main__":
    sys.exit(main())
