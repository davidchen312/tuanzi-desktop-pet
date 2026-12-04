"""不依赖系统鼠标的交互冒烟测试：直接触发 Tk 事件和菜单动作。

按 PARTNER_SKIN（或 --skin）运行，小绿 / 大虎 各自跑一遍：
    python tools/integration_probe.py --skin xiaolv
    python tools/integration_probe.py --skin dahu
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _select_skin(argv: list[str]) -> None:
    skin = None
    for i, arg in enumerate(argv):
        if arg == "--skin" and i + 1 < len(argv):
            skin = argv[i + 1]
        elif arg.startswith("--skin="):
            skin = arg.split("=", 1)[1]
    if skin:
        os.environ["PARTNER_SKIN"] = skin.strip().lower()


_select_skin(sys.argv[1:])

import tkinter as tk  # noqa: E402

from PIL import Image  # noqa: E402

from pet import config, geometry, sprites, state as state_module, win32  # noqa: E402
from pet.app import PetApp  # noqa: E402

OUT = ROOT / "tests" / "shots"
OUT.mkdir(parents=True, exist_ok=True)
TMP = ROOT / "tests" / ".tmp" / f"integration_{time.time_ns()}"
TMP.mkdir(parents=True)


def save(app: PetApp, name: str, mode_t: float | None = None) -> None:
    if mode_t is not None:
        app.mode_t = mode_t
    pose = app._build_pose()
    bubble = (
        sprites.Bubble(app.bubble_text, app.bubble_kind) if app.bubble_text else None
    )
    rgba = app.renderer.render(pose, bubble, app.render_scale)
    if rgba.size != (app.W, app.H):
        rgba = rgba.resize((app.W, app.H), Image.Resampling.BILINEAR)
    sprites.to_display(rgba, app.opaque).save(OUT / name)
    print("saved", OUT / name)


def main() -> int:
    win32.enable_dpi_awareness()
    pet_state = state_module.PetState()
    pet_state.path = TMP / "state.json"
    root = tk.Tk()
    app = PetApp(
        root,
        pet_state,
        script_path=ROOT / "main.pyw",
        first_run=False,
        opaque=False,
    )
    root.update()
    app.mode = "idle"
    app.mode_t = 0.3
    app._render()
    app.root.update()
    print("geom0", app.root.winfo_geometry(), app.x, app.y, app.W, app.H)
    app.set_scale("大")
    app.root.update()
    print("geom1", app.root.winfo_geometry(), app.x, app.y, app.W, app.H)
    app.set_scale("中")
    app.root.update()
    print("geom2", app.root.winfo_geometry(), app.x, app.y, app.W, app.H)

    if app.pickups:
        pickup = app.pickups[0]
        app.x = max(0, pickup.center_x - app.W / 2)
        app.y = geometry.floor_y(app.work_area, app.H)
        app._update_geometry()
        app.root.update()
        print("pickup before", app.root.winfo_geometry(), app.W, app.H)
        app._check_pickups()
        app.root.update()
        print(
            "pickup after",
            app.root.winfo_geometry(),
            app.W,
            app.H,
            app.x,
            app.y,
            app.state.pickups_eaten,
        )

    # 合成一次点击（不移动系统鼠标）
    app.label.event_generate(
        "<Button-1>",
        x=int(app.W / 2),
        y=int(app.H * 0.65),
        rootx=int(app.x + app.W / 2),
        rooty=int(app.y + app.H * 0.65),
    )
    app.label.event_generate(
        "<ButtonRelease-1>",
        x=int(app.W / 2),
        y=int(app.H * 0.65),
        rootx=int(app.x + app.W / 2),
        rooty=int(app.y + app.H * 0.65),
    )
    app.root.update()
    print("after click mode=", app.mode, "pets=", app.state.counters.pets)
    save(app, "app_happy.png", 0.3)

    app._menu_feed()
    print("after feed mode=", app.mode, "feeds=", app.state.counters.feeds)
    save(app, "app_eat.png", 0.7)

    app._menu_play()
    print("after play mode=", app.mode, "plays=", app.state.counters.plays)
    save(app, "app_play.png", 0.6)

    if config.HAS_CANNON:
        app._menu_fire()
        print("after fire mode=", app.mode, "shells=", len(app.shells))
        save(app, "app_fire.png", 0.05)
        time.sleep(0.2)
        app.root.update()
        print("shell positions=", [(round(s.x), round(s.y)) for s in app.shells])

    app._menu_sleep()
    print("after sleep mode=", app.mode, "sleeping=", app.state.sleeping)
    save(app, "app_sleep.png", 0.6)

    app._menu_status()
    save(app, "app_status.png")

    # 拖拽 / 抛掷：直接生成 Tk 事件，不依赖系统鼠标
    app._wake()
    app.mode = "idle"
    app.mode_t = 0.0
    bx = int(app.W / 2)
    by = int(app.H * 0.65)
    start_x, start_y = app.x, app.y
    app.label.event_generate(
        "<Button-1>",
        x=bx,
        y=by,
        rootx=int(start_x + bx),
        rooty=int(start_y + by),
    )
    for step in range(1, 7):
        app.label.event_generate(
            "<B1-Motion>",
            x=bx,
            y=by - step * 15,
            rootx=int(start_x + bx),
            rooty=int(start_y + by - step * 15),
            state=0x100,
        )
    app.label.event_generate(
        "<ButtonRelease-1>",
        x=bx,
        y=by - 90,
        rootx=int(start_x + bx),
        rooty=int(start_y + by - 90),
    )
    app.root.update()
    print("drag dragging=", app._dragging, "falling=", app._falling, "y=", app.y)
    for _ in range(400):
        app._step_fall(1 / 60)
        if not app._falling:
            break
    print(
        "drop mode=",
        app.mode,
        "y=",
        app.y,
        "floor=",
        geometry.floor_y(app.work_area, app.H),
    )
    save(app, "app_drop.png")
    w, h = app.alpha_size
    hx, hy = config.HIT_BODY_POINT
    print(
        "hit body=",
        sprites.is_opaque_alpha(app.current_alpha, w, h, hx, hy),
        "hit corner=",
        sprites.is_opaque_alpha(app.current_alpha, w, h, 4, 4),
    )

    # 吃掉剩下的拾取物，验证总数与最终体型
    app._wake()
    app.root.update()
    while app.pickups:
        pickup = app.pickups[0]
        app.x = max(0, pickup.center_x - app.W / 2)
        app.y = geometry.floor_y(app.work_area, app.H)
        app._update_geometry()
        app._check_pickups()
        app.root.update()
    print(
        "all pickups eaten=",
        app.state.pickups_eaten,
        "remaining windows=",
        len(app.pickups),
        "size=",
        app.W,
        app.H,
    )

    app.quit()
    print("done")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skin", choices=["xiaolv", "dahu"], default=None)
    args = parser.parse_args()
    raise SystemExit(main())
