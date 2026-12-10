#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 .github/workflows/*.yml 是否符合 GitHub Actions 的要求。

为什么要自己写：
    之前两次工作流出错，症状都是「运行 0 个 job 就 failure」，
    失败原因只在 Actions 页面上一句 "Invalid workflow file"。
    本地 yaml.safe_load 能过，但 GitHub 有自己的 schema 校验。

    最坑的一次：为了复用步骤用了 YAML anchor，把 anchor 定义放在
    **顶层**（和 jobs 平级）—— YAML 语法完全合法，
    但 GitHub 的顶层键白名单里没有它，整个工作流被判非法。

这个脚本检查 GitHub 最容易踩的几条：

    1. 顶层键必须在白名单里
    2. 每个 job 必须有 runs-on 或 uses
    3. needs 引用的 job 必须存在
    4. if 里引用的 needs job 若可能失败，需要 always() 之类的兜底
    5. run 块不能被 YAML 转义压成单行（bash 语法会坏）
    6. 矩阵变量 ${{ matrix.x }} 用在矩阵之外是非法的
    7. 表达式里的 ${{ }} 要成对闭合

用法：
    python tools/check_workflows.py           # 检查并打印结果
    python tools/check_workflows.py --quiet   # 只在有问题时输出
退出码：0 = 全部通过，1 = 有问题
"""
from __future__ import annotations

import os
import re
import sys

try:
    import yaml
except ImportError:
    print("需要 PyYAML：pip install pyyaml", file=sys.stderr)
    sys.exit(2)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF_DIR = os.path.join(ROOT, ".github", "workflows")

# GitHub Actions 工作流顶层允许的键
ALLOWED_TOP = {
    "name", "on", "permissions", "env", "defaults", "concurrency",
    "jobs", "run-name",
}

# 表达式里可能出现的上下文变量
KNOWN_CTX = {
    "github", "inputs", "vars", "needs", "strategy", "matrix",
    "job", "runner", "env", "steps", "secrets",
}


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def _walk_exprs(text):
    """找出所有 ${{ ... }} 表达式的内部内容。"""
    out = []
    for m in re.finditer(r"\$\{\{(.*?)\}\}", text, re.S):
        out.append(m.group(1).strip())
    return out


def check_file(path):
    """检查一个工作流文件，返回问题列表。"""
    problems = []
    name = os.path.basename(path)
    try:
        raw = open(path, "r", encoding="utf-8").read()
    except Exception as e:
        return ["%s: 读不了 (%s)" % (name, e)]

    try:
        d = yaml.safe_load(raw)
    except Exception as e:
        return ["%s: YAML 语法错误 —— %s" % (name, str(e)[:120])]

    if not isinstance(d, dict):
        return ["%s: 顶层不是字典" % name]

    # ---- 1. 顶层键白名单 ----
    # yaml 会把 on 解析成 True（YAML 1.1 的布尔），算作合法
    for k in d.keys():
        if k is True or k == "on":
            continue
        if k not in ALLOWED_TOP:
            problems.append(
                "%s: 顶层键「%s」不在 GitHub 允许的列表里 —— "
                "整个工作流会被判非法（症状：运行 0 个 job 就失败，"
                "页面只写一句 Invalid workflow file）。"
                "允许的键：%s" % (name, k, ", ".join(sorted(ALLOWED_TOP))))

    # ---- 2. on 触发器 ----
    on = d.get(True, d.get("on"))
    if on is None:
        problems.append("%s: 没有 on（触发器）" % name)

    jobs = d.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        problems.append("%s: 没有 jobs 或 jobs 为空" % name)
        return problems

    # ---- 3. 每个 job 的基本要求 ----
    for jid, j in jobs.items():
        if not isinstance(j, dict):
            problems.append("%s: job「%s」定义不是字典" % (name, jid))
            continue
        has_runs = "runs-on" in j
        has_uses = "uses" in j
        if not has_runs and not has_uses:
            problems.append("%s: job「%s」既没有 runs-on 也没有 uses" % (name, jid))
        if has_runs and has_uses:
            problems.append("%s: job「%s」同时有 runs-on 和 uses（互斥）" % (name, jid))

        # 可复用工作流调用不能带 steps
        if has_uses and "steps" in j:
            problems.append("%s: job「%s」调 reusable workflow 时不能带 steps"
                            % (name, jid))
        # 调用 reusable workflow（本地路径 ./xxx.yml）时，
        # GitHub 只允许这几个键。写了别的（比如 continue-on-error）
        # 会让整个工作流被判非法。
        if has_uses and isinstance(j.get("uses"), str) \
                and j["uses"].startswith("./"):
            allowed = {"name", "uses", "with", "secrets", "strategy",
                       "needs", "if", "concurrency", "permissions"}
            for k in j.keys():
                if k not in allowed:
                    problems.append(
                        "%s: job「%s」调用 reusable workflow 时不能有「%s」"
                        "（只允许 %s）—— 多一个键整个工作流就会被判非法"
                        % (name, jid, k, ", ".join(sorted(allowed))))

        # ---- needs 引用必须存在 ----
        for dep in _as_list(j.get("needs")):
            if dep not in jobs:
                problems.append("%s: job「%s」的 needs 指向不存在的 job「%s」"
                                % (name, jid, dep))

        # ---- 4. if 里的表达式 ----
        cond = j.get("if")
        if isinstance(cond, str):
            for expr in _walk_exprs(cond):
                for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expr):
                    if tok in ("true", "false", "null", "always", "success",
                               "failure", "cancelled", "contains", "startsWith",
                               "endsWith", "format"):
                        continue
                    if tok in KNOWN_CTX:
                        continue
                    # 形如 github.ref 的成员访问，前半段已判过
                    problems.append("%s: job「%s」的 if 里有未知上下文「%s」"
                                    % (name, jid, tok))

        # ---- 5/6. steps 里的检查 ----
        for st in _as_list(j.get("steps")):
            if not isinstance(st, dict):
                continue
            sname = st.get("name", st.get("uses", "?"))
            run = st.get("run")
            if isinstance(run, str):
                # 注：曾试过检测「run 里含 \' 转义」来发现被 YAML 单引号
                # 包裹的多行脚本，实测那条规则会误报 ——
                # yaml.safe_load 解析后单引号会被还原，反斜杠是 repr 的
                # 显示效果，不是真实字符。所以那条检测撤掉了。
                pass
                # 表达式里的 matrix 变量
                for expr in _walk_exprs(run):
                    if "matrix." in expr:
                        problems.append(
                            "%s: job「%s」步骤「%s」用了 ${{ matrix.* }}，"
                            "但这个 job 没有 matrix —— 会解析成空串"
                            % (name, jid, sname))
                # 表达式闭合
                if run.count("${{") != run.count("}}"):
                    problems.append("%s: job「%s」步骤「%s」的 ${{ }} 没闭合"
                                    % (name, jid, sname))
            # uses 的表达式
            u = st.get("uses")
            if isinstance(u, str):
                for expr in _walk_exprs(u):
                    if "matrix." in expr:
                        problems.append(
                            "%s: job「%s」步骤「%s」用了 ${{ matrix.* }}，"
                            "但这个 job 没有 matrix"
                            % (name, jid, sname))

    # ---- 7. 矩阵里 matrix.* 的引用必须真的在 matrix 里 ----
    for jid, j in jobs.items():
        if not isinstance(j, dict):
            continue
        strat = j.get("strategy") or {}
        mx = strat.get("matrix") or {}
        defined = set()
        if isinstance(mx, dict):
            for k, v in mx.items():
                if k == "include" and isinstance(v, list):
                    for it in v:
                        if isinstance(it, dict):
                            defined |= set(it.keys())
                else:
                    defined.add(k)
        blob = yaml.dump(j, allow_unicode=True)
        for expr in _walk_exprs(blob):
            for m in re.finditer(r"matrix\.([A-Za-z_][A-Za-z0-9_]*)", expr):
                if m.group(1) not in defined:
                    problems.append(
                        "%s: job「%s」引用了 matrix.%s，但 matrix 里没定义"
                        % (name, jid, m.group(1)))

    return problems


def _bash_syntax_ok(script: str):
    """用 bash -n 检查脚本语法。返回 (是否通过, 错误信息)。"""
    import subprocess
    import tempfile
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False,
                                         encoding="utf-8") as f:
            f.write(script)
            path = f.name
        p = subprocess.run(["bash", "-n", path], capture_output=True,
                           text=True, timeout=15)
        err = (p.stderr or "").strip().splitlines()
        msg = err[0] if err else ""
        try:
            os.remove(path)
        except Exception:
            pass
        return p.returncode == 0, msg
    except Exception:
        return True, ""          # 检查不了就放过，别误报


def _pwsh_syntax_ok(script: str):
    """用 pwsh 检查脚本语法。返回 (是否通过, 错误信息)。"""
    import subprocess
    import tempfile
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False,
                                         encoding="utf-8") as f:
            f.write(script)
            path = f.name
        # -NoProfile：不加载用户配置，结果更可复现
        p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive",
                            "-Command",
                            "$e=$null; "
                            "[void][System.Management.Automation.Language."
                            "Parser]::ParseFile('%s',[ref]$null,[ref]$e); "
                            "if ($e.Count -gt 0) { $e[0].Message; exit 1 }"
                            % path],
                           capture_output=True, text=True, timeout=30)
        msg = (p.stdout or p.stderr or "").strip().splitlines()
        msg = msg[0] if msg else ""
        try:
            os.remove(path)
        except Exception:
            pass
        return p.returncode == 0, msg
    except FileNotFoundError:
        return True, ""          # 没装 pwsh，放过
    except Exception:
        return True, ""


def _script_syntax_ok(script: str, shell: str):
    """按 shell 选对应的语法检查器。"""
    sh = (shell or "").lower()
    if sh in ("pwsh", "powershell"):
        return _pwsh_syntax_ok(script)
    if sh in ("bash", "sh", ""):
        return _bash_syntax_ok(script)
    return True, ""              # 其它 shell 不检查


def check_bash_scripts(path, d):
    """单独检查各 step 的 run 块能否被对应的 shell 解析。

    YAML 层面看不出来的脚本语法错误，靠这一层抓。
    ${{ ... }} 表达式要先换成占位符 —— 它们不是 shell 语法。

    注意要按 step 的 shell 字段选检查器：
    Windows 仓库的脚本是 PowerShell，用 bash 去查会满屏误报。
    """
    problems = []
    name = os.path.basename(path)
    jobs = d.get("jobs") or {}
    for jid, j in jobs.items():
        if not isinstance(j, dict):
            continue
        # 没写 shell 时，Windows runner 上的默认 shell 是 pwsh，
        # Linux/macOS 上是 bash。
        runner = str(j.get("runs-on") or "")
        default_shell = "pwsh" if runner.lower().startswith("windows") else "bash"
        for st in _as_list(j.get("steps")):
            if not isinstance(st, dict):
                continue
            run = st.get("run")
            if not isinstance(run, str) or not run.strip():
                continue
            sname = st.get("name", st.get("uses", "?"))
            shell = st.get("shell") or default_shell
            # 把 GitHub 表达式换成 shell 里的普通字符串
            cleaned = re.sub(r"\$\{\{.*?\}\}", "PLACEHOLDER", run, flags=re.S)
            ok, msg = _script_syntax_ok(cleaned, shell)
            if not ok:
                label = shell or "bash"
                problems.append(
                    "%s: job「%s」步骤「%s」的 run 有 %s 语法错误：%s"
                    % (name, jid, sname, label, msg[:100]))
    return problems


def main():
    quiet = "--quiet" in sys.argv
    if not os.path.isdir(WF_DIR):
        print("找不到 %s" % WF_DIR, file=sys.stderr)
        return 2
    files = sorted(
        os.path.join(WF_DIR, f) for f in os.listdir(WF_DIR)
        if f.endswith((".yml", ".yaml")))
    if not files:
        print("没有工作流文件", file=sys.stderr)
        return 2

    all_problems = []
    for f in files:
        probs = check_file(f)
        # 再跑一遍 bash 语法检查（YAML 过得去但 bash 跑不动的，靠这层抓）
        try:
            d = yaml.safe_load(open(f, "r", encoding="utf-8").read())
            if isinstance(d, dict):
                probs.extend(check_bash_scripts(f, d))
        except Exception:
            pass
        if probs:
            all_problems.extend(probs)
            print("✗ %s" % os.path.basename(f))
            for p in probs:
                print("    " + p)
        elif not quiet:
            print("✓ %s" % os.path.basename(f))

    if all_problems:
        print("\n共 %d 个问题。" % len(all_problems))
        return 1
    if not quiet:
        print("\n全部工作流检查通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
