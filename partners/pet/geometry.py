"""屏幕工作区、窗口夹取和抛掷物理。

全部是纯函数/纯数据，方便单元测试，不依赖 tkinter。
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def contains(self, x: float, y: float) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def as_tuple(self) -> tuple[int, int, int, int]:
        return self.left, self.top, self.right, self.bottom


def clamp(value: float, low: float, high: float) -> float:
    if high < low:
        high = low
    return max(low, min(high, value))


def clamp_window(
    x: float,
    y: float,
    width: int,
    height: int,
    area: Rect,
    margin: int = 0,
) -> tuple[float, float]:
    """把窗口左上角夹取到工作区内，允许 margin 像素贴边余量。"""
    min_x = area.left - min(margin, max(0, width - 1))
    max_x = area.right - width + min(margin, max(0, width - 1))
    min_y = area.top
    max_y = area.bottom - height
    return clamp(x, min_x, max_x), clamp(y, min_y, max_y)


def floor_y(area: Rect, height: int) -> float:
    return float(area.bottom - height)


def default_position(area: Rect, width: int, height: int, margin: int = 28) -> tuple[int, int]:
    x = area.right - width - margin
    y = area.bottom - height
    x, y = clamp_window(x, y, width, height, area)
    return int(round(x)), int(round(y))


def physics_step(
    x: float,
    y: float,
    vx: float,
    vy: float,
    width: int,
    height: int,
    area: Rect,
    dt: float,
    gravity: float = config.GRAVITY,
    bounce: float = config.BOUNCE,
    wall_bounce: float = config.WALL_BOUNCE,
) -> tuple[float, float, float, float, bool]:
    """推进一帧抛掷物理。

    返回 (x, y, vx, vy, settled)。settled 表示这一帧已经落到地面且竖直速度
    足够小，可以进入落地/待机状态。
    """
    if dt <= 0:
        return x, y, vx, vy, False
    dt = min(dt, 0.1)

    vy += gravity * dt
    x += vx * dt
    y += vy * dt

    # 左右墙
    if x < area.left:
        x = area.left
        vx = abs(vx) * wall_bounce
    elif x + width > area.right:
        x = area.right - width
        vx = -abs(vx) * wall_bounce

    # 天花板
    if y < area.top:
        y = area.top
        vy = abs(vy) * bounce

    settled = False
    floor = area.bottom - height
    if y >= floor:
        y = floor
        if vy > 0:
            vy = -vy * bounce
        if abs(vy) < 45:
            vy = 0.0
            settled = True
        # 地面摩擦
        vx *= max(0.0, 1.0 - 4.0 * dt)
        if abs(vx) < 4:
            vx = 0.0

    x, y = clamp_window(x, y, width, height, area)
    return x, y, vx, vy, settled


def velocity_from_samples(
    samples: list[tuple[float, float, float]],
    now: float,
    window: float = 0.12,
    max_speed: float = config.MAX_THROW_SPEED,
) -> tuple[float, float]:
    """用最近一小段鼠标轨迹估算抛掷速度。"""
    recent = [s for s in samples if now - s[0] <= window]
    if len(recent) < 2:
        return 0.0, 0.0
    first = recent[0]
    last = recent[-1]
    dt = max(0.016, last[0] - first[0])
    vx = (last[1] - first[1]) / dt
    vy = (last[2] - first[2]) / dt
    speed = (vx * vx + vy * vy) ** 0.5
    if speed > max_speed:
        scale = max_speed / speed
        vx *= scale
        vy *= scale
    return vx, vy
