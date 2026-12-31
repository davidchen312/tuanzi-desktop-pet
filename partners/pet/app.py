"""桌面宠物主程序：窗口、动画循环、行为状态机和菜单（小绿 / 大虎共用）。

两个皮肤由 config（--skin）决定：造型、台词、拾取物（金币/能量星）、
菜单文案、粒子与姿势参数都走 config 里的皮肤注册表；
大虎专属的开炮系统由 config.HAS_CANNON 开关。
"""

from __future__ import annotations

import json
import logging
import math
import random
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import tkinter as tk
from PIL import Image, ImageTk
from tkinter import messagebox

from . import bond, config, geometry, sprites, state as state_module, win32

log = logging.getLogger(__name__)


# v2.7.12：主团子写 companion_policy.json，伙伴进程每次散步前读一次。
# 这样在团子右键里关掉「自动散步」，正在桌面上跑的伙伴也会立刻停下。
_WALK_POLICY_CACHE = {"mtime": -1.0, "allowed": True}


def _auto_walk_allowed():
    import os as _os
    env = _os.environ.get("DESKCAT_AUTO_WALK")
    allowed = (env != "0") if env is not None else True
    try:
        path = (Path(_os.environ.get("APPDATA", str(Path.home())))
                / "DeskCatPet" / "companion_policy.json")
        st = path.stat()
        if st.st_mtime != _WALK_POLICY_CACHE["mtime"]:
            with path.open("r", encoding="utf-8") as _f:
                _data = json.load(_f)
            _WALK_POLICY_CACHE["allowed"] = bool(_data.get("auto_walk", True))
            _WALK_POLICY_CACHE["mtime"] = st.st_mtime
        allowed = _WALK_POLICY_CACHE["allowed"]
    except Exception:
        pass
    return allowed


@dataclass
class Pickup:
    """桌面拾取物：小绿=金币，大虎=能量星。"""
    window: tk.Toplevel
    x: int
    y: int
    size: int
    photo: ImageTk.PhotoImage

    @property
    def center_x(self) -> float:
        return self.x + self.size / 2

    @property
    def center_y(self) -> float:
        return self.y + self.size / 2

    def move(self, x: int, y: int) -> None:
        self.x = int(x)
        self.y = int(y)
        try:
            self.window.geometry(f"{self.size}x{self.size}+{self.x}+{self.y}")
        except tk.TclError:
            pass

    def destroy(self) -> None:
        try:
            self.window.destroy()
        except tk.TclError:
            pass


@dataclass
class Shell:
    window: tk.Toplevel
    x: float
    y: float
    vx: float
    vy: float
    age: float
    life: float
    size: int
    photo: ImageTk.PhotoImage

    def move(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        try:
            self.window.geometry(f"{self.size}x{self.size}+{int(self.x)}+{int(self.y)}")
        except tk.TclError:
            pass

    def destroy(self) -> None:
        try:
            self.window.destroy()
        except tk.TclError:
            pass


@dataclass
class Burst:
    window: tk.Toplevel
    x: float
    y: float
    age: float
    life: float
    size: int
    photo: ImageTk.PhotoImage

    def destroy(self) -> None:
        try:
            self.window.destroy()
        except tk.TclError:
            pass


class PetApp:
    def __init__(
        self,
        root: tk.Tk,
        pet_state: state_module.PetState,
        script_path: Path,
        first_run: bool = False,
        scale_override: float | None = None,
        opaque: bool = False,
        demo: bool = False,
        mutex_handle: int | None = None,
    ) -> None:
        self.root = root
        self.state = pet_state
        self.script_path = script_path
        self.first_run = first_run
        self.opaque = opaque
        self.demo = demo
        self.mutex_handle = mutex_handle

        self.dpi_scale = win32.get_dpi_scale()
        self.growth_factor = self._growth_factor()
        self.base_scale = scale_override or pet_state.scale
        self.base_scale = max(0.6, min(1.5, self.base_scale))
        self.work_area = win32.get_work_area()
        self.scale = self._effective_scale(self.base_scale)
        self.render_scale = self._render_scale(self.base_scale)
        self.W, self.H = self._window_size(self.scale)
        self.pickup_size = max(24, int(round(config.PICKUP_BASE * self.dpi_scale)))
        self.pickup_margin = int(round(config.PICKUP_SPAWN_MARGIN * self.dpi_scale))
        self.pickup_floor_margin = int(round(5 * self.dpi_scale))
        self.pickups: list[Pickup] = []
        self.shell_size = max(24, int(round(40 * self.dpi_scale)))
        self.shell_speed = 900.0 * self.dpi_scale
        self.shell_gravity = 260.0 * self.dpi_scale
        self.burst_size = max(28, int(round(56 * self.dpi_scale)))
        self.shells: list[Shell] = []
        self.bursts: list[Burst] = []

        self.renderer = sprites.SpriteRenderer()
        self.photo: ImageTk.PhotoImage | None = None
        self._photo_cache: OrderedDict[
            tuple, tuple[ImageTk.PhotoImage, bytes, tuple[int, int]]
        ] = OrderedDict()
        self._last_photo_key: tuple | None = None
        self.current_alpha: bytes | None = None
        self.alpha_size = (0, 0)
        self._last_geom: str | None = None
        self._closing = False
        self._after_id: str | None = None
        self._last_tick = time.monotonic()
        self._last_save = time.monotonic()
        self._last_work_check = time.monotonic()

        self._pressed = False
        self._dragging = False
        self._drag_offset = (0.0, 0.0)
        self._press_start = (0.0, 0.0, 0.0)
        self._drag_samples: list[tuple[float, float, float]] = []
        self._last_click_time = 0.0
        self._falling = False
        self.vx = 0.0
        self.vy = 0.0

        self.mode = "sleep" if pet_state.sleeping else "idle"
        self.mode_t = 0.0
        self.mode_duration = 0.0
        self.facing = 1
        self.walk_target_x = 0.0
        self.blink = 0.0
        self.blink_start = -1.0
        self.blink_next = self._last_tick + random.uniform(config.BLINK_MIN, config.BLINK_MAX)
        self.pupil_x = 0.0      # 小绿：眼睛不追鼠标，瞳孔恒居中
        self.pupil_y = 0.0
        self.particles: list[dict] = []
        self.bubble_text = ""
        self.bubble_kind = "speech"
        self.bubble_until = 0.0

        self.next_idle_at = self._last_tick + random.uniform(config.IDLE_MIN, config.IDLE_MAX)
        self.next_chat_at = self._last_tick + random.uniform(config.CHAT_MIN, config.CHAT_MAX)
        # v1.12.0：伙伴之间的关系（跨进程共享，靠 bond.json）
        self._next_heartbeat = 0.0
        self._next_chitchat = self._last_tick + random.uniform(
            config.PARTNER_CHITCHAT_MIN, config.PARTNER_CHITCHAT_MAX)
        # 打招呼：启动时跟已经在场的伙伴问好，
        # 之后每次心跳看看有没有新来的，有就回应一句。
        self._greeted = set()          # 已经打过招呼的 skin
        self._pending_greet = []       # 启动时在场、等着被问候的
        self.next_need_at = self._last_tick + 30.0
        self.last_interaction = time.monotonic()
        self._menu_open = False
        self._click_through = False
        self.hwnd = 0
        self._demo_index = 0
        self._demo_timer = 0.0

        log.debug("初始化窗口")
        self.x, self.y = self._initial_position()
        self._setup_window()
        log.debug("窗口样式完成")
        self._build_menu()
        self._bind_events()

        self.root.update_idletasks()
        self.root.update()
        log.debug("Tk 首次 update 完成")
        self.hwnd = win32.get_hwnd(self.root.winfo_id())
        log.debug("hwnd=%s", self.hwnd)
        win32.set_tool_window(self.hwnd)
        log.debug("工具窗口样式完成")
        self.root.deiconify()
        self.root.lift()
        self.root.update()
        log.debug("deiconify 完成")
        self._render()
        log.debug("首帧渲染完成")
        if not self.demo:
            self._spawn_pickups()
        self.root.after(60, self._start)

    # ------------------------------------------------------------------ 初始化
    def _growth_factor(self) -> float:
        eaten = max(0, min(config.PICKUP_TOTAL, int(self.state.pickups_eaten)))
        return 1.0 + config.PICKUP_GROWTH * eaten

    def _effective_scale(self, base: float) -> float:
        raw = base * self.growth_factor * self.dpi_scale
        max_h = self.work_area.height * 0.7
        if config.BASE_H * raw > max_h:
            raw = max(0.55, max_h / config.BASE_H)
        return raw

    def _render_scale(self, base: float) -> float:
        """高分屏上不要直接画 2 倍大图：按 1.25 倍左右绘制再放大，快很多。"""
        boost = min(1.25, max(1.0, math.sqrt(self.dpi_scale)))
        return base * self.growth_factor * boost

    @staticmethod
    def _window_size(scale: float) -> tuple[int, int]:
        return (
            max(1, int(round(config.BASE_W * scale))),
            max(1, int(round(config.BASE_H * scale))),
        )

    def _initial_position(self) -> tuple[float, float]:
        floor = geometry.floor_y(self.work_area, self.H)
        if self.state.window_x is None:
            x, _ = geometry.default_position(self.work_area, self.W, self.H)
            return float(x), floor
        x, y = geometry.clamp_window(
            self.state.window_x, floor, self.W, self.H, self.work_area
        )
        return float(x), float(y)

    def _setup_window(self) -> None:
        self.root.withdraw()
        self.root.title(config.APP_NAME)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        if not self.opaque:
            try:
                self.root.attributes("-transparentcolor", config.CHROMA)
            except tk.TclError:
                log.warning("当前环境不支持透明色键", exc_info=True)
                self.opaque = True
        try:
            self.root.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        bg = config.OPAQUE_BG if self.opaque else config.CHROMA
        self.root.configure(bg=bg)
        self.label = tk.Label(
            self.root,
            bg=bg,
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
        )
        self.label.pack(fill="both", expand=True)
        self.root.geometry(f"{self.W}x{self.H}+{int(round(self.x))}+{int(round(self.y))}")
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    # ------------------------------------------------------------------ 拾取物
    def _spawn_pickups(self) -> None:
        self._destroy_pickups()
        remaining = max(0, min(config.PICKUP_TOTAL, config.PICKUP_TOTAL - self.state.pickups_eaten))
        if remaining <= 0:
            return
        area = self.work_area
        size = self.pickup_size
        margin = self.pickup_margin
        low = area.left + margin
        high = max(low, area.right - size - margin)
        y = max(area.top, area.bottom - size - self.pickup_floor_margin)
        chosen: list[int] = []
        pet_center = self.x + self.W / 2
        for index in range(remaining):
            for _ in range(40):
                x = random.randint(int(low), int(high))
                if abs(x + size / 2 - pet_center) < self.W * 0.65:
                    continue
                if any(abs(x - other) < size * 1.8 for other in chosen):
                    continue
                chosen.append(x)
                break
            else:
                span = max(0, high - low)
                chosen.append(int(low + span * (index + 1) / (remaining + 1)))
        for x in chosen:
            pickup = self._create_pickup(int(x), int(y))
            self.pickups.append(pickup)
        self.root.lift()

    def _create_pickup(self, x: int, y: int) -> Pickup:
        size = self.pickup_size
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if not self.opaque:
            try:
                window.attributes("-transparentcolor", config.CHROMA)
            except tk.TclError:
                log.debug("%s窗口不支持透明色键", config.PICKUP_NAME, exc_info=True)
        try:
            window.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        bg = config.OPAQUE_BG if self.opaque else config.CHROMA
        window.configure(bg=bg)
        photo = ImageTk.PhotoImage(sprites.pickup_image(size, self.opaque))
        label = tk.Label(
            window,
            image=photo,
            bg=bg,
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
        )
        label.pack()
        window.geometry(f"{size}x{size}+{x}+{y}")
        window.update_idletasks()
        hwnd = win32.get_hwnd(window.winfo_id())
        win32.set_tool_window(hwnd)
        window.deiconify()
        window.update()
        win32.set_click_through(hwnd, True)
        window.lift()
        return Pickup(window, x, y, size, photo)

    def _destroy_pickups(self) -> None:
        for pickup in self.pickups:
            pickup.destroy()
        self.pickups.clear()

    def _reposition_pickups(self) -> None:
        if not self.pickups:
            return
        area = self.work_area
        size = self.pickup_size
        y = max(area.top, area.bottom - size - self.pickup_floor_margin)
        low = area.left + self.pickup_margin
        high = max(low, area.right - size - self.pickup_margin)
        for pickup in self.pickups:
            x = geometry.clamp(pickup.x, float(low), float(high))
            pickup.move(int(x), int(y))

    def _check_pickups(self) -> None:
        if not self.pickups or self._closing or self._menu_open:
            return
        if self._dragging or self._falling or self.state.sleeping or self.mode == "sleep":
            return
        px = self.x + self.W * 0.5
        py = self.y + self.H * 0.72
        for pickup in list(self.pickups):
            if (
                abs(px - pickup.center_x) <= self.W * 0.18 + pickup.size * 0.45
                and abs(py - pickup.center_y) <= self.H * 0.22 + pickup.size * 0.5
            ):
                self._collect_pickup(pickup)
                break

    def _collect_pickup(self, pickup: Pickup) -> None:
        if pickup not in self.pickups:
            return
        self.pickups.remove(pickup)
        pickup.destroy()
        if self.state.pickups_eaten >= config.PICKUP_TOTAL:
            return
        self.state.pickups_eaten += 1
        self.state.stats.mood = min(100.0, self.state.stats.mood + 3.0)
        self._spawn_stars(8)
        self._spawn_hearts(3)
        if self.state.pickups_eaten >= config.PICKUP_TOTAL:
            self._say_choice("pickup_all", seconds=4.0)
        else:
            self._say_choice("pickup", seconds=3.0)
        self._set_mode("happy", 1.2)
        self.last_interaction = time.monotonic()
        self._apply_growth()
        self._save()

    def _apply_growth(self) -> None:
        old_center = self.x + self.W / 2
        old_floor = geometry.floor_y(self.work_area, self.H)
        was_on_floor = abs(self.y - old_floor) < 2
        self.growth_factor = self._growth_factor()
        self.scale = self._effective_scale(self.base_scale)
        self.render_scale = self._render_scale(self.base_scale)
        new_w, new_h = self._window_size(self.scale)
        if (new_w, new_h) == (self.W, self.H):
            return
        self.W, self.H = new_w, new_h
        self.renderer.clear()
        self._photo_cache.clear()
        self._last_photo_key = None
        self._last_geom = None
        self.x = geometry.clamp(
            old_center - self.W / 2,
            float(self.work_area.left),
            float(self.work_area.right - self.W),
        )
        if was_on_floor:
            self.y = geometry.floor_y(self.work_area, self.H)
        else:
            self.y = geometry.clamp(
                self.y,
                float(self.work_area.top),
                float(self.work_area.bottom - self.H),
            )
        self._update_geometry()
        self._render()
        self._force_geometry()
        self.root.lift()

    def _idle_delay(self) -> float:
        if self.pickups:
            return random.uniform(config.PICKUP_SEEK_DELAY_MIN, config.PICKUP_SEEK_DELAY_MAX)
        return random.uniform(4.0, 10.0)

    # ------------------------------------------------------------------ 炮弹（大虎）
    def _spawn_shell(self) -> None:
        base_x = 266.0 if self.facing > 0 else config.BASE_W - 266.0
        base_y = 142.0
        mx = self.x + base_x * self.scale
        my = self.y + base_y * self.scale
        dx = (76.0 if self.facing > 0 else -76.0)
        dy = -34.0
        norm = math.hypot(dx, dy) or 1.0
        vx = dx / norm * self.shell_speed
        vy = dy / norm * self.shell_speed
        angle = math.degrees(math.atan2(vy, vx))
        size = self.shell_size
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if not self.opaque:
            try:
                window.attributes("-transparentcolor", config.CHROMA)
            except tk.TclError:
                pass
        try:
            window.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        bg = config.OPAQUE_BG if self.opaque else config.CHROMA
        window.configure(bg=bg)
        photo = ImageTk.PhotoImage(sprites.shell_image(size, angle, self.opaque))
        label = tk.Label(
            window, image=photo, bg=bg, bd=0, highlightthickness=0, padx=0, pady=0
        )
        label.pack()
        sx = mx - size / 2
        sy = my - size / 2
        window.geometry(f"{size}x{size}+{int(sx)}+{int(sy)}")
        window.update_idletasks()
        hwnd = win32.get_hwnd(window.winfo_id())
        win32.set_tool_window(hwnd)
        window.deiconify()
        window.update()
        win32.set_click_through(hwnd, True)
        window.lift()
        self.shells.append(Shell(window, sx, sy, vx, vy, 0.0, 1.3, size, photo))

    def _update_shells(self, dt: float) -> None:
        if not self.shells:
            return
        area = self.work_area
        alive: list[Shell] = []
        for shell in self.shells:
            shell.age += dt
            shell.x += shell.vx * dt
            shell.y += shell.vy * dt
            shell.vy += self.shell_gravity * dt
            shell.move(shell.x, shell.y)
            out = (
                shell.x < area.left - shell.size
                or shell.x > area.right + shell.size
                or shell.y < area.top - shell.size
                or shell.y > area.bottom + shell.size
            )
            if shell.age >= shell.life or out:
                cx = min(max(shell.x + shell.size / 2, area.left), area.right)
                cy = min(max(shell.y + shell.size / 2, area.top), area.bottom)
                self._spawn_burst(cx, cy)
                shell.destroy()
            else:
                alive.append(shell)
        self.shells = alive

    def _spawn_burst(self, x: float, y: float) -> None:
        size = self.burst_size
        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if not self.opaque:
            try:
                window.attributes("-transparentcolor", config.CHROMA)
            except tk.TclError:
                pass
        try:
            window.attributes("-toolwindow", True)
        except tk.TclError:
            pass
        bg = config.OPAQUE_BG if self.opaque else config.CHROMA
        window.configure(bg=bg)
        photo = ImageTk.PhotoImage(sprites.burst_image(size, self.opaque))
        label = tk.Label(
            window, image=photo, bg=bg, bd=0, highlightthickness=0, padx=0, pady=0
        )
        label.pack()
        window.geometry(f"{size}x{size}+{int(x - size / 2)}+{int(y - size / 2)}")
        window.update_idletasks()
        hwnd = win32.get_hwnd(window.winfo_id())
        win32.set_tool_window(hwnd)
        window.deiconify()
        window.update()
        win32.set_click_through(hwnd, True)
        window.lift()
        self.bursts.append(Burst(window, x, y, 0.0, 0.3, size, photo))

    def _update_bursts(self, dt: float) -> None:
        if not self.bursts:
            return
        alive: list[Burst] = []
        for burst in self.bursts:
            burst.age += dt
            if burst.age >= burst.life:
                burst.destroy()
            else:
                alive.append(burst)
        self.bursts = alive

    def _build_menu(self) -> None:
        menu_bg = config.hex_color("bubble")
        menu_fg = config.hex_color("outline")
        active_bg = config.hex_color(config.MENU_ACTIVE_COLOR)
        self.menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=menu_bg,
            fg=menu_fg,
            activebackground=active_bg,
            activeforeground="#ffffff",
            bd=0,
            relief="flat",
            font=(config.TK_FONT_FAMILY, 9),
        )
        self.menu.add_command(label=config.MENU["pet"], command=self._menu_pet)
        self.menu.add_command(label=config.MENU["feed"], command=self._menu_feed)
        self.menu.add_command(label=config.MENU["play"], command=self._menu_play)
        if config.HAS_CANNON:
            self.menu.add_command(label=config.MENU["fire"], command=self._menu_fire)
        self.menu.add_command(label=config.MENU["sleep"], command=self._menu_sleep)
        self.menu.add_command(label=config.MENU["say"], command=self._menu_say)
        self.menu.add_command(label=config.MENU["status"], command=self._menu_status)
        self.menu.add_separator()

        self.size_var = tk.StringVar(value=self._scale_label())
        size_menu = tk.Menu(
            self.menu,
            tearoff=0,
            bg=menu_bg,
            fg=menu_fg,
            activebackground=active_bg,
            activeforeground="#ffffff",
            font=(config.TK_FONT_FAMILY, 9),
        )
        for label in config.SCALE_LABELS:
            size_menu.add_radiobutton(
                label=label,
                variable=self.size_var,
                value=label,
                command=lambda value=label: self.set_scale(value),
            )
        self.menu.add_cascade(label=config.MENU["size"], menu=size_menu)

        self.autostart_var = tk.BooleanVar(value=win32.is_autostart_enabled())
        self.menu.add_checkbutton(
            label=config.MENU["autostart"],
            variable=self.autostart_var,
            command=self._toggle_autostart,
        )
        self.menu.add_command(label=config.MENU["center"], command=self._reset_position)
        self.menu.add_separator()
        self.menu.add_command(label=config.MENU["about"], command=self._about)
        self.menu.add_command(label=config.MENU["quit"], command=self.quit)

    def _bind_events(self) -> None:
        self.label.bind("<Button-1>", self._on_press)
        self.label.bind("<B1-Motion>", self._on_motion)
        self.label.bind("<ButtonRelease-1>", self._on_release)
        self.label.bind("<Button-3>", self._on_right_click)

    def _scale_label(self) -> str:
        closest = min(
            config.SCALE_LABELS,
            key=lambda name: abs(config.SCALE_LABELS[name] - self.base_scale),
        )
        return closest

    # ------------------------------------------------------------------ 主循环
    def _start(self) -> None:
        if self._closing:
            return
        now = time.monotonic()
        if self.demo:
            self.mode = "idle"
            self.mode_t = 0.0
            self._say_choice("boot")
        elif self.state.sleeping:
            self.mode = "sleep"
            self.mode_t = 0.0
        elif self.first_run:
            self._say_choice("tutorial", seconds=config.TUTORIAL_SECONDS)
        else:
            self._say_choice(self._greeting_key(), seconds=4.0)
        self.next_chat_at = now + random.uniform(config.CHAT_MIN, config.CHAT_MAX)
        self.next_idle_at = now + self._idle_delay()
        self._last_tick = now

        # v1.12.0：进场。看看别的伙伴是不是已经在了 ——
        # 有的话先跟人家问个好（macOS 版是同一个意思）。
        try:
            self._pending_greet = bond.join(
                config.PARTNERS_DATA_ROOT, config.SKIN,
                bond.skin_name(config.SKIN))
            # 已经打过招呼的记下来，免得重复问候同一个人
            for other in self._pending_greet:
                if other.get("skin"):
                    self._greeted.add(other["skin"])
            if self._pending_greet:
                self._bond_greet()
        except Exception:
            log.debug("进场登记失败", exc_info=True)

        self._tick()

    def _tick(self) -> None:
        if self._closing:
            return
        now = time.monotonic()
        dt = max(0.0, min(0.12, now - self._last_tick))
        self._last_tick = now
        try:
            was_sleeping = self.mode == "sleep"
            self.state.advance(dt)
            if was_sleeping:
                self.state.stats.rest(dt / 60.0)
                self.state.last_seen = state_module.now_local()
            self._update_work_area(now)
            self._update_cursor(now, dt)
            self._update_behavior(now, dt)
            self._check_pickups()
            self._update_shells(dt)
            self._update_bursts(dt)
            self._update_particles(dt)
            self._update_bubble(now)
            self._bond_tick(now)
            self._render()
            self._update_click_through()
            self._maybe_save(now)
        except Exception:
            log.exception("主循环异常")
            self._say_choice("error", seconds=3.0)
        finally:
            if not self._closing:
                self._after_id = self.root.after(config.FRAME_MS, self._tick)

    # ------------------------------------------------------------------ 位置
    def _move_to(self, x: float, y: float) -> None:
        self.x, self.y = geometry.clamp_window(x, y, self.W, self.H, self.work_area)
        self._update_geometry()

    def _update_geometry(self) -> None:
        geom = f"{self.W}x{self.H}+{int(round(self.x))}+{int(round(self.y))}"
        if geom != self._last_geom:
            try:
                self.root.geometry(geom)
                self._last_geom = geom
            except tk.TclError:
                log.debug("窗口已销毁，跳过几何更新", exc_info=True)

    def _force_geometry(self) -> None:
        """改变尺寸后，等 Tk 处理完图片请求，再强制落一次位置。"""
        try:
            self.root.update_idletasks()
        except tk.TclError:
            return
        self._last_geom = None
        self._update_geometry()

    def _update_work_area(self, now: float) -> None:
        if now - self._last_work_check < 2.0:
            return
        self._last_work_check = now
        area = win32.get_work_area()
        if area == self.work_area:
            return
        self.work_area = area
        if not self._dragging and not self._falling:
            self.x, self.y = geometry.clamp_window(
                self.x, geometry.floor_y(area, self.H), self.W, self.H, area
            )
        else:
            self.x, self.y = geometry.clamp_window(self.x, self.y, self.W, self.H, area)
        self._update_geometry()
        self._reposition_pickups()

    # ------------------------------------------------------------------ 光标与眨眼
    def _update_cursor(self, now: float, dt: float) -> None:
        # 无眼睛追踪，保证表情帧可以缓存。
        if now >= self.blink_next:
            self.blink_start = now
            self.blink_next = now + random.uniform(config.BLINK_MIN, config.BLINK_MAX)
        if self.blink_start >= 0:
            progress = (now - self.blink_start) / config.BLINK_DURATION
            if progress >= 1.0:
                self.blink = 0.0
                self.blink_start = -1.0
            else:
                self.blink = 1.0 - abs(2.0 * progress - 1.0)
        else:
            self.blink = 0.0

    # ------------------------------------------------------------------ 行为
    def _set_mode(self, mode: str, duration: float = 0.0) -> None:
        self.mode = mode
        self.mode_t = 0.0
        self.mode_duration = duration

    def _update_behavior(self, now: float, dt: float) -> None:
        if self._menu_open or self._closing:
            return
        if self.demo:
            self._demo_behavior(now, dt)
            return
        if self._dragging:
            self.mode = "drag"
            self.mode_t += dt
            return
        if self._falling:
            self._step_fall(dt)
            return
        if self.mode in ("happy", "eat", "play", "land", "wake", "fire"):
            self.mode_t += dt
            if self.mode_t >= self.mode_duration:
                self._finish_action(now)
            return
        if self.mode == "sleep":
            self.mode_t += dt
            return
        if self.state.sleeping:
            self._enter_sleep(announce=False)
            return

        if self.mode == "walk":
            if not _auto_walk_allowed():
                self.mode = "idle"
                self.mode_t = 0.0
                self.next_idle_at = now + self._idle_delay()
                return
            self.mode_t += dt
            speed = config.WALK_SPEED * self.scale
            dx = self.walk_target_x - self.x
            if abs(dx) <= max(2.0, speed * dt) or self.mode_t > 6.0:
                self.mode = "idle"
                self.mode_t = 0.0
                self.next_idle_at = now + self._idle_delay()
            else:
                self.facing = 1 if dx > 0 else -1
                step = min(abs(dx), speed * dt)
                self.x += math.copysign(step, dx)
                self.y = geometry.floor_y(self.work_area, self.H)
            return

        # idle / sad
        self.mode_t += dt
        if self.state.stats.energy <= 8:
            self._enter_sleep(announce=True)
            return
        local_hour = datetime.now().hour
        is_night = local_hour >= config.NIGHT_START_HOUR or local_hour < config.NIGHT_END_HOUR
        if is_night and now - self.last_interaction > config.SLEEP_AFTER_IDLE_NIGHT:
            self._enter_sleep(announce=True)
            return
        if now >= self.next_idle_at:
            if _auto_walk_allowed():
                self._start_walk(now)
            else:
                self.next_idle_at = now + 3.0
            return
        if now >= self.next_chat_at and not self.bubble_text:
            self._maybe_chat(now)
        if now >= self.next_need_at:
            self._maybe_need(now)
        if self.mode == "sad" and self.state.stats.mood >= config.LOW_STAT:
            self.mode = "idle"

    def _start_walk(self, now: float) -> None:
        margin = int(20 * self.scale)
        low = self.work_area.left + margin
        high = max(low + 40, self.work_area.right - self.W - margin)
        if self.pickups:
            pet_center = self.x + self.W / 2
            pickup = min(self.pickups, key=lambda item: abs(item.center_x - pet_center))
            target = geometry.clamp(
                pickup.center_x - self.W / 2,
                float(self.work_area.left),
                float(self.work_area.right - self.W),
            )
            self.walk_target_x = target
            self.facing = 1 if target > self.x else -1
            self._set_mode("walk")
            self.next_idle_at = now + 8.0
            return
        target = random.uniform(low, high)
        if abs(target - self.x) < 30:
            target = high if self.x < (low + high) / 2 else low
        self.walk_target_x = target
        self.facing = 1 if target > self.x else -1
        self._set_mode("walk")
        self.next_idle_at = now + 8.0

    def _finish_action(self, now: float) -> None:
        self.mode = "idle"
        self.mode_t = 0.0
        self.mode_duration = 0.0
        self.next_idle_at = now + self._idle_delay()
        if not self._falling:
            self.y = geometry.floor_y(self.work_area, self.H)

    def _step_fall(self, dt: float) -> None:
        self.x, self.y, self.vx, self.vy, settled = geometry.physics_step(
            self.x,
            self.y,
            self.vx,
            self.vy,
            self.W,
            self.H,
            self.work_area,
            dt,
        )
        if settled:
            self._falling = False
            self.vx = 0.0
            self.vy = 0.0
            self._land()

    def _land(self) -> None:
        self.mode = "land"
        self.mode_t = 0.0
        self.mode_duration = 0.24
        self._spawn_dust(7)
        if random.random() < 0.22:
            self._say_choice("land", seconds=2.0)
        self._save()

    def _enter_sleep(self, announce: bool = True) -> None:
        if self._dragging or self._falling:
            return
        self.state.sleep()
        self._set_mode("sleep")
        self.y = geometry.floor_y(self.work_area, self.H)
        if announce:
            self._say_choice("sleep", seconds=3.0)
        self._save()

    def _wake(self) -> None:
        self.state.wake()
        self._set_mode("wake", 1.0)
        self.y = geometry.floor_y(self.work_area, self.H)
        self._say_choice("wake", seconds=3.0)
        self._save()

    def _maybe_chat(self, now: float) -> None:
        if self.state.stats.hunger < config.LOW_STAT:
            key = "hungry"
        elif self.state.stats.energy < config.LOW_STAT:
            key = "tired"
        elif self.state.stats.mood < config.LOW_STAT:
            key = "sad"
        else:
            key = "idle"
        self._say_choice(key)
        self.next_chat_at = now + random.uniform(config.CHAT_MIN, config.CHAT_MAX)

    def _maybe_need(self, now: float) -> None:
        if self.bubble_text:
            self.next_need_at = now + 30.0
            return
        if self.state.stats.hunger < config.LOW_STAT:
            self._say_choice("hungry", seconds=3.5)
        elif self.state.stats.energy < config.LOW_STAT:
            self._say_choice("tired", seconds=3.5)
        elif self.state.stats.mood < config.LOW_STAT:
            self._say_choice("sad", seconds=3.5)
        self.next_need_at = now + 45.0

    # ------------------------------------------------------------------ 互动
    def _on_press(self, event: tk.Event) -> None:
        if self._closing:
            return
        now = time.monotonic()
        self._pressed = True
        self._dragging = False
        self._press_start = (event.x_root, event.y_root, now)
        self._drag_offset = (event.x_root - self.x, event.y_root - self.y)
        self._drag_samples = [(now, self.x, self.y)]
        self.last_interaction = now
        self._force_interactive()
        if self.mode == "walk":
            self.mode = "idle"
            self.mode_t = 0.0
            self.next_idle_at = now + 6.0

    def _on_motion(self, event: tk.Event) -> None:
        if not self._pressed or self._closing:
            return
        now = time.monotonic()
        dx = event.x_root - self._press_start[0]
        dy = event.y_root - self._press_start[1]
        if not self._dragging and math.hypot(dx, dy) >= 5.0:
            self._dragging = True
            self._falling = False
            self.state.wake()
            self._set_mode("drag")
            self._say_choice("drop", seconds=2.0)
        if not self._dragging:
            return
        nx = event.x_root - self._drag_offset[0]
        ny = event.y_root - self._drag_offset[1]
        self._move_to(nx, ny)
        self._drag_samples.append((now, self.x, self.y))
        if len(self._drag_samples) > 24:
            self._drag_samples.pop(0)

    def _on_release(self, event: tk.Event) -> None:
        if self._closing:
            return
        was_dragging = self._dragging
        self._pressed = False
        self._dragging = False
        if was_dragging:
            now = time.monotonic()
            self.vx, self.vy = geometry.velocity_from_samples(self._drag_samples, now)
            self._falling = True
            self._set_mode("fall")
            self.state.wake()
            self.last_interaction = now
            self._drag_samples.clear()
            return
        now = time.monotonic()
        double = (now - self._last_click_time) < 0.38
        self._last_click_time = now
        self._on_pet(double)

    def _on_right_click(self, event: tk.Event) -> None:
        if self._closing:
            return
        self.last_interaction = time.monotonic()
        self._menu_open = True
        if self.mode == "walk":
            self.mode = "idle"
            self.mode_t = 0.0
        self._force_interactive()
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                self.menu.grab_release()
            except tk.TclError:
                pass
        if not self._closing:
            try:
                self.root.after(80, self._watch_menu)
            except tk.TclError:
                pass

    def _watch_menu(self) -> None:
        if self._closing:
            return
        try:
            mapped = bool(self.menu.winfo_ismapped())
        except tk.TclError:
            mapped = False
        if not mapped:
            self._menu_open = False
            self._last_tick = time.monotonic()
        else:
            self.root.after(100, self._watch_menu)

    def _on_pet(self, double: bool = False) -> None:
        if self.state.sleeping or self.mode == "sleep":
            self._wake()
            return
        if self._falling or self._dragging:
            return
        self.state.pet()
        if double:
            self.state.stats.mood = min(100.0, self.state.stats.mood + 2.0)
        self._set_mode("happy", 1.0)
        self._spawn_hearts(8 if double else 5)
        self._say_choice("pet_double" if double else "pet", seconds=2.5)
        self.last_interaction = time.monotonic()
        # v1.12.0：摸摸也算一次接触，关系值 +2
        self._bond_add(2)
        self._save()

    # ------------------------------------------------------------------ 菜单动作
    def _menu_pet(self) -> None:
        self._on_pet(False)

    def _menu_feed(self) -> None:
        if self._falling or self._dragging:
            return
        self.state.feed()
        self._set_mode("eat", 1.8)
        self._spawn_feed_particles(4)
        self._say_choice("feed", seconds=2.5)
        self.last_interaction = time.monotonic()
        # v1.12.0：喂食最能拉近关系，+3
        self._bond_add(3)
        self._save()

    def _menu_play(self) -> None:
        if self._falling or self._dragging:
            return
        self.state.play()
        self._set_mode("play", 2.6)
        self._spawn_play_particles()
        self._say_choice("play", seconds=2.5)
        self.last_interaction = time.monotonic()
        # v1.12.0：一起玩也拉近关系，+2
        self._bond_add(2)
        self._save()

    def _menu_fire(self) -> None:
        self._fire()

    def _fire(self) -> None:
        if not config.HAS_CANNON:
            return
        if self._falling or self._dragging or self._closing:
            return
        if len(self.shells) >= 3:
            return
        if self.state.sleeping or self.mode == "sleep":
            self._wake()
        # 面向屏幕开阔的一侧开火，保证炮弹不会一出膛就飞出屏幕
        area_center = (self.work_area.left + self.work_area.right) / 2
        self.facing = -1 if (self.x + self.W / 2) > area_center else 1
        self._set_mode("fire", 0.9)
        self._say_choice("fire", seconds=2.0)
        self._spawn_shell()
        self._spawn_smoke(5)
        self.last_interaction = time.monotonic()
        self._save()

    def _menu_sleep(self) -> None:
        if self.state.sleeping or self.mode == "sleep":
            self._wake()
        else:
            self._enter_sleep(announce=True)

    def _menu_say(self) -> None:
        self._say_choice("idle", seconds=3.5)

    def _menu_status(self) -> None:
        self._say(self.state.status_text(), seconds=6.0, kind="status")

    def _reset_position(self) -> None:
        x, _ = geometry.default_position(self.work_area, self.W, self.H)
        self._move_to(x, geometry.floor_y(self.work_area, self.H))
        self._say_choice("home", seconds=2.5)
        self._save()

    def _toggle_autostart(self) -> None:
        enabled = bool(self.autostart_var.get())
        ok = win32.set_autostart(enabled, self.script_path)
        if not ok:
            self.autostart_var.set(not enabled)
            self._say_choice("autostart_fail", seconds=3.0)
            return
        self._say_choice("autostart_ok" if enabled else "autostart_off", seconds=3.0)

    def _about(self) -> None:
        messagebox.showinfo(
            config.APP_NAME,
            (
                f"{config.APP_NAME}  v{config.VERSION}\n\n"
                + config.ABOUT_BODY
                + f"\n\n存档：{self.state.path}\n"
                f"日志：{config.log_candidates()[0]}"
            ),
            parent=self.root,
        )

    def set_scale(self, label: str) -> None:
        base = config.SCALE_LABELS.get(label)
        if base is None or abs(base - self.base_scale) < 1e-6:
            return
        center = self.x + self.W / 2
        was_on_floor = abs(self.y - geometry.floor_y(self.work_area, self.H)) < 2
        self.base_scale = base
        self.state.scale = base
        self.scale = self._effective_scale(base)
        self.render_scale = self._render_scale(base)
        self.W, self.H = self._window_size(self.scale)
        self.renderer.clear()
        self._photo_cache.clear()
        self._last_photo_key = None
        self._last_geom = None
        self.x = geometry.clamp(
            center - self.W / 2,
            float(self.work_area.left),
            float(self.work_area.right - self.W),
        )
        if was_on_floor:
            self.y = geometry.floor_y(self.work_area, self.H)
        else:
            self.y = geometry.clamp(
                self.y,
                float(self.work_area.top),
                float(self.work_area.bottom - self.H),
            )
        self.size_var.set(label)
        self._render()
        self._update_geometry()
        self._force_geometry()
        self._save()

    def quit(self) -> None:
        if self._closing:
            return
        self._closing = True
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._destroy_pickups()
        for shell in self.shells:
            shell.destroy()
        self.shells.clear()
        for burst in self.bursts:
            burst.destroy()
        self.bursts.clear()
        try:
            self._save(force=True)
        except Exception:
            log.exception("退出保存失败")
        # v1.12.0：退出时把自己从在场名单里摘掉，
        # 免得别的伙伴还以为你在这儿（在场记录有 TTL 兜底，
        # 但主动摘掉更准）。
        self._bond_leave()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ 渲染
    def _build_pose(self) -> sprites.Pose:
        mode = self.mode
        t = self.mode_t
        bob = 0.0
        squash = 0.0
        leg = 0.0
        tail = 0.0
        arm = 0.0
        gun = 0.0
        recoil = 0.0
        mouth = "smile"
        eyes = "normal"
        action_t = 0.0

        if config.BASE_SKIN == "dahu":
            # ---------------- 大虎：炮管 / 后坐 / 履带 ----------------
            if mode == "idle":
                bob = math.sin(t * 2.2) * 1.2
                tail = round(math.sin(t * 1.6) * 0.6 / 0.3) * 0.3
                if self.state.stats.hunger < config.LOW_STAT or self.state.stats.mood < config.LOW_STAT:
                    eyes = "sad"
                    mouth = "frown"
                elif self.state.stats.energy < config.LOW_STAT:
                    eyes = "sleep"
                    mouth = "smile"
            elif mode == "walk":
                phase = int((t * 7.0 / math.tau) * 6) % 6
                leg = math.sin(phase * math.tau / 6)
                bob = abs(leg) * 2.0
                tail = 0.4
                gun = 0.1
            elif mode == "drag":
                eyes = "wide"
                mouth = "o"
                gun = -0.6
                tail = 0.9
            elif mode == "fall":
                eyes = "wide"
                mouth = "o"
                gun = -0.8
                tail = 0.6
            elif mode == "land":
                squash = max(0.0, 1.0 - t / 0.26) * 0.18
                eyes = "happy"
                mouth = "smile"
            elif mode == "happy":
                bob = abs(math.sin(t * 9.0)) * 4.0
                eyes = "happy"
                mouth = "open"
                tail = math.sin(t * 8.0) * 0.8
                gun = 0.2
            elif mode == "eat":
                bob = abs(math.sin(t * 7.0)) * 1.2
                eyes = "happy"
                mouth = "chew" if int(t * 8) % 2 else "open"
                action_t = t
                tail = math.sin(t * 5.0) * 0.5
            elif mode == "play":
                bob = abs(math.sin(t * 8.0)) * 4.0
                eyes = "happy"
                mouth = "open"
                leg = math.sin(t * 9.0) * 0.8
                tail = math.sin(t * 9.0) * 0.9
                gun = 0.3
            elif mode == "wake":
                bob = abs(math.sin(t * 7.0)) * 3.0
                eyes = "happy"
                mouth = "smile"
                gun = 0.2
            elif mode == "fire":
                action_t = t
                recoil = max(0.0, 1.0 - t / 0.18)
                eyes = "wide" if t < 0.3 else "happy"
                mouth = "open"
                gun = 0.2
                leg = 0.2
                bob = abs(math.sin(t * 30.0)) * 1.5
                tail = 0.6
            elif mode == "sleep":
                eyes = "sleep"
                mouth = "smile"
                squash = 0.06
                bob = 0.0
                tail = 0.0
                gun = -0.4
            elif mode == "sad":
                eyes = "sad"
                mouth = "frown"
        elif config.BASE_SKIN == "xiaomao":
            # ---------------- 小耄：照片贴图，靠姿态/粒子表达情绪 ----------------
            if mode == "idle":
                bob = math.sin(t * 2.2) * 1.5
                squash = (math.sin(t * 1.6) + 1.0) * 0.012
                if self.state.stats.hunger < config.LOW_STAT or self.state.stats.mood < config.LOW_STAT:
                    eyes = "sad"
                    mouth = "frown"
                elif self.state.stats.energy < config.LOW_STAT:
                    eyes = "sleep"
                    mouth = "smile"
            elif mode == "walk":
                phase = int((t * 7.0 / math.tau) * 6) % 6
                leg = math.sin(phase * math.tau / 6)
                bob = abs(leg) * 2.0
            elif mode == "drag":
                eyes = "wide"
                mouth = "o"
                squash = 0.02
            elif mode == "fall":
                eyes = "wide"
                mouth = "o"
            elif mode == "land":
                squash = max(0.0, 1.0 - t / 0.26) * 0.18
                eyes = "happy"
                mouth = "smile"
            elif mode == "happy":
                bob = abs(math.sin(t * 9.0)) * 6.0
                eyes = "happy"
                mouth = "open"
            elif mode == "eat":
                bob = abs(math.sin(t * 7.0)) * 1.5
                eyes = "happy"
                mouth = "chew" if int(t * 8) % 2 else "open"
                action_t = t
            elif mode == "play":
                bob = abs(math.sin(t * 8.0)) * 7.0
                eyes = "happy"
                mouth = "open"
            elif mode == "wake":
                bob = abs(math.sin(t * 7.0)) * 3.0
                eyes = "happy"
                mouth = "smile"
            elif mode == "sleep":
                eyes = "sleep"
                mouth = "smile"
                squash = 0.06
                bob = 0.0
            elif mode == "sad":
                eyes = "sad"
                mouth = "frown"
        else:
            # ---------------- 小绿：小短手 / 瞳孔 / 尾巴 ----------------
            if mode == "idle":
                bob = math.sin(t * 2.4) * 1.5
                tail = round(math.sin(t * 1.6) * 0.7 / 0.3) * 0.3
                if self.state.stats.hunger < config.LOW_STAT or self.state.stats.mood < config.LOW_STAT:
                    eyes = "sad"
                    mouth = "frown"
                elif self.state.stats.energy < config.LOW_STAT:
                    eyes = "sleep"
                    mouth = "smile"
            elif mode == "walk":
                phase = int((t * 7.0 / math.tau) * 6) % 6
                leg = math.sin(phase * math.tau / 6)
                bob = abs(leg) * 2.0
                tail = 0.4
            elif mode == "drag":
                eyes = "wide"
                mouth = "o"
                arm = 1.0
                tail = 0.9
            elif mode == "fall":
                eyes = "wide"
                mouth = "o"
                arm = 0.6
                tail = 0.6
            elif mode == "land":
                squash = max(0.0, 1.0 - t / 0.26) * 0.18
                eyes = "happy"
                mouth = "smile"
            elif mode == "happy":
                bob = abs(math.sin(t * 9.0)) * 6.0
                eyes = "happy"
                mouth = "open"
                arm = 0.3
                tail = math.sin(t * 8.0) * 0.8
            elif mode == "eat":
                bob = abs(math.sin(t * 7.0)) * 1.5
                eyes = "happy"
                mouth = "chew" if int(t * 8) % 2 else "open"
                action_t = t
                tail = math.sin(t * 5.0) * 0.5
            elif mode == "play":
                bob = abs(math.sin(t * 8.0)) * 7.0
                eyes = "happy"
                mouth = "open"
                arm = 0.8
                tail = math.sin(t * 9.0) * 0.9
            elif mode == "wake":
                bob = abs(math.sin(t * 7.0)) * 3.0
                eyes = "happy"
                mouth = "smile"
                arm = 0.5
            elif mode == "sleep":
                eyes = "sleep"
                mouth = "smile"
                squash = 0.08
                bob = 0.0
                tail = 0.0
            elif mode == "sad":
                eyes = "sad"
                mouth = "frown"

        particles = tuple(
            sprites.Particle(
                p["kind"],
                float(p["x"]),
                float(p["y"]),
                float(p["size"]) * max(0.35, 1.0 - p["age"] / p["life"] * 0.55),
            )
            for p in self.particles
        )
        return sprites.Pose(
            state=mode,
            t=t,
            facing=self.facing,
            bob=bob,
            squash=squash,
            blink=self.blink,
            eyes=eyes,
            mouth=mouth,
            leg=leg,
            tail=tail,
            arm=arm,
            pupil_x=self.pupil_x,
            pupil_y=self.pupil_y,
            gun=gun,
            recoil=recoil,
            action_t=action_t,
            particles=particles,
        )

    def _render(self) -> None:
        if self._closing:
            return
        try:
            pose = self._build_pose()
            bubble = (
                sprites.Bubble(self.bubble_text, self.bubble_kind)
                if self.bubble_text
                else None
            )
            key = (
                round(self.render_scale, 4),
                self.W,
                self.H,
                sprites.pose_key(pose),
                bubble.text if bubble else "",
                bubble.kind if bubble else "",
                self.opaque,
            )
            entry = self._photo_cache.get(key)
            if entry is None:
                rgba = self.renderer.render(pose, bubble, self.render_scale)
                if rgba.size != (self.W, self.H):
                    rgba = rgba.resize((self.W, self.H), Image.Resampling.BILINEAR)
                display = sprites.to_display(rgba, self.opaque)
                entry = (
                    ImageTk.PhotoImage(display),
                    sprites.alpha_bytes(rgba),
                    rgba.size,
                )
                self._photo_cache[key] = entry
                while len(self._photo_cache) > 96:
                    self._photo_cache.popitem(last=False)
            else:
                self._photo_cache.move_to_end(key)

            self.photo, self.current_alpha, self.alpha_size = entry
            if key != self._last_photo_key:
                self.label.configure(image=self.photo)
                self._last_photo_key = key
            self._update_geometry()
        except Exception:
            log.exception("渲染失败")

    # ------------------------------------------------------ v1.12.0 伙伴之间的关系
    #
    # Windows 版的每只伙伴是独立进程，跨进程没法直接调对方的方法，
    # 所以关系状态放在共享文件里（bond.py），
    # 每个伙伴定期写心跳、在场名单互相可见。

    def _bond_add(self, delta: int) -> None:
        """关系值增长（互动累积）。"""
        try:
            bond.add_bond(config.PARTNERS_DATA_ROOT, config.SKIN, int(delta))
        except Exception:
            log.debug("更新关系值失败", exc_info=True)

    def _bond_tick(self, now: float) -> None:
        """心跳 + 偶尔跟别的伙伴搭话。

        分成两件事，是有意的：

        - **心跳**每 5 秒一次 —— 在场名单要尽快反映「谁来了 / 谁走了」，
          慢了就显得迟钝。
        - **搭话**按 60~180 秒的随机节奏 —— 太密会吵。
          这是「伙伴之间自己说话」，不是对主人说话，
          所以只在**确实有别的伙伴在场**时才发生。
        """
        # ---- 心跳：登记在场，顺便清掉过期的 ----
        if now >= self._next_heartbeat:
            self._next_heartbeat = now + bond.HEARTBEAT_INTERVAL
            try:
                bond.heartbeat(
                    config.PARTNERS_DATA_ROOT, config.SKIN,
                    bond.skin_name(config.SKIN))
            except Exception:
                log.debug("写入心跳失败", exc_info=True)
            # 顺便看看有没有新来的伙伴 —— 有就回应一句
            self._bond_greet()

        # ---- v1.20.1：消费主团子发来的群聊回复（按我的 skin 取）----
        # 主团子有 Key，为在场伙伴按人格口吻生成回复写进 bond.json；
        # 这里取回发给自己的，用气泡显示出来。
        try:
            for _m in bond.take_chat(
                    config.PARTNERS_DATA_ROOT, config.SKIN):
                _txt = str(_m.get("text", "") or "").strip()
                if _txt:
                    self._say(_txt, seconds=5.0)
        except Exception:
            pass

        # ---- 搭话 ----
        if now < self._next_chitchat:
            return
        self._next_chitchat = now + random.uniform(
            config.PARTNER_CHITCHAT_MIN, config.PARTNER_CHITCHAT_MAX)
        try:
            others = bond.peers(config.PARTNERS_DATA_ROOT, config.SKIN)
        except Exception:
            return
        if not others:
            return
        other = random.choice(others)
        my_name = bond.skin_name(config.SKIN)
        other_name = bond.skin_name(other.get("skin", ""), other.get("name", ""))
        # 七成说搭话的话，三成说关系的话（关系深了才说得出来）
        if random.random() < 0.7:
            line = bond.chitchat_line(my_name, other_name)
        else:
            line = bond.bond_line(bond.get_bond(config.PARTNERS_DATA_ROOT, config.SKIN))
        if line:
            self._say(line, seconds=3.5)

    def _bond_greet(self) -> None:
        """跟别的伙伴打招呼（启动时 + 有新来的时候）。

        分两个方向，跟 macOS 版一致：

        - **我先到，对方后到** → 我说一句「哇，小虎也来啦～」
        - **对方先到，我后到** → 我说一句「你们好呀，我是小绿」

        为什么两边都要说：先到的那个可能正忙着（主人刚跟它互动），
        所以新来的也主动打个招呼，保证「至少有一方开口」。
        """
        my_name = bond.skin_name(config.SKIN)
        try:
            # 我进场时已经在这儿的人 —— 我先问好
            if self._pending_greet:
                others = self._pending_greet[:2]
                self._pending_greet = []
                for other in others:
                    other_name = bond.skin_name(other.get("skin", ""),
                                                other.get("name", ""))
                    self._say(bond.safe_format(
                        random.choice(bond.WELCOME_SELF_LINES),
                        self=my_name), seconds=3.0)

            # 我在这儿之后才来的人 —— 我回应
            for other in bond.newcomers(config.PARTNERS_DATA_ROOT,
                                        config.SKIN):
                key = other.get("skin", "")
                if not key or key in self._greeted:
                    continue
                self._greeted.add(key)
                other_name = bond.skin_name(key, other.get("name", ""))
                self._say(bond.safe_format(
                    random.choice(bond.WELCOME_OTHERS_LINES),
                    other=other_name), seconds=3.0)
        except Exception:
            log.debug("打招呼失败", exc_info=True)

    def _bond_leave(self) -> None:
        """退出时把自己从在场名单里摘掉。"""
        try:
            bond.leave(config.PARTNERS_DATA_ROOT, config.SKIN)
        except Exception:
            log.debug("清理在场记录失败", exc_info=True)

    # ------------------------------------------------------------------ 气泡与粒子
    def _say(self, text: str, seconds: float = config.BUBBLE_SECONDS, kind: str = "speech") -> None:
        if not text:
            return
        self.bubble_text = text
        self.bubble_kind = kind
        self.bubble_until = time.monotonic() + seconds

    def _say_choice(self, key: str, seconds: float = config.BUBBLE_SECONDS) -> None:
        lines = config.LINES.get(key) or config.LINES["idle"]
        self._say(random.choice(lines), seconds)

    def _update_bubble(self, now: float) -> None:
        if self.bubble_text and now >= self.bubble_until:
            self.bubble_text = ""
            self.bubble_kind = "speech"

    def _greeting_key(self) -> str:
        hour = datetime.now().hour
        if 5 <= hour < 11:
            return "greet_morning"
        if 11 <= hour < 17:
            return "greet_noon"
        if 17 <= hour < 22:
            return "greet_evening"
        return "greet_night"

    def _spawn_hearts(self, count: int) -> None:
        hx = config.HEARTS["x"]
        hdx = config.HEARTS["dx"]
        hy = config.HEARTS["y"]
        hdy = config.HEARTS["dy"]
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "heart",
                    "x": hx + random.uniform(-hdx, hdx),
                    "y": hy + random.uniform(-hdy, hdy),
                    "vx": random.uniform(-16, 16),
                    "vy": random.uniform(-42, -22),
                    "age": 0.0,
                    "life": random.uniform(1.0, 1.5),
                    "size": random.uniform(0.8, 1.2),
                    "gravity": 0.0,
                }
            )

    def _spawn_stars(self, count: int) -> None:
        sx0, sx1 = config.STARS["x0"], config.STARS["x1"]
        sy0, sy1 = config.STARS["y0"], config.STARS["y1"]
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "star",
                    "x": random.uniform(sx0, sx1),
                    "y": random.uniform(sy0, sy1),
                    "vx": random.uniform(-30, 30),
                    "vy": random.uniform(-30, -12),
                    "age": 0.0,
                    "life": random.uniform(0.7, 1.1),
                    "size": random.uniform(0.7, 1.1),
                    "gravity": 30.0,
                }
            )

    def _spawn_feed_particles(self, count: int) -> None:
        """喂食粒子：小绿=小叶子，大虎=能量块，小耄=小鱼干。"""
        if config.BASE_SKIN == "dahu":
            self._spawn_energy(count)
        elif config.BASE_SKIN == "xiaomao":
            self._spawn_fish(count)
        else:
            self._spawn_leaves(count)

    def _spawn_play_particles(self) -> None:
        """玩耍粒子：小绿=6 颗星星，大虎=5 颗星星 + 3 块能量，小耄=6 颗星星。"""
        if config.BASE_SKIN == "dahu":
            self._spawn_stars(5)
            self._spawn_energy(3)
        else:
            self._spawn_stars(6)

    def _spawn_fish(self, count: int) -> None:
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "fish",
                    "x": config.BASE_W * 0.5 + random.uniform(-16, 16),
                    "y": config.BASE_H * 0.62 + random.uniform(-8, 8),
                    "vx": random.uniform(-24, 24),
                    "vy": random.uniform(-22, -6),
                    "age": 0.0,
                    "life": random.uniform(0.6, 1.0),
                    "size": random.uniform(0.6, 1.0),
                    "gravity": 30.0,
                }
            )

    def _spawn_leaves(self, count: int) -> None:
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "leaf",
                    "x": 120 + random.uniform(-10, 10),
                    "y": 190 + random.uniform(-10, 5),
                    "vx": random.uniform(-20, 20),
                    "vy": random.uniform(-18, -4),
                    "age": 0.0,
                    "life": random.uniform(0.6, 1.0),
                    "size": random.uniform(0.5, 0.9),
                    "gravity": 40.0,
                }
            )

    def _spawn_energy(self, count: int) -> None:
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "energy",
                    "x": 150 + random.uniform(-20, 20),
                    "y": 210 + random.uniform(-12, 10),
                    "vx": random.uniform(-22, 22),
                    "vy": random.uniform(-26, -8),
                    "age": 0.0,
                    "life": random.uniform(0.5, 0.9),
                    "size": random.uniform(0.6, 1.0),
                    "gravity": 10.0,
                }
            )

    def _spawn_smoke(self, count: int) -> None:
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "smoke",
                    "x": 232 + random.uniform(-8, 8),
                    "y": 152 + random.uniform(-6, 6),
                    "vx": random.uniform(20, 70),
                    "vy": random.uniform(-26, -2),
                    "age": 0.0,
                    "life": random.uniform(0.45, 0.8),
                    "size": random.uniform(0.7, 1.3),
                    "gravity": -12.0,
                }
            )

    def _spawn_dust(self, count: int) -> None:
        dx0, dx1 = config.DUST["x0"], config.DUST["x1"]
        dy = config.DUST["y"]
        for _ in range(count):
            self.particles.append(
                {
                    "kind": "dust",
                    "x": random.uniform(dx0, dx1),
                    "y": dy,
                    "vx": random.uniform(-40, 40),
                    "vy": random.uniform(-28, -8),
                    "age": 0.0,
                    "life": random.uniform(0.4, 0.7),
                    "size": random.uniform(0.6, 1.2),
                    "gravity": 20.0,
                }
            )

    def _update_particles(self, dt: float) -> None:
        alive: list[dict] = []
        for p in self.particles:
            p["age"] += dt
            if p["age"] >= p["life"]:
                continue
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vy"] += p.get("gravity", 0.0) * dt
            alive.append(p)
        self.particles = alive

    # ------------------------------------------------------------------ 保存
    def _maybe_save(self, now: float) -> None:
        if self.demo:
            return
        if now - self._last_save >= 60.0:
            self._save()

    def _save(self, force: bool = False) -> None:
        if self.demo:
            return
        if not self._dragging and not self._falling:
            self.state.window_x = int(round(self.x))
            self.state.window_y = int(round(self.y))
        self.state.scale = self.base_scale
        self.state.sleeping = self.mode == "sleep"
        path = self.state.save()
        if path is None and force:
            log.error("存档保存失败")
        self._last_save = time.monotonic()

    # ------------------------------------------------------------------ 点击穿透
    def _force_interactive(self) -> None:
        if self.opaque or not self.hwnd or not self._click_through:
            return
        win32.set_click_through(self.hwnd, False)
        self._click_through = False

    def _update_click_through(self) -> None:
        if self.opaque or not self.hwnd or self.current_alpha is None:
            return
        if self._pressed or self._dragging or self._menu_open:
            target = False
        else:
            cx, cy = win32.get_cursor_pos()
            lx = int(cx - self.x)
            ly = int(cy - self.y)
            width, height = self.alpha_size
            target = not sprites.is_opaque_alpha(
                self.current_alpha, width, height, lx, ly, 40
            )
        if target != self._click_through:
            win32.set_click_through(self.hwnd, target)
            self._click_through = target

    # ------------------------------------------------------------------ 演示
    def _demo_behavior(self, now: float, dt: float) -> None:
        sequence = config.DEMO["sequence"]
        labels = config.DEMO["labels"]
        self._demo_timer += dt
        self.mode_t += dt
        if self._demo_timer >= 2.4:
            self._demo_timer = 0.0
            self._demo_index = (self._demo_index + 1) % len(sequence)
            self.mode = sequence[self._demo_index]
            self.mode_t = 0.0
            text, effect = labels[self.mode]
            self.bubble_text = text or ""
            self.bubble_kind = "speech"
            self.bubble_until = now + 2.3
            if effect == "hearts":
                self._spawn_hearts(6)
            elif effect == "energy":
                self._spawn_energy(4)
            elif effect == "leaves":
                self._spawn_leaves(4)
            elif effect == "fish":
                self._spawn_fish(4)
            elif effect == "stars":
                self._spawn_stars(6)
            elif effect == "dust":
                self._spawn_dust(6)
            elif effect == "fire":
                self._spawn_shell()
                self._spawn_smoke(5)
            if self.mode == "walk":
                self._start_walk(now)
                self.mode = "walk"
                self.mode_t = 0.0
            if self.mode == "drag":
                self.facing = 1
            if self.mode == "fall":
                self.y = geometry.floor_y(self.work_area, self.H) - 80
                self._falling = False
        if self.mode == "walk":
            speed = config.WALK_SPEED * self.scale
            dx = self.walk_target_x - self.x
            if abs(dx) > 2:
                self.facing = 1 if dx > 0 else -1
                self.x += math.copysign(min(abs(dx), speed * dt), dx)
                self.y = geometry.floor_y(self.work_area, self.H)
            else:
                self.walk_target_x = (
                    self.work_area.left + 40
                    if self.x > (self.work_area.left + self.work_area.right) / 2
                    else self.work_area.right - self.W - 40
                )
        elif self.mode == "land":
            self.y = geometry.floor_y(self.work_area, self.H)
        elif self.mode == "fall":
            self.y = geometry.floor_y(self.work_area, self.H) - 40
        elif self.mode == "drag":
            self.y = geometry.floor_y(self.work_area, self.H) - 30
        else:
            self.y = geometry.floor_y(self.work_area, self.H)
