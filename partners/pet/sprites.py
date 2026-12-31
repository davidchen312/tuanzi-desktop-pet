"""程序化绘制伙伴造型：小绿（恐龙）与大虎（坦克）双皮肤共用渲染器。

不依赖任何图片素材：每次按姿势参数在超采样画布上绘制，再缩小。
两个皮肤由 config.SKIN 分派（_draw_skin），Pose 参数是两者的并集：
小绿用 arm / pupil，大虎用 gun / recoil，互不使用的字段取默认值即可。
"""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config

SS = 1.5  # 超采样倍数
C = config.PALETTE


# ------------------------------------------------------------------ 数据
@dataclass(frozen=True)
class Particle:
    kind: str  # heart / star / dust / leaf / smoke / shell / energy
    x: float
    y: float
    size: float = 1.0


@dataclass(frozen=True)
class Pose:
    state: str = "idle"
    t: float = 0.0
    facing: int = 1
    bob: float = 0.0
    squash: float = 0.0
    blink: float = 0.0
    eyes: str = "normal"
    mouth: str = "smile"
    leg: float = 0.0
    tail: float = 0.0
    arm: float = 0.0          # 小绿：小短手
    pupil_x: float = 0.0      # 小绿：瞳孔偏移
    pupil_y: float = 0.0
    gun: float = 0.0          # 大虎：炮管俯仰
    recoil: float = 0.0       # 大虎：开炮后坐
    action_t: float = 0.0
    particles: tuple[Particle, ...] = ()


@dataclass(frozen=True)
class Bubble:
    text: str
    kind: str = "speech"


# ------------------------------------------------------------------ 画笔
class _Pen:
    """把基准坐标换算到超采样画布。"""

    def __init__(self, image: Image.Image, k: float):
        self.image = image
        self.k = k
        self.d = ImageDraw.Draw(image)

    def _p(self, value: float) -> int:
        return int(round(value * self.k))

    def _b(self, box: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        return tuple(self._p(v) for v in box)  # type: ignore[return-value]

    def _pts(self, pts: Iterable[tuple[float, float]]) -> list[tuple[int, int]]:
        return [(self._p(x), self._p(y)) for x, y in pts]

    def _w(self, width: float) -> int:
        if width <= 0:
            return 0
        return max(1, int(round(width * self.k)))

    def ellipse(self, box, fill=None, outline=None, width: float = 0):
        self.d.ellipse(self._b(box), fill=fill, outline=outline, width=self._w(width))

    def rectangle(self, box, fill=None, outline=None, width: float = 0):
        self.d.rectangle(self._b(box), fill=fill, outline=outline, width=self._w(width))

    def rounded(self, box, radius: float, fill=None, outline=None, width: float = 0):
        self.d.rounded_rectangle(
            self._b(box),
            radius=self._p(radius),
            fill=fill,
            outline=outline,
            width=self._w(width),
        )

    def polygon(self, pts, fill=None, outline=None, width: float = 0):
        self.d.polygon(
            self._pts(pts),
            fill=fill,
            outline=outline,
            width=self._w(width),
        )

    def line(self, pts, fill, width: float, joint: str = "curve"):
        self.d.line(self._pts(pts), fill=fill, width=self._w(width), joint=joint)

    def arc(self, box, start: float, end: float, fill, width: float):
        self.d.arc(self._b(box), start=start, end=end, fill=fill, width=self._w(width))

    def text(self, xy, text: str, font: ImageFont.FreeTypeFont, fill, anchor=None):
        self.d.text(
            (self._p(xy[0]), self._p(xy[1])),
            text,
            font=font,
            fill=fill,
            anchor=anchor,
        )


# ------------------------------------------------------------------ 字体
_FONT_CACHE: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def _font(base_size: float, scale: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    px = max(8, int(round(base_size * scale * SS)))
    key = (px, bold)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    path = config.FONT_BOLD if bold else config.FONT_REGULAR
    try:
        font = ImageFont.truetype(path, px)
    except OSError:
        try:
            font = ImageFont.truetype(config.FONT_FALLBACK, px)
        except OSError:
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    lines: list[str] = []
    for raw in text.split("\n"):
        if not raw:
            lines.append("")
            continue
        current = ""
        for ch in raw:
            trial = current + ch
            if current and font.getlength(trial) > max_width:
                lines.append(current)
                current = ch
            else:
                current = trial
        if current:
            lines.append(current)
    return lines or [""]


# ------------------------------------------------------------------ 图形小工具
def _heart(p: _Pen, x: float, y: float, size: float, fill, outline) -> None:
    pts = []
    for i in range(28):
        a = math.tau * i / 28
        hx = 16 * math.sin(a) ** 3
        hy = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
        pts.append((x + hx * size / 16, y - hy * size / 16))
    p.polygon(pts, fill=fill, outline=outline, width=1.4)


def _star(p: _Pen, x: float, y: float, size: float, fill, outline, points: int = 5) -> None:
    # 内半径比例：小绿 0.45 / 大虎 0.44（与原版两套代码逐一保持一致）
    ratio = 0.45 if (points == 5 and config.BASE_SKIN == "xiaolv") else 0.44
    pts = []
    for i in range(points * 2):
        a = -math.pi / 2 + math.tau * i / (points * 2)
        r = size if i % 2 == 0 else size * ratio
        pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
    p.polygon(pts, fill=fill, outline=outline, width=1.4)


def _star_polygon(cx: float, cy: float, outer: float, inner: float) -> list[tuple[float, float]]:
    pts = []
    for i in range(10):
        a = -math.pi / 2 + math.tau * i / 10
        r = outer if i % 2 == 0 else inner
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


# ------------------------------------------------------------------ 小绿图形
def _plate(p: _Pen, base_a, base_b, tip) -> None:
    """一块背板：底边不描边，看起来是从身体/尾巴上长出来的。"""
    p.polygon([base_a, tip, base_b], fill=C["spike"], outline=None)
    p.line([base_a, tip, base_b], C["outline"], 2.2)


def _leaf(p: _Pen, x: float, y: float, size: float, shade: float = 1.0) -> None:
    if size <= 0.05:
        return
    pts = [
        (x, y - 12 * size),
        (x + 13 * size, y - 4 * size),
        (x + 10 * size, y + 8 * size),
        (x - 2 * size, y + 11 * size),
        (x - 12 * size, y + 2 * size),
    ]
    p.polygon(pts, fill=C["leaf"], outline=C["leaf_dark"], width=2.0)
    p.line([(x, y - 8 * size), (x + 4 * size, y + 5 * size)], C["leaf_light"], 1.8)
    if shade < 1.0:
        p.ellipse((x - 10 * size, y - 10 * size, x - 2 * size, y - 4 * size), fill=C["leaf_light"])


def _ball(p: _Pen, x: float, y: float, r: float) -> None:
    p.ellipse((x - r, y - r, x + r, y + r), fill=C["berry"], outline=C["outline"], width=2.2)
    p.arc((x - r, y - r, x + r, y + r), 20, 160, C["berry_dark"], 2.0)
    p.arc((x - r, y - r, x + r, y + r), 200, 340, C["berry_dark"], 2.0)
    p.ellipse((x - r * 0.55, y - r * 0.65, x - r * 0.15, y - r * 0.25), fill=C["highlight"])


def _drop(p: _Pen, x: float, y: float, size: float) -> None:
    pts = [
        (x, y - size),
        (x + size * 0.8, y + size * 0.35),
        (x, y + size),
        (x - size * 0.8, y + size * 0.35),
    ]
    p.polygon(pts, fill=C["sweat"], outline=C["outline"], width=1.2)


# ------------------------------------------------------------------ 大虎图形
def _smoke(p: _Pen, x: float, y: float, size: float) -> None:
    p.ellipse((x - size, y - size * 0.8, x + size, y + size * 0.8), fill=C["smoke"])


def _shell(p: _Pen, x: float, y: float, size: float) -> None:
    p.ellipse((x - size * 0.5, y - size * 0.5, x + size * 0.5, y + size * 0.5), fill=C["flash"])
    p.line([(x, y), (x - size * 1.2, y + size * 0.5)], C["flash"], 2.0)


def _energy_cube(p: _Pen, x: float, y: float, size: float) -> None:
    pts = [(x, y - size), (x + size, y), (x, y + size), (x - size, y)]
    p.polygon(pts, fill=C["energy"], outline=C["outline"], width=2.0)
    p.line([(x, y - size * 0.7), (x, y + size * 0.7)], C["highlight"], 2.0)
    p.line([(x - size * 0.5, y), (x + size * 0.5, y)], C["energy_dark"], 1.6)


# ------------------------------------------------------------------ 小恐龙（小绿）
def _draw_dino(pose: Pose, scale: float) -> Image.Image:
    k = scale * SS
    width = max(1, int(round(config.BASE_W * k)))
    height = max(1, int(round(config.BASE_H * k)))
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    p = _Pen(image, k)

    state = pose.state
    bob = float(pose.bob)
    sq = max(0.0, min(0.22, float(pose.squash)))
    head_cy = 164 - bob + sq * 8
    body_cy = 248 - bob * 0.5 + sq * 6
    body_rx = 56 + sq * 8
    body_ry = 48 - sq * 18
    head_rx = 62 + sq * 3
    head_ry = 60 - sq * 8
    head_top = head_cy - head_ry
    head_bottom = head_cy + head_ry

    # 下落速度线
    if state in ("fall", "drag"):
        for i, xx in enumerate((40, 200, 30)):
            p.line([(xx, 150 + i * 26), (xx, 182 + i * 26)], C["dust"], 3.0)

    # 尾巴（先在身体后面）：粗一点、带弧度，像小恐龙而不是一根树枝
    sway = max(-1.0, min(1.0, pose.tail))
    cy = body_cy
    tail_pts = [
        (84, cy + 4),
        (54, cy + 0),
        (32, cy - 12 + sway * 2),
        (24, cy - 34 + sway * 9),
        (17, cy - 28 + sway * 9),
        (24, cy - 2 + sway * 3),
        (48, cy + 20),
        (82, cy + 32),
    ]
    p.polygon(tail_pts, fill=C["skin"], outline=C["outline"], width=2.6)
    # 尾巴上的三块小板刺
    _plate(p, (62, cy + 2), (48, cy - 4), (58, cy - 22))
    _plate(p, (46, cy - 6), (32, cy - 16), (42, cy - 34))
    _plate(p, (32, cy - 24), (20, cy - 32), (27, cy - 48))

    # 身体
    p.ellipse(
        (120 - body_rx, body_cy - body_ry, 120 + body_rx, body_cy + body_ry),
        fill=C["skin"],
        outline=C["outline"],
        width=2.6,
    )
    # 肚皮
    belly_top = body_cy + 8
    belly_bottom = body_cy + body_ry - 4
    p.ellipse(
        (96, belly_top, 144, belly_bottom),
        fill=C["belly"],
        outline=None,
    )
    for i in range(3):
        yy = belly_top + 14 + i * 13
        p.line([(108, yy), (132, yy)], C["belly_line"], 2.0)

    # 脚
    feet_lift = bob if state in ("happy", "play") else 0.0
    leg = max(-1.0, min(1.0, pose.leg))
    left_lift = max(0.0, leg) * 3.0
    right_lift = max(0.0, -leg) * 3.0
    for side, lift, xoff in ((-1, left_lift, -leg * 2), (1, right_lift, leg * 2)):
        fx = 120 + side * 26 + xoff
        fy = 294 - feet_lift - lift
        p.ellipse(
            (fx - 18, fy - 18, fx + 18, fy + 2),
            fill=C["skin"],
            outline=C["outline"],
            width=2.3,
        )
        for toe in (-7, 0, 7):
            p.line([(fx + toe, fy - 4), (fx + toe, fy + 1)], C["outline"], 1.3)

    # 小短手
    arm = max(0.0, min(1.0, pose.arm))
    for side in (-1, 1):
        shoulder = (120 + side * 38, body_cy - 20)
        hand = (120 + side * (52 + arm * 3), body_cy + 8 - arm * 46)
        p.line([shoulder, hand], C["outline"], 18.0)
        p.line([shoulder, hand], C["skin"], 13.0)
        p.ellipse(
            (hand[0] - 7, hand[1] - 7, hand[0] + 7, hand[1] + 7),
            fill=C["skin"],
            outline=C["outline"],
            width=2.0,
        )
        for dx in (-3, 3):
            p.line([(hand[0] + dx, hand[1] - 4), (hand[0] + dx, hand[1] + 1)], C["outline"], 1.3)

    # 头
    p.ellipse(
        (120 - head_rx, head_top, 120 + head_rx, head_bottom),
        fill=C["skin"],
        outline=C["outline"],
        width=2.6,
    )
    # 头顶高光
    p.arc(
        (120 - head_rx + 8, head_top + 8, 120 + head_rx - 8, head_top + 44),
        200,
        330,
        C["skin_dark"],
        3.0,
    )

    # 围巾（在头之后、脸之前）
    p.rounded((74, 210, 166, 224), 7, fill=C["scarf"], outline=C["outline"], width=2.2)
    p.line([(80, 216), (158, 216)], C["scarf_dark"], 2.0)
    p.ellipse((154, 210, 170, 226), fill=C["scarf"], outline=C["outline"], width=2.0)
    p.polygon(
        [(162, 222), (178, 238), (164, 240)],
        fill=C["scarf"],
        outline=C["outline"],
        width=2.0,
    )
    p.polygon(
        [(158, 224), (166, 244), (154, 240)],
        fill=C["scarf_dark"],
        outline=C["outline"],
        width=1.8,
    )

    # 口鼻部
    muzzle_top = head_cy + 12
    muzzle_bottom = head_cy + 50
    p.ellipse(
        (94, muzzle_top, 146, muzzle_bottom),
        fill=C["belly"],
        outline=C["skin_dark"],
        width=1.6,
    )
    # 鼻孔
    p.ellipse((105, head_cy + 22, 109, head_cy + 27), fill=C["nose"])
    p.ellipse((131, head_cy + 22, 135, head_cy + 27), fill=C["nose"])

    # 眼睛
    eye_y = head_cy - 10
    blink = max(0.0, min(1.0, pose.blink))
    eyes = pose.eyes
    for side in (-1, 1):
        ex = 120 + side * 22
        if eyes == "happy":
            p.arc(
                (ex - 11, eye_y - 6, ex + 11, eye_y + 12),
                190,
                350,
                C["outline"],
                3.2,
            )
            continue
        if eyes == "sleep":
            p.arc(
                (ex - 10, eye_y - 2, ex + 10, eye_y + 10),
                20,
                160,
                C["outline"],
                3.0,
            )
            continue
        if eyes == "heart":
            _heart(p, ex, eye_y + 2, 12, C["heart"], C["outline"])
            continue
        if eyes == "normal" and blink >= 0.55:
            p.arc(
                (ex - 11, eye_y - 4, ex + 11, eye_y + 10),
                200,
                340,
                C["outline"],
                2.8,
            )
            continue

        rx = 11.5 if eyes != "wide" else 13.0
        ry = 13.5 if eyes != "wide" else 15.0
        p.ellipse(
            (ex - rx, eye_y - ry, ex + rx, eye_y + ry),
            fill=C["eye_white"],
            outline=C["outline"],
            width=2.2,
        )
        iris_r = 7.5 if eyes != "wide" else 8.5
        px = ex + max(-3.0, min(3.0, pose.pupil_x))
        py = eye_y + 1 + max(-3.0, min(3.0, pose.pupil_y))
        p.ellipse(
            (px - iris_r, py - iris_r, px + iris_r, py + iris_r),
            fill=C["iris"],
            outline=C["iris_dark"],
            width=1.2,
        )
        pupil_r = 4.0 if eyes != "wide" else 3.2
        p.ellipse(
            (px - pupil_r, py - pupil_r, px + pupil_r, py + pupil_r),
            fill=C["pupil"],
        )
        p.ellipse(
            (px - pupil_r * 0.9, py - pupil_r * 1.1, px - pupil_r * 0.1, py - pupil_r * 0.2),
            fill=C["highlight"],
        )

        if eyes == "sad":
            p.line([(ex - 12, eye_y - 18), (ex + 10, eye_y - 13)], C["outline"], 2.4)
        elif eyes == "wide":
            p.line([(ex - 11, eye_y - 21), (ex + 10, eye_y - 18)], C["outline"], 2.2)

        # 眨眼：半闭时从上方盖下眼皮
        if 0.02 < blink < 0.55 and eyes == "normal":
            lid_bottom = eye_y - ry + 2 * ry * blink
            p.rectangle((ex - rx - 1, eye_y - ry - 2, ex + rx + 1, lid_bottom), fill=C["skin"])
            p.line([(ex - rx, lid_bottom), (ex + rx, lid_bottom)], C["outline"], 2.0)

    # 腮红
    p.ellipse((72, head_cy + 12, 88, head_cy + 22), fill=C["cheek"])
    p.ellipse((152, head_cy + 12, 168, head_cy + 22), fill=C["cheek"])

    # 嘴
    mouth_y = head_cy + 36
    mouth = pose.mouth
    if mouth == "open":
        p.ellipse((109, mouth_y - 4, 131, mouth_y + 14), fill=(62, 38, 34), outline=C["outline"], width=2.0)
        p.ellipse((114, mouth_y + 6, 126, mouth_y + 13), fill=C["cheek"])
    elif mouth == "o":
        p.ellipse((114, mouth_y - 2, 126, mouth_y + 10), fill=(62, 38, 34), outline=C["outline"], width=2.0)
    elif mouth == "frown":
        p.arc((107, mouth_y - 2, 133, mouth_y + 12), 190, 350, C["outline"], 2.6)
    elif mouth == "chew":
        p.arc((108, mouth_y - 4, 132, mouth_y + 10), 0, 180, C["outline"], 2.8)
        p.ellipse((116, mouth_y + 4, 124, mouth_y + 9), fill=C["cheek"])
    else:
        p.arc((108, mouth_y - 4, 132, mouth_y + 10), 0, 180, C["outline"], 2.8)
        # 小尖牙
        p.polygon(
            [(124, mouth_y + 3), (129, mouth_y + 3), (126, mouth_y + 9)],
            fill=C["highlight"],
            outline=C["outline"],
            width=1.0,
        )

    # 吃东西的小叶子
    if state == "eat":
        at = pose.action_t
        if at < 0.45:
            ly = mouth_y - 34 + (at / 0.45) * 30
            size = 1.0
        else:
            ly = mouth_y - 4
            size = max(0.0, 1.0 - max(0.0, at - 0.9) / 0.8)
        _leaf(p, 120, ly, size)

    # 玩耍的球
    if state == "play":
        bx = 190
        by = 244 - abs(math.sin(pose.t * 5.5)) * 34
        _ball(p, bx, by, 13.5)

    # 掉落的小汗滴
    if state in ("drag", "fall"):
        _drop(p, 174, head_cy - 28, 6.0)

    # Zzz
    if state == "sleep":
        _zzz(p, pose.t)

    # 粒子
    for part in pose.particles:
        if part.kind == "heart":
            _heart(p, part.x, part.y, 9 * part.size, C["heart"], C["outline"])
        elif part.kind == "star":
            _star(p, part.x, part.y, 8 * part.size, C["star"], C["outline"])
        elif part.kind == "leaf":
            _leaf(p, part.x, part.y, 0.7 * part.size)
        else:
            p.ellipse(
                (part.x - 4 * part.size, part.y - 3 * part.size, part.x + 4 * part.size, part.y + 3 * part.size),
                fill=C["dust"],
            )

    final_w = max(1, int(round(config.BASE_W * scale)))
    final_h = max(1, int(round(config.BASE_H * scale)))
    image = image.resize((final_w, final_h), Image.Resampling.LANCZOS)
    if pose.facing < 0:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return image


# ------------------------------------------------------------------ 虎式坦克（大虎）
def _draw_tail(p: _Pen, pose: Pose, hull_top: float) -> None:
    sway = max(-1.0, min(1.0, pose.tail))
    base = (62, 270)
    mid = (28, 252 + sway * 8)
    tip = (10, 214 + sway * 14)
    p.line([base, mid, tip], C["outline"], 14.0)
    p.line([base, mid, tip], C["hull"], 9.0)
    # tiger stripes on the tail
    for i in range(3):
        t = 0.25 + i * 0.22
        x = base[0] + (tip[0] - base[0]) * t
        y = base[1] + (tip[1] - base[1]) * t
        p.line([(x - 7, y - 4), (x + 1, y + 4)], C["stripe"], 3.0)
    p.ellipse((tip[0] - 6, tip[1] - 6, tip[0] + 6, tip[1] + 6), fill=C["stripe"], outline=C["outline"], width=2.0)


def _draw_track(p: _Pen, cx: float, top: float, pose: Pose) -> None:
    bottom = 296
    width = 32
    p.rounded((cx - width, top, cx + width, bottom), 12, fill=C["track"], outline=C["outline"], width=3.0)
    p.rounded((cx - width + 7, top + 8, cx + width - 7, bottom - 7), 9, fill=C["track_dark"])
    # track links
    phase = max(-1.0, min(1.0, pose.leg))
    for i in range(7):
        yy = top + 10 + i * 8
        offset = (phase * 4) % 8
        p.line([(cx - width + 4, yy + offset), (cx + width - 4, yy + offset)], C["track_light"], 1.4)
    # road wheels
    for i, offset in enumerate((-18, -6, 6, 18)):
        wx = cx + offset
        wy = 270
        p.ellipse((wx - 9, wy - 9, wx + 9, wy + 9), fill=C["track_light"], outline=C["outline"], width=2.0)
        p.ellipse((wx - 4, wy - 4, wx + 4, wy + 4), fill=C["track"], outline=C["outline"], width=1.2)
        angle = phase * math.tau + i
        for spoke in range(3):
            a = angle + spoke * math.tau / 3
            p.line(
                [(wx, wy), (wx + math.cos(a) * 7, wy + math.sin(a) * 7)],
                C["track"],
                1.3,
            )
    # idler and sprocket
    for wx in (cx - 25, cx + 25):
        p.ellipse((wx - 7, 236, wx + 7, 250), fill=C["track_light"], outline=C["outline"], width=2.0)
        p.ellipse((wx - 2.5, 240, wx + 2.5, 246), fill=C["track"], outline=None)
    # fender
    p.rounded((cx - 38, top - 7, cx + 38, top + 5), 5, fill=C["hull_light"], outline=C["outline"], width=2.2)


def _draw_wheel_marks(p: _Pen, cx: float, top: float, phase: float) -> None:
    for i in range(7):
        yy = top + 10 + i * 8
        offset = (phase * 4) % 8
        p.line([(cx - 28, yy + offset), (cx + 28, yy + offset)], C["track_light"], 1.4)


def _draw_face(p: _Pen, pose: Pose, hull_top: float) -> None:
    eye_y = hull_top + 42
    blink = max(0.0, min(1.0, pose.blink))
    eyes = pose.eyes
    for side in (-1, 1):
        ex = 150 + side * 38
        if eyes == "happy":
            p.arc((ex - 12, eye_y - 6, ex + 12, eye_y + 13), 190, 350, C["outline"], 3.2)
            continue
        if eyes == "sleep":
            p.arc((ex - 11, eye_y - 2, ex + 11, eye_y + 11), 20, 160, C["outline"], 3.0)
            continue
        if eyes == "heart":
            _heart(p, ex, eye_y + 2, 13, C["heart"], C["outline"])
            continue
        if eyes == "normal" and blink >= 0.55:
            p.arc((ex - 12, eye_y - 4, ex + 12, eye_y + 11), 200, 340, C["outline"], 2.8)
            continue
        rx = 12.5 if eyes != "wide" else 14.0
        ry = 14.0 if eyes != "wide" else 16.0
        p.ellipse((ex - rx, eye_y - ry, ex + rx, eye_y + ry), fill=C["eye_white"], outline=C["outline"], width=2.2)
        iris_r = 8.0 if eyes != "wide" else 9.0
        px = ex + max(-3.0, min(3.0, 0.0))
        py = eye_y + 1
        p.ellipse((px - iris_r, py - iris_r, px + iris_r, py + iris_r), fill=C["iris"], outline=C["iris_dark"], width=1.2)
        pupil_r = 4.2 if eyes != "wide" else 3.4
        p.ellipse((px - pupil_r, py - pupil_r, px + pupil_r, py + pupil_r), fill=C["pupil"])
        p.ellipse((px - pupil_r * 0.9, py - pupil_r * 1.1, px - pupil_r * 0.1, py - pupil_r * 0.2), fill=C["highlight"])
        if eyes == "sad":
            p.line([(ex - 13, eye_y - 19), (ex + 11, eye_y - 14)], C["outline"], 2.4)
        elif eyes == "wide":
            p.line([(ex - 12, eye_y - 22), (ex + 11, eye_y - 19)], C["outline"], 2.2)
        if 0.02 < blink < 0.55 and eyes == "normal":
            lid = eye_y - ry + 2 * ry * blink
            p.rectangle((ex - rx - 1, eye_y - ry - 2, ex + rx + 1, lid), fill=C["hull_light"])
            p.line([(ex - rx, lid), (ex + rx, lid)], C["outline"], 2.0)

    # cheek indicator lights
    p.ellipse((78, hull_top + 58, 90, hull_top + 68), fill=C["cheek"])
    p.ellipse((210, hull_top + 58, 222, hull_top + 68), fill=C["cheek"])

    mouth_y = hull_top + 66
    mouth = pose.mouth
    if mouth == "open":
        p.ellipse((132, mouth_y - 4, 168, mouth_y + 14), fill=(44, 42, 44), outline=C["outline"], width=2.0)
        p.ellipse((140, mouth_y + 6, 160, mouth_y + 13), fill=C["cheek"])
    elif mouth == "o":
        p.ellipse((141, mouth_y - 2, 159, mouth_y + 10), fill=(44, 42, 44), outline=C["outline"], width=2.0)
    elif mouth == "frown":
        p.arc((132, mouth_y - 2, 168, mouth_y + 11), 190, 350, C["outline"], 2.6)
    elif mouth == "chew":
        p.arc((134, mouth_y - 3, 166, mouth_y + 10), 0, 180, C["outline"], 2.8)
    else:
        p.arc((133, mouth_y - 3, 167, mouth_y + 10), 0, 180, C["outline"], 2.8)
        p.polygon([(154, mouth_y + 3), (159, mouth_y + 3), (157, mouth_y + 9)], fill=C["highlight"], outline=C["outline"], width=1.0)


def _draw_tank(pose: Pose, scale: float) -> Image.Image:
    k = scale * SS
    image = Image.new(
        "RGBA",
        (max(1, int(round(config.BASE_W * k))), max(1, int(round(config.BASE_H * k)))),
        (0, 0, 0, 0),
    )
    p = _Pen(image, k)
    state = pose.state
    bob = float(pose.bob)
    sq = max(0.0, min(0.2, float(pose.squash)))
    hull_dy = -bob + sq * 12
    hull_top = 204 + hull_dy
    track_top = 226 + sq * 14

    # tail and exhaust smoke behind everything
    if state in ("walk", "fire", "drag"):
        _smoke(p, 286, 240, 5)
        _smoke(p, 292, 224, 4)

    # tracks
    _draw_track(p, 48, track_top, pose)
    _draw_track(p, 252, track_top, pose)
    _draw_tail(p, pose, hull_top)

    # hull
    p.polygon(
        [
            (70, hull_top),
            (230, hull_top),
            (244, hull_top + 34),
            (236, 286),
            (64, 286),
            (56, hull_top + 34),
        ],
        fill=C["hull"],
        outline=C["outline"],
        width=3.0,
    )
    # upper glacis
    p.rounded((68, hull_top + 4, 232, hull_top + 24), 6, fill=C["hull_light"], outline=C["outline"], width=2.0)
    # side tiger stripes
    for side in (0, 1):
        base_x = 64 if side == 0 else 236
        for i in range(3):
            xx = base_x + (-1 if side == 0 else 1) * i * 6
            p.line(
                [(xx, hull_top + 34 + i * 10), (xx + (14 if side == 0 else -14), hull_top + 44 + i * 10)],
                C["stripe"],
                4.0,
            )
    # face plate
    p.rounded((76, hull_top + 22, 224, 280), 12, fill=C["hull_light"], outline=C["outline"], width=2.2)
    # headlights
    p.ellipse((67, hull_top + 10, 79, hull_top + 22), fill=C["flash"], outline=C["outline"], width=1.8)
    p.ellipse((221, hull_top + 10, 233, hull_top + 22), fill=C["flash"], outline=C["outline"], width=1.8)
    # tow hooks
    p.rounded((64, 277, 82, 286), 3, fill=C["metal"], outline=C["outline"], width=1.4)
    p.rounded((218, 277, 236, 286), 3, fill=C["metal"], outline=C["outline"], width=1.4)

    _draw_face(p, pose, hull_top)

    # turret
    turret_dy = hull_dy
    p.polygon(
        [
            (108, 204 + turret_dy),
            (192, 204 + turret_dy),
            (204, 188 + turret_dy),
            (198, 148 + turret_dy),
            (184, 136 + turret_dy),
            (116, 136 + turret_dy),
            (102, 148 + turret_dy),
            (96, 188 + turret_dy),
        ],
        fill=C["hull"],
        outline=C["outline"],
        width=2.8,
    )
    # turret front plate
    p.polygon(
        [
            (110, 196 + turret_dy),
            (190, 196 + turret_dy),
            (198, 184 + turret_dy),
            (193, 154 + turret_dy),
            (181, 146 + turret_dy),
            (119, 146 + turret_dy),
            (107, 154 + turret_dy),
            (102, 184 + turret_dy),
        ],
        fill=C["hull_light"],
        outline=None,
    )
    # turret stripes
    p.line([(112, 168 + turret_dy), (128, 188 + turret_dy)], C["stripe"], 4.0)
    p.line([(188, 168 + turret_dy), (172, 188 + turret_dy)], C["stripe"], 4.0)
    # cupola
    p.rounded((136, 120 + turret_dy, 164, 138 + turret_dy), 7, fill=C["hull_dark"], outline=C["outline"], width=2.0)
    p.line([(142, 128 + turret_dy), (158, 128 + turret_dy)], C["outline"], 1.6)
    # command antenna
    p.line([(196, 140 + turret_dy), (218, 110 + turret_dy)], C["metal"], 2.0)
    p.polygon(
        [(218, 110 + turret_dy), (231, 106 + turret_dy), (218, 118 + turret_dy)],
        fill=C["red"],
        outline=C["outline"],
        width=1.4,
    )
    # gold star emblem
    _star(p, 150, 174 + turret_dy, 14, C["star"], C["outline"])

    # gun mantlet and barrel
    recoil = max(0.0, min(1.0, pose.recoil))
    gun_lift = max(-1.0, min(1.0, pose.gun))
    bx, by = 190, 176 + turret_dy
    tx, ty = 266, 142 + turret_dy - gun_lift * 6
    dx, dy = tx - bx, ty - by
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    shift = recoil * 9
    bx -= ux * shift
    by -= uy * shift
    tx -= ux * shift
    ty -= uy * shift
    p.ellipse((bx - 14, by - 14, bx + 14, by + 14), fill=C["hull_dark"], outline=C["outline"], width=2.4)
    p.line([(bx, by), (tx, ty)], C["outline"], 12.0)
    p.line([(bx, by), (tx, ty)], C["gun"], 7.0)
    # muzzle brake
    nx, ny = -uy, ux
    brake_len = 18
    brake_half = 9
    p.polygon(
        [
            (tx - ux * brake_len + nx * brake_half, ty - uy * brake_len + ny * brake_half),
            (tx + nx * brake_half, ty + ny * brake_half),
            (tx - nx * brake_half, ty - ny * brake_half),
            (tx - ux * brake_len - nx * brake_half, ty - uy * brake_len - ny * brake_half),
        ],
        fill=C["metal"],
        outline=C["outline"],
        width=2.0,
    )
    p.line([(tx - ux * 6, ty - uy * 6), (tx - ux * 12, ty - uy * 12)], C["track_dark"], 2.0)

    # muzzle flash
    if recoil > 0.05:
        flash = max(0.0, min(1.0, recoil))
        fx, fy = tx + ux * 8, ty + uy * 8
        _star(p, fx, fy, 16 + 8 * flash, C["flash"], C["outline"], points=7)
        p.ellipse((fx - 6, fy - 6, fx + 6, fy + 6), fill=C["highlight"])
        _smoke(p, fx + 14, fy + 6, 6)
        _smoke(p, fx + 24, fy + 12, 4)

    # eating energy cube
    if state == "eat":
        size = 11 * max(0.0, min(1.0, 1.0 - max(0.0, pose.action_t - 1.2) / 0.6))
        bob_y = math.sin(pose.action_t * 8) * 2
        _energy_cube(p, 150, hull_top + 66 + bob_y, size)

    # play target orb
    if state == "play":
        ox = 252
        oy = 236 - abs(math.sin(pose.t * 5.5)) * 44
        p.ellipse((ox - 13, oy - 13, ox + 13, oy + 13), fill=C["energy"], outline=C["outline"], width=2.2)
        p.ellipse((ox - 6, oy - 6, ox + 6, oy + 6), fill=C["highlight"])
        p.arc((ox - 17, oy - 17, ox + 17, oy + 17), 20, 160, C["energy_dark"], 2.0)

    # sleep Zzz
    if state == "sleep":
        _zzz(p, pose.t)

    # particles
    for part in pose.particles:
        if part.kind == "heart":
            _heart(p, part.x, part.y, 9 * part.size, C["heart"], C["outline"])
        elif part.kind == "star":
            _star(p, part.x, part.y, 8 * part.size, C["star"], C["outline"])
        elif part.kind == "smoke":
            _smoke(p, part.x, part.y, 4 * part.size)
        elif part.kind == "shell":
            _shell(p, part.x, part.y, 5 * part.size)
        elif part.kind == "energy":
            p.ellipse((part.x - 3, part.y - 3, part.x + 3, part.y + 3), fill=C["energy"])
        else:
            p.ellipse((part.x - 4 * part.size, part.y - 3 * part.size, part.x + 4 * part.size, part.y + 3 * part.size), fill=C["dust"])

    final_w = max(1, int(round(config.BASE_W * scale)))
    final_h = max(1, int(round(config.BASE_H * scale)))
    image = image.resize((final_w, final_h), Image.Resampling.LANCZOS)
    if pose.facing < 0:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return image


# ------------------------------------------------------------------ 小耄（照片贴图）
_IMAGE_CACHE: dict[str, Image.Image] = {}
_BASE_CACHE: dict[tuple[int, int], Image.Image] = {}


def _skin_image() -> Image.Image:
    """加载照片型皮肤贴图（已抠图透明 PNG，2x 超采样）。"""
    path = config.SPRITE_IMAGE
    if path not in _IMAGE_CACHE:
        import os
        full = os.path.join(str(config.BASE_DIR), path)
        _IMAGE_CACHE[path] = Image.open(full).convert("RGBA")
    return _IMAGE_CACHE[path]


def _xiaomao_base(W: int, H: int) -> Image.Image:
    """按显示尺寸缓存 1.5x 基准图：每帧只做一次缩放，减少渲染开销。"""
    key = (W, H)
    if key not in _BASE_CACHE:
        if len(_BASE_CACHE) > 4:
            _BASE_CACHE.pop(next(iter(_BASE_CACHE)))
        _BASE_CACHE[key] = _skin_image().resize(
            (max(1, int(round(W * 1.5))), max(1, int(round(H * 1.5)))),
            Image.LANCZOS)
    return _BASE_CACHE[key]


def _fish(p: _Pen, x: float, y: float, size: float, flip: bool = False) -> None:
    """小鱼干：椭圆身体 + 三角尾巴 + 眼睛。"""
    if size <= 0.05:
        return
    d = -1.0 if flip else 1.0
    p.ellipse((x - 13 * size * d, y - 7 * size, x + 9 * size * d, y + 7 * size),
              fill=C["fish"], outline=C["outline"], width=1.8)
    p.polygon([(x + 8 * size * d, y),
               (x + 18 * size * d, y - 8 * size),
               (x + 18 * size * d, y + 8 * size)],
              fill=C["fish_dark"], outline=C["outline"], width=1.5)
    p.ellipse((x - 6 * size, y - 3 * size, x - 3 * size, y + 1 * size),
              fill=C["outline"])
    p.line([(x - 2 * size, y - 5 * size), (x + 4 * size, y - 4 * size)],
           C["highlight"], 1.2)


def _draw_xiaomao(pose: Pose, scale: float) -> Image.Image:
    """小耄：真实照片贴图（2x 超采样）+ 呼吸/挤压/摆动/落地阴影 + 粒子。"""
    W = max(1, int(round(config.BASE_W * scale)))
    H = max(1, int(round(config.BASE_H * scale)))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    base = _skin_image()
    state = pose.state
    bob = float(pose.bob) * scale
    sq = max(0.0, min(0.22, float(pose.squash)))
    blink = max(0.0, min(1.0, pose.blink))

    sx = 1.0 + sq * 0.45
    sy = 1.0 - sq * 0.55 - 0.035 * blink
    # 1.5x 基准图旋转后缩回目标尺寸：边缘更干净、开销更小
    base = _xiaomao_base(W, H)
    sprite = base

    angle = 0.0
    if state == "walk":
        angle = max(-1.0, min(1.0, pose.leg)) * 4.0
    elif state in ("drag", "fall"):
        angle = -7.0 if pose.facing > 0 else 7.0
        if state == "fall":
            angle *= 0.7
    elif state == "play":
        angle = math.sin(pose.t * 6.0) * 6.0
    elif state == "sleep":
        angle = -4.0

    if pose.facing < 0:
        sprite = sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if abs(angle) > 0.1:
        sprite = sprite.rotate(angle, resample=Image.BILINEAR, expand=False)
    sprite = sprite.resize((max(1, int(round(W * sx))),
                            max(1, int(round(H * sy)))), Image.LANCZOS)

    # 落地软阴影：让照片宠物和桌面更贴合
    feet_y = H - int(round(bob))
    sh_w = max(8, int(W * 0.62 * max(0.55, 1.0 - bob / max(1.0, H) * 1.5)))
    sh_h = max(4, int(H * 0.038))
    sh = Image.new("RGBA", (sh_w * 2 + 10, sh_h * 2 + 10), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse((5, 5, sh_w * 2 + 5, sh_h * 2 + 5), fill=(44, 30, 22, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(max(1.2, sh_h * 0.45)))
    canvas.paste(sh, (W // 2 - sh_w - 5, feet_y - sh_h - 5), sh)

    x = (W - sprite.width) // 2
    y = H - sprite.height - int(round(bob))
    canvas.paste(sprite, (x, y), sprite)

    p = _Pen(canvas, scale)

    # 吃小鱼干
    if state == "eat":
        at = pose.action_t
        mouth_x = config.BASE_W * 0.5 + 26
        mouth_y = config.BASE_H * 0.52
        if at < 0.45:
            fy = mouth_y + 46 - (at / 0.45) * 40
            size = 1.0
        else:
            fy = mouth_y
            size = max(0.0, 1.0 - max(0.0, at - 1.0) / 0.8)
        _fish(p, mouth_x, fy, size)

    # 玩耍的球（逗猫球）
    if state == "play":
        bx = config.BASE_W * 0.78
        by = config.BASE_H * 0.76 - abs(math.sin(pose.t * 5.5)) * 40
        p.ellipse((bx - 13, by - 13, bx + 13, by + 13),
                  fill=C["berry"], outline=C["outline"], width=2.2)
        p.arc((bx - 13, by - 13, bx + 13, by + 13), 20, 160,
              C["berry_dark"], 2.0)
        p.ellipse((bx - 6, by - 7, bx - 2, by - 3), fill=C["highlight"])

    # 睡觉 Zzz
    if state == "sleep":
        _zzz(p, pose.t)

    # 粒子
    for part in pose.particles:
        if part.kind == "heart":
            _heart(p, part.x, part.y, 9 * part.size, C["heart"], C["outline"])
        elif part.kind == "star":
            _star(p, part.x, part.y, 8 * part.size, C["star"], C["outline"])
        elif part.kind == "fish":
            _fish(p, part.x, part.y, 0.75 * part.size)
        else:
            p.ellipse((part.x - 4 * part.size, part.y - 3 * part.size,
                       part.x + 4 * part.size, part.y + 3 * part.size),
                      fill=C["dust"])

    return canvas


def _draw_skin(pose: Pose, scale: float) -> Image.Image:
    if config.BASE_SKIN == "dahu":
        return _draw_tank(pose, scale)
    if config.BASE_SKIN == "xiaomao":
        return _draw_xiaomao(pose, scale)
    return _draw_dino(pose, scale)


def _zzz(p: _Pen, t: float) -> None:
    font = _font(17, p.k / SS, bold=True)
    zx = config.ZZZ["x"]
    zy = config.ZZZ["y"]
    for i in range(3):
        phase = (t * 0.6 + i / 3.0) % 1.0
        x = zx + i * 10 + phase * 8
        y = zy - i * 13 - phase * (22 if config.BASE_SKIN == "xiaolv" else 20)
        p.d.text(
            (p._p(x), p._p(y)),
            "Z",
            font=font,
            fill=C[config.ZZZ["color"]],
            anchor="mm",
        )


# ------------------------------------------------------------------ 气泡
def _render_bubble(bubble: Bubble, scale: float) -> Image.Image:
    k = scale * SS
    width = max(1, int(round(config.BASE_W * k)))
    height = max(1, int(round(config.BASE_H * k)))
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    p = _Pen(image, k)

    base_size = 15.0 if bubble.kind != "status" else 13.0
    font = _font(base_size, scale, bold=False)
    max_text_w = config.BUBBLE["max_text_w"] * k
    lines = _wrap(bubble.text, font, max_text_w)
    if len(lines) > 4:
        lines = lines[:4]

    pad = 14.0
    gap = 3.0
    line_h = font.size / k * 1.2
    box_h = pad * 2 + len(lines) * line_h + max(0, len(lines) - 1) * gap
    bottom = 102.0
    top = max(4.0, bottom - box_h)
    left, right = config.BUBBLE["left"], config.BUBBLE["right"]

    p.rounded((left, top, right, bottom), 14.0, fill=C["bubble"], outline=C["bubble_line"], width=3.0)
    # 尾巴画在气泡之后：上宽下尖，底边不描线，和气泡自然连在一起
    t0, tc, t1 = config.BUBBLE["tail"]
    p.polygon([(t0, bottom - 1), (t1, bottom - 1), (tc, bottom + 18)], fill=C["bubble"])
    p.line([(t0, bottom - 1), (tc, bottom + 18), (t1, bottom - 1)], C["bubble_line"], 2.5)

    text_y = top + pad
    text_cx = config.BUBBLE["text_cx"]
    for line in lines:
        p.d.text(
            (p._p(text_cx), p._p(text_y)),
            line,
            font=font,
            fill=C["bubble_line"],
            anchor="ma",
        )
        text_y += line_h + gap
    final_w = max(1, int(round(config.BASE_W * scale)))
    final_h = max(1, int(round(config.BASE_H * scale)))
    return image.resize((final_w, final_h), Image.Resampling.LANCZOS)


# ------------------------------------------------------------------ 渲染器
class SpriteRenderer:
    def __init__(self) -> None:
        self._frames: OrderedDict[tuple, Image.Image] = OrderedDict()
        self._bubbles: OrderedDict[tuple, Image.Image] = OrderedDict()

    def clear(self) -> None:
        self._frames.clear()
        self._bubbles.clear()

    def render(self, pose: Pose, bubble: Bubble | None, scale: float) -> Image.Image:
        key = (round(scale, 4), _pose_key(pose))
        frame = self._frames.get(key)
        if frame is None:
            frame = _draw_skin(pose, scale)
            self._frames[key] = frame
            while len(self._frames) > config.MAX_FRAME_CACHE:
                self._frames.popitem(last=False)
        else:
            self._frames.move_to_end(key)

        if bubble is None:
            return frame

        bkey = (bubble.text, bubble.kind, round(scale, 4))
        bimg = self._bubbles.get(bkey)
        if bimg is None:
            bimg = _render_bubble(bubble, scale)
            self._bubbles[bkey] = bimg
            while len(self._bubbles) > 4:
                self._bubbles.popitem(last=False)
        else:
            self._bubbles.move_to_end(bkey)
        return Image.alpha_composite(frame, bimg)


def _pose_key(pose: Pose) -> tuple:
    def q(value: float, step: float) -> int:
        return int(round(value / step))

    if pose.state == "sleep":
        t_key = q(pose.t % (1.0 / 0.6), 1 / 8)
    elif pose.state == "play":
        t_key = q(pose.t % (math.pi / 5.5), 1 / 8)
    elif pose.state == "fire":
        t_key = q(pose.t, 0.05)
    else:
        t_key = 0

    return (
        pose.state,
        t_key,
        pose.facing,
        q(pose.bob, 1.5),
        q(pose.squash, 0.02),
        q(pose.blink, 0.08),
        pose.eyes,
        pose.mouth,
        q(pose.leg, 0.08),
        q(pose.tail, 0.3),
        q(pose.arm, 0.08),
        q(pose.pupil_x, 0.5),
        q(pose.pupil_y, 0.5),
        q(pose.gun, 0.1),
        q(pose.recoil, 0.05),
        q(pose.action_t, 0.05),
        tuple(
            (part.kind, int(round(part.x)), int(round(part.y)), int(round(part.size * 10)))
            for part in pose.particles
        ),
    )


def pose_key(pose: Pose) -> tuple:
    return _pose_key(pose)


def alpha_bytes(rgba: Image.Image) -> bytes:
    return rgba.getchannel("A").tobytes()


def to_display(rgba: Image.Image, opaque: bool = False) -> Image.Image:
    """把带 alpha 的图合成到色键背景；边缘二值化，避免紫色毛边。"""
    lut = [255 if value >= 110 else 0 for value in range(256)]
    mask = rgba.getchannel("A").point(lut)
    background = Image.new("RGB", rgba.size, config.OPAQUE_BG if opaque else config.CHROMA)
    background.paste(rgba.convert("RGB"), (0, 0), mask)
    if opaque:
        draw = ImageDraw.Draw(background)
        draw.rounded_rectangle(
            (1, 1, rgba.size[0] - 2, rgba.size[1] - 2),
            radius=18,
            outline=config.PALETTE["bubble_line"],
            width=2,
        )
    return background


def is_opaque_pixel(rgba: Image.Image, x: int, y: int, threshold: int = 40) -> bool:
    if x < 0 or y < 0 or x >= rgba.size[0] or y >= rgba.size[1]:
        return False
    return rgba.getpixel((x, y))[3] >= threshold


def is_opaque_alpha(
    alpha: bytes,
    width: int,
    height: int,
    x: int,
    y: int,
    threshold: int = 40,
) -> bool:
    if x < 0 or y < 0 or x >= width or y >= height:
        return False
    return alpha[y * width + x] >= threshold


# ------------------------------------------------------------------ 拾取物与弹药图片
def coin_rgba(size: int) -> Image.Image:
    """画一枚金币（小绿），返回透明背景的 RGBA 图。"""
    size = max(16, int(size))
    ss = 3
    s = size * ss
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = s * 0.06
    draw.ellipse(
        (margin, margin, s - margin, s - margin),
        fill=C["coin"],
        outline=C["outline"],
        width=max(2, int(s * 0.035)),
    )
    inner = s * 0.18
    draw.ellipse(
        (inner, inner, s - inner, s - inner),
        fill=C["coin_light"],
        outline=C["coin_dark"],
        width=max(1, int(s * 0.022)),
    )
    cx = cy = s / 2
    radius = s * 0.18
    star = []
    for i in range(10):
        angle = -math.pi / 2 + math.tau * i / 10
        r = radius if i % 2 == 0 else radius * 0.45
        star.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    draw.polygon(
        star,
        fill=C["coin_star"],
        outline=C["coin_dark"],
        width=max(1, int(s * 0.012)),
    )
    draw.ellipse(
        (s * 0.24, s * 0.22, s * 0.36, s * 0.34),
        fill=C["highlight"],
    )
    draw.arc(
        (margin * 2, margin * 2, s - margin * 2, s - margin * 2),
        205,
        300,
        C["highlight"],
        max(2, int(s * 0.025)),
    )
    return image.resize((size, size), Image.Resampling.LANCZOS)


def coin_image(size: int, opaque: bool = False) -> Image.Image:
    """金币窗口用图：透明色键背景（或 --opaque 的卡片底色）。"""
    return _pickup_window_image(coin_rgba(size), opaque)


def energy_star_rgba(size: int) -> Image.Image:
    """能量星（大虎）：金色五角星 + 青色核心。"""
    size = max(16, int(size))
    ss = 3
    s = size * ss
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    cx = cy = s / 2
    outer = s * 0.44
    inner = s * 0.19
    pts = []
    for i in range(10):
        angle = -math.pi / 2 + math.tau * i / 10
        r = outer if i % 2 == 0 else inner
        pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    draw.polygon(pts, fill=C["star"], outline=C["outline"], width=max(2, int(s * 0.035)))
    draw.ellipse((cx - s * 0.13, cy - s * 0.13, cx + s * 0.13, cy + s * 0.13), fill=C["energy"], outline=C["outline"], width=max(1, int(s * 0.02)))
    draw.ellipse((cx - s * 0.06, cy - s * 0.06, cx + s * 0.06, cy + s * 0.06), fill=C["highlight"])
    draw.arc((s * 0.08, s * 0.08, s * 0.92, s * 0.92), 200, 310, C["highlight"], max(2, int(s * 0.02)))
    return image.resize((size, size), Image.Resampling.LANCZOS)


def energy_star_image(size: int, opaque: bool = False) -> Image.Image:
    return _pickup_window_image(energy_star_rgba(size), opaque)


def _pickup_window_image(rgba: Image.Image, opaque: bool) -> Image.Image:
    lut = [255 if value >= 110 else 0 for value in range(256)]
    mask = rgba.getchannel("A").point(lut)
    background = Image.new(
        "RGB", rgba.size, config.OPAQUE_BG if opaque else config.CHROMA
    )
    background.paste(rgba.convert("RGB"), (0, 0), mask)
    return background


def pickup_rgba(size: int) -> Image.Image:
    """当前皮肤的拾取物透明图（小绿=金币，大虎=能量星）。"""
    if config.PICKUP_KIND == "star":
        return energy_star_rgba(size)
    return coin_rgba(size)


def pickup_image(size: int, opaque: bool = False) -> Image.Image:
    """当前皮肤拾取物窗口用图（色键背景）。"""
    return _pickup_window_image(pickup_rgba(size), opaque)


def shell_image(size: int, angle_degrees: float = 0.0, opaque: bool = False) -> Image.Image:
    """炮弹（大虎）：金属弹体 + 尾部火焰，按飞行方向旋转。"""
    size = max(20, int(size))
    ss = 3
    s = size * ss
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    # flame at the rear (left side)
    draw.ellipse((s * 0.08, s * 0.34, s * 0.38, s * 0.66), fill=C["flash"], outline=C["outline"], width=max(1, int(s * 0.02)))
    draw.polygon(
        [(s * 0.1, s * 0.5), (s * 0.34, s * 0.38), (s * 0.34, s * 0.62)],
        fill=C["energy"],
        outline=C["outline"],
        width=max(1, int(s * 0.015)),
    )
    # body
    draw.polygon(
        [
            (s * 0.3, s * 0.42),
            (s * 0.48, s * 0.36),
            (s * 0.82, s * 0.42),
            (s * 0.78, s * 0.5),
            (s * 0.48, s * 0.64),
            (s * 0.32, s * 0.58),
        ],
        fill=C["metal"],
        outline=C["outline"],
        width=max(1, int(s * 0.022)),
    )
    draw.rectangle((s * 0.5, s * 0.38, s * 0.56, s * 0.62), fill=C["star"], outline=C["outline"], width=max(1, int(s * 0.012)))
    draw.ellipse((s * 0.76, s * 0.4, s * 0.86, s * 0.6), fill=C["gun"], outline=C["outline"], width=max(1, int(s * 0.015)))
    draw.arc((s * 0.06, s * 0.28, s * 0.42, s * 0.72), 170, 280, C["highlight"], max(1, int(s * 0.02)))
    rotated = layer.rotate(-angle_degrees, resample=Image.Resampling.BICUBIC, expand=False)
    rgba = rotated.resize((size, size), Image.Resampling.LANCZOS)
    lut = [255 if value >= 110 else 0 for value in range(256)]
    mask = rgba.getchannel("A").point(lut)
    background = Image.new("RGB", rgba.size, config.OPAQUE_BG if opaque else config.CHROMA)
    background.paste(rgba.convert("RGB"), (0, 0), mask)
    return background


def burst_image(size: int, opaque: bool = False) -> Image.Image:
    """炮弹落点/出屏的小爆炸（大虎）。"""
    size = max(24, int(size))
    ss = 3
    s = size * ss
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    cx = cy = s / 2
    for radius, fill in (
        (s * 0.42, C["flash"]),
        (s * 0.28, C["star"]),
        (s * 0.14, C["highlight"]),
    ):
        pts = []
        for i in range(16):
            a = -math.pi / 2 + math.tau * i / 16
            r = radius if i % 2 == 0 else radius * 0.62
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
        draw.polygon(pts, fill=fill, outline=C["outline"], width=max(1, int(s * 0.015)))
    draw.ellipse((s * 0.16, s * 0.16, s * 0.3, s * 0.3), fill=C["smoke"])
    draw.ellipse((s * 0.7, s * 0.2, s * 0.82, s * 0.32), fill=C["smoke"])
    rgba = layer.resize((size, size), Image.Resampling.LANCZOS)
    lut = [255 if value >= 110 else 0 for value in range(256)]
    mask = rgba.getchannel("A").point(lut)
    background = Image.new("RGB", rgba.size, config.OPAQUE_BG if opaque else config.CHROMA)
    background.paste(rgba.convert("RGB"), (0, 0), mask)
    return background
