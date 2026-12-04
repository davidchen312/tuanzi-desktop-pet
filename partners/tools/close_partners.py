"""伙伴们都回家：优雅关闭所有（或指定）正在运行的伙伴。

读取 %APPDATA%/DeskCatPet/partners/*/pid，向伙伴窗口发 WM_CLOSE，
伙伴会走自己的 quit() 存档并退出；窗口枚举不到时回退结束进程。

用法：
    python tools/close_partners.py             :: 关闭全部伙伴
    python tools/close_partners.py xiaolv      :: 只关小绿
    python tools/close_partners.py dahu        :: 只关大虎
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pet import win32  # noqa: E402


def main(argv: list[str]) -> int:
    target = argv[0].strip().lower() if argv else None
    if target in ("", "all"):
        target = None
    pids = win32.read_partner_pids()
    if target:
        pids = [(a, p) for (a, p) in pids if a.lower() == target]
    if not pids:
        print("没有正在运行的伙伴。")
        return 0
    for app_id, pid in pids:
        win32.close_partner(app_id)
        print("已向 %s（pid %s）道别。" % (app_id, pid))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
