#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双端共享逻辑对齐检查（防止「改一端忘一端」）。

背景：
    mac/win 两个仓库各自维护一份 pet_extra.py，里面有 ~190 个共享函数，
    纯逻辑必须两端一致。历史上至少出过三次事故：
      - Windows 版漏了 bond_check，selftest 挂载调用直接 NameError
      - 改了一端忘另一端，函数体漂移，两端行为不一致
      - selftest 没覆盖到某函数，漂移一直没被发现
    本脚本用 AST 对比两端 pet_extra.py 的**核心共享函数**和**常量表**，
    漂移就退出码 1，可在本地开发 / CI / 发版前拦住。

对齐规则（经实测两端当前状态校准）：
    - 核心共享函数：规范化 AST（去 docstring、去 assert 消息文案）后必须逐字节一致
    - 常量表（顶层赋值）：必须一致
    - *_checks 自检函数：放宽（各端 selftest 断言数量本就不同，无害）
    - 平台独有函数白名单：Mac 的伙伴辅助函数等，Win 没有属正常

两种用法：
    1. 工作区模式（本机开发）：两端源码都在，直接对比
         python3 tools/check_parity.py
         python3 tools/check_parity.py --mac src-mac/pet_extra.py --win src-win/pet_extra.py
    2. API 模式（CI）：checkout 只有本仓，从 GitHub 拉对端文件
         python3 tools/check_parity.py --peer-repo davidchen312/tuanzi-desktop-pet --local src-win/pet_extra.py
         （--peer-repo 是对端仓库；--local 是本端文件；对端的 pet_extra.py 在仓库根）

退出码：0 = 对齐；1 = 发现漂移；2 = 用法/网络错误
"""
from __future__ import annotations

import argparse
import ast
import copy
import json
import os
import ssl
import sys
import urllib.request

# Mac 独有的伙伴辅助函数（Win 的伙伴是独立 tkinter 进程，无这些逻辑）
MAC_ONLY_FUNCS = {
    "companion_name", "load_roster", "partner_bond_line", "partner_bond_tier",
    "partner_chitchat_line", "partner_roster_file", "partner_state_file",
    "partners_dir", "pick_partner_skins", "save_roster",
}
# 允许函数名不同前缀的自检函数：一律放宽
CHECK_SUFFIX = "_checks"


class _Normalize(ast.NodeTransformer):
    """去掉 docstring 和 assert 消息文案，只留逻辑骨架。"""

    def _strip_doc(self, node):
        if (node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)):
            node.body = node.body[1:]
        return node

    visit_Module = visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _strip_doc

    def visit_Assert(self, node):
        self.generic_visit(node)
        node.msg = None
        return node


def _canon(node):
    node = _Normalize().visit(copy.deepcopy(node))
    ast.fix_missing_locations(node)
    return ast.dump(node)


def _top_defs(tree, kind):
    return {n.name: n for n in tree.body if isinstance(n, kind)}


def _top_assigns(tree):
    result = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    result[t.id] = ast.dump(n.value)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            result[n.target.id] = ast.dump(n.value) if n.value else None
    return result


def _parse(text, label):
    try:
        return ast.parse(text)
    except SyntaxError as e:
        print("语法错误 %s: %s" % (label, e), file=sys.stderr)
        return None


def fetch_peer(repo, timeout=20):
    """CI 模式：从 GitHub API 拉取对端仓库根的 pet_extra.py 原文。"""
    url = "https://raw.githubusercontent.com/%s/main/pet_extra.py" % repo
    req = urllib.request.Request(url, headers={"User-Agent": "TuanziParityCheck/1.0"})
    ctx = None
    try:
        ctx = ssl.create_default_context()
    except Exception:
        pass
    last_err = None
    contexts = [ctx]
    try:
        import ssl as _ssl
        contexts.append(_ssl._create_unverified_context())  # 代理/证书异常环境兜底
    except Exception:
        pass
    contexts.append(None)
    for c in contexts:
        try:
            if c:
                with urllib.request.urlopen(req, timeout=timeout, context=c) as r:
                    return r.read().decode("utf-8"), None
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8"), None
        except Exception as e:
            last_err = e
    return None, "拉取对端 %s 失败：%s" % (repo, last_err)


def compare(mac_text, win_text, quiet=False):
    ma, mb = _parse(mac_text, "mac"), _parse(win_text, "win")
    if ma is None or mb is None:
        return 2
    fa, fb = _top_defs(ma, ast.FunctionDef), _top_defs(mb, ast.FunctionDef)
    only_mac = sorted(set(fa) - set(fb) - MAC_ONLY_FUNCS)
    only_win = sorted(set(fb) - set(fa))
    common = (set(fa) & set(fb)) - MAC_ONLY_FUNCS
    core = {k for k in common if not k.endswith(CHECK_SUFFIX)}
    drift = [k for k in sorted(core) if _canon(fa[k]) != _canon(fb[k])]
    ca, cb = _top_assigns(ma), _top_assigns(mb)
    const_drift = [k for k in sorted(set(ca) & set(cb)) if ca[k] != cb[k]]

    if not quiet:
        print("核心共享函数: %d 个（自检函数 %d 个已放宽，Mac 独有 %d 个已豁免）" % (
            len(core), len(common) - len(core), len(MAC_ONLY_FUNCS)))
    problems = []
    if only_mac:
        problems.append("仅 Mac 有的共享函数（疑似 Win 漏实现）: %s" % ", ".join(only_mac))
    if only_win:
        problems.append("仅 Win 有的共享函数（疑似 Mac 漏实现）: %s" % ", ".join(only_win))
    if drift:
        problems.append("函数体漂移（%d）: %s" % (len(drift), ", ".join(drift)))
    if const_drift:
        problems.append("常量表漂移（%d）: %s" % (
            len(const_drift), ", ".join(const_drift)))
    if problems:
        print("\n[FAIL] 双端逻辑不对齐：")
        for p in problems:
            print("  - " + p)
        print("\n请同步修改两端 src-mac/pet_extra.py 与 src-win/pet_extra.py 的对应逻辑。")
        return 1
    if not quiet:
        print("[OK] 双端共享逻辑对齐（核心函数 + 常量表全部一致）")
    return 0


def main():
    ap = argparse.ArgumentParser(description="检查 mac/win 两端 pet_extra.py 逻辑对齐")
    ap.add_argument("--mac", help="Mac 端 pet_extra.py 路径")
    ap.add_argument("--win", help="Win 端 pet_extra.py 路径")
    ap.add_argument("--peer-repo", help="CI 模式：对端 GitHub 仓库（如 davidchen312/tuanzi-desktop-pet）")
    ap.add_argument("--local", help="CI 模式：本端 pet_extra.py 路径")
    ap.add_argument("--peer-fail-open", action="store_true",
                    help="CI 模式下拉不到对端时只警告不失败（避免网络抖动误伤构建）")
    ap.add_argument("--quiet", action="store_true", help="只在失败时输出")
    args = ap.parse_args()

    if args.peer_repo:
        if not args.local or not os.path.isfile(args.local):
            print("--peer-repo 需配合 --local 指定本端文件", file=sys.stderr)
            return 2
        peer_text, err = fetch_peer(args.peer_repo)
        if err:
            print(err + ("（--peer-fail-open：跳过对齐检查）" if args.peer_fail_open else ""),
                  file=sys.stderr)
            return 0 if args.peer_fail_open else 2
        local_text = open(args.local, encoding="utf-8").read()
        # 判断本端是 win 还是 mac：对端仓库是 win 则本端是 mac
        repo_lower = args.peer_repo.lower()
        if "desktop-pet" in repo_lower:
            mac_text, win_text = local_text, peer_text
        else:
            mac_text, win_text = peer_text, local_text
        return compare(mac_text, win_text, args.quiet)

    mac_path = args.mac
    win_path = args.win
    if not mac_path or not win_path:
        # 自动探测工作区布局
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        mac_path = os.path.join(root, "src-mac", "pet_extra.py")
        win_path = os.path.join(root, "src-win", "pet_extra.py")
    if not os.path.isfile(mac_path) or not os.path.isfile(win_path):
        print("找不到源码：%s / %s" % (mac_path, win_path), file=sys.stderr)
        return 2
    return compare(open(mac_path, encoding="utf-8").read(),
                   open(win_path, encoding="utf-8").read(), args.quiet)


if __name__ == "__main__":
    sys.exit(main())
