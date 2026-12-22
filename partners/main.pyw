#!/usr/bin/env pythonw
"""伙伴桌宠入口（小绿 / 大虎）。

用 pythonw 启动无控制台版本：
    pythonw main.pyw --skin xiaolv          :: 小绿（绿色小恐龙）
    pythonw main.pyw --skin dahu            :: 大虎（虎式坦克）
    python main.pyw --skin dahu --debug
    python main.pyw --skin xiaolv --preview preview.png

不传 --skin 时读环境变量 PARTNER_SKIN，默认小绿。
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _select_skin_from_args(argv: list[str] | None) -> str:
    """在导入 pet 包之前确定皮肤：--skin 参数 > 环境变量 > exe 名 > 默认小绿。"""
    skin = os.environ.get("PARTNER_SKIN", "")
    args = argv if argv is not None else sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--skin" and i + 1 < len(args):
            skin = args[i + 1]
        elif arg.startswith("--skin="):
            skin = arg.split("=", 1)[1]
    skin = skin.strip().lower()
    if skin not in ("xiaolv", "dahu", "xiaomao", "xiaoxue", "xiaoju", "xiaozi"):
        # 打包后双击 小绿.exe / 大虎.exe / 小耄.exe 也能选对皮肤
        skin = ""
        if getattr(sys, "frozen", False):
            exe_name = os.path.basename(sys.executable).lower()
            if "dahu" in exe_name or "大虎" in exe_name:
                skin = "dahu"
            elif "xiaolv" in exe_name or "小绿" in exe_name:
                skin = "xiaolv"
            elif "xiaomao" in exe_name or "小耄" in exe_name:
                skin = "xiaomao"
            elif "xiaoxue" in exe_name or "小雪" in exe_name:
                skin = "xiaoxue"
            elif "xiaoju" in exe_name or "小橘" in exe_name:
                skin = "xiaoju"
            elif "xiaozi" in exe_name or "小紫" in exe_name:
                skin = "xiaozi"
        skin = skin or "xiaolv"
    os.environ["PARTNER_SKIN"] = skin
    return skin


# 必须先于 from pet import config 执行
_selected_skin = _select_skin_from_args(None)

from pet import config, state as state_module, win32  # noqa: E402

log = logging.getLogger("pet")


def setup_logging(debug: bool) -> None:
    handlers: list[logging.Handler] = []
    for path in config.log_candidates():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handlers.append(
                RotatingFileHandler(
                    path,
                    maxBytes=512 * 1024,
                    backupCount=1,
                    encoding="utf-8",
                )
            )
            break
        except OSError:
            continue
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    if not handlers:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=config.APP_NAME)
    parser.add_argument("--skin", choices=["xiaolv", "dahu", "xiaomao"],
                        default=None, help="选择皮肤：xiaolv=小绿 / dahu=大虎 / xiaomao=小耄")
    parser.add_argument("--debug", action="store_true", help="输出调试日志")
    parser.add_argument("--reset", action="store_true", help="清空存档后启动")
    parser.add_argument("--demo", action="store_true", help="循环展示动作，用于截图")
    parser.add_argument("--opaque", action="store_true", help="透明失效时的卡片后备模式")
    parser.add_argument(
        "--scale",
        type=float,
        choices=[0.75, 1.0, 1.25],
        help="覆盖启动大小（小/中/大）",
    )
    parser.add_argument(
        "--preview",
        nargs="?",
        const="preview.png",
        metavar="PATH",
        help="生成造型预览图后退出",
    )
    return parser


def reset_state() -> None:
    for path in config.state_candidates():
        for candidate in (path, path.with_name(path.name + ".bad")):
            try:
                if candidate.exists():
                    candidate.unlink()
            except OSError:
                log.warning("删除存档失败 %s", candidate)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(args.debug)
    log.info("启动 %s v%s skin=%s pid=%s", config.APP_NAME, config.VERSION,
             config.SKIN, os.getpid())

    if args.preview:
        from tools.preview import main as preview_main

        target = Path(args.preview)
        if not target.is_absolute():
            target = ROOT / target
        preview_main(str(target))
        return 0

    ok, mutex = win32.single_instance()
    if not ok:
        log.info("已经有一个 %s 在运行，退出", config.APP_NAME)
        return 0

    win32.write_pid_file()

    if args.reset:
        reset_state()

    existing_state = any(path.exists() for path in config.state_candidates())
    pet_state = state_module.PetState.load()
    first_run = not existing_state

    win32.enable_dpi_awareness()

    import tkinter as tk

    root: tk.Tk | None = None
    app = None
    try:
        from pet.app import PetApp

        root = tk.Tk()
        app = PetApp(
            root,
            pet_state,
            script_path=(Path(sys.executable)
                         if getattr(sys, "frozen", False)
                         else ROOT / "main.pyw"),
            first_run=first_run,
            scale_override=args.scale,
            opaque=args.opaque,
            demo=args.demo,
            mutex_handle=mutex,
        )
        root.mainloop()
        return 0
    except Exception:
        log.exception("程序异常退出")
        try:
            if root is not None:
                from tkinter import messagebox

                messagebox.showerror(
                    config.APP_NAME,
                    f"{config.APP_NAME}遇到问题，详情见：\n{config.log_candidates()[0]}",
                    parent=root,
                )
            else:
                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"{config.APP_NAME}遇到问题，详情见：\n{config.log_candidates()[0]}",
                    config.APP_NAME,
                    0x10,
                )
        except Exception:
            pass
        return 1
    finally:
        if app is not None:
            try:
                app._save(force=True)
            except Exception:
                pass
        if mutex:
            try:
                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex))
            except Exception:
                pass
        win32.clear_pid_file()
        log.info("退出")


if __name__ == "__main__":
    raise SystemExit(main())
