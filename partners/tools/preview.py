"""生成当前皮肤的造型接触表，方便在不启动窗口的情况下检查造型。

用法：
    python tools/preview.py --skin xiaolv out.png
    python tools/preview.py --skin dahu  out.png
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _select_skin(argv: list[str]) -> None:
    """在导入 pet 包之前确定皮肤（--skin 优先于环境变量）。"""
    skin = None
    for i, arg in enumerate(argv):
        if arg == "--skin" and i + 1 < len(argv):
            skin = argv[i + 1]
        elif arg.startswith("--skin="):
            skin = arg.split("=", 1)[1]
    if skin:
        os.environ["PARTNER_SKIN"] = skin.strip().lower()


_select_skin(sys.argv[1:])

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from pet import config  # noqa: E402
from pet.sprites import (  # noqa: E402
    Bubble,
    Particle,
    Pose,
    SpriteRenderer,
    pickup_rgba,
    shell_image,
)

CELL_W = 240
CELL_H = 300
LABEL_H = 30
COLS = 4
ROWS = 4
FOOTER_H = 120


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = config.FONT_BOLD if bold else config.FONT_REGULAR
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _gradient(width: int, height: int, top, bottom) -> Image.Image:
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)
    return image


def _checkerboard(width: int, height: int, a=(220, 220, 220), b=(248, 248, 248)) -> Image.Image:
    image = Image.new("RGB", (width, height), a)
    draw = ImageDraw.Draw(image)
    size = 16 if config.SKIN == "xiaolv" else 18
    for y in range(0, height, size):
        for x in range(0, width, size):
            if (x // size + y // size) % 2:
                draw.rectangle((x, y, x + size - 1, y + size - 1), fill=b)
    return image


def _chroma_on_background(rgba: Image.Image, background: Image.Image) -> Image.Image:
    """按 Windows 色键规则合成，能看出有没有紫色毛边。"""
    display = Image.new("RGB", rgba.size, config.CHROMA)
    mask = rgba.getchannel("A").point([255 if v >= 110 else 0 for v in range(256)])
    display.paste(rgba.convert("RGB"), (0, 0), mask)
    key = Image.new("L", display.size, 0)
    src = display.load()
    dst = key.load()
    for y in range(display.height):
        for x in range(display.width):
            dst[x, y] = 0 if src[x, y] == (255, 0, 254) else 255
    out = background.copy()
    out.paste(display, (0, 0), key)
    return out


def _paste_chroma(target: Image.Image, image: Image.Image, pos: tuple[int, int]) -> None:
    mask = Image.new("L", image.size, 0)
    src = image.load()
    dst = mask.load()
    for y in range(image.height):
        for x in range(image.width):
            dst[x, y] = 0 if src[x, y] == (255, 0, 254) else 255
    target.paste(image, pos, mask)


def scenes() -> list[tuple[str, Pose, Bubble | None]]:
    if config.SKIN == "xiaomao":
        return [
            ("待机", Pose(state="idle", t=0.4), None),
            ("眨眼", Pose(state="idle", t=0.4, blink=1.0), None),
            ("走路", Pose(state="walk", t=0.4, facing=1, bob=2, leg=1.0), None),
            (
                "开心",
                Pose(
                    state="happy",
                    t=0.3,
                    bob=5,
                    eyes="happy",
                    mouth="open",
                    particles=(Particle("heart", 80, 140, 1.0),
                               Particle("heart", 180, 128, 0.8)),
                ),
                Bubble("最喜欢你啦！"),
            ),
            ("吃小鱼干", Pose(state="eat", t=0.7, action_t=0.7, eyes="happy", mouth="chew"), None),
            ("玩耍", Pose(state="play", t=0.5, bob=5, eyes="happy", mouth="open"), Bubble("接住！")),
            (
                "被拎起",
                Pose(state="drag", eyes="wide", mouth="o"),
                Bubble("放我下来喵～"),
            ),
            ("下落", Pose(state="fall", t=0.3, eyes="wide", mouth="o"), None),
            ("落地", Pose(state="land", t=0.05, squash=0.18, eyes="happy"), None),
            ("难过", Pose(state="sad", eyes="sad", mouth="frown"), Bubble("陪我玩一会儿嘛喵…")),
            (
                "爱心眼",
                Pose(state="happy", t=0.7, bob=4, eyes="heart", mouth="open"),
                None,
            ),
            ("第一次见面", Pose(state="idle", t=0.2), Bubble("你好呀，我是小耄！右键可以打开菜单喵～")),
            ("状态", Pose(state="idle", t=0.2),
             Bubble("饱食 72 · 心情 85\n精力 60 · 金币 1/3\n被摸 12 · 吃鱼 3\n玩耍 5", "status")),
            ("睡觉", Pose(state="sleep", t=0.4, eyes="sleep", squash=0.06), Bubble("晚安喵…")),
            ("惊讶", Pose(state="idle", t=0.2, eyes="wide", mouth="o"), None),
            ("金币", Pose(state="idle", t=0.2), None),
        ]
    if config.SKIN == "dahu":
        return [
            ("待机", Pose(state="idle", t=0.4), None),
            ("眨眼", Pose(state="idle", t=0.4, blink=1.0), None),
            ("行驶", Pose(state="walk", t=0.4, bob=2, leg=1.0, tail=0.4), None),
            (
                "开心",
                Pose(
                    state="happy",
                    t=0.3,
                    bob=4,
                    eyes="happy",
                    mouth="open",
                    particles=(Particle("heart", 96, 136, 1.0), Particle("heart", 204, 126, 0.8)),
                ),
                Bubble("装甲保养得不错。"),
            ),
            ("补充能量", Pose(state="eat", t=0.7, action_t=0.7, eyes="happy", mouth="chew"), None),
            ("机动演练", Pose(state="play", t=0.5, bob=4, eyes="happy", mouth="open", leg=0.8), None),
            (
                "主炮开火",
                Pose(state="fire", t=0.0, action_t=0.0, recoil=1.0, gun=0.2, eyes="wide", mouth="open"),
                Bubble("砰！主炮开火！"),
            ),
            (
                "被拎起",
                Pose(state="drag", eyes="wide", mouth="o", gun=-0.6, tail=0.8),
                Bubble("别拎炮塔！"),
            ),
            ("下落", Pose(state="fall", t=0.3, eyes="wide", mouth="o", gun=-0.8), None),
            ("落地", Pose(state="land", t=0.05, squash=0.18, eyes="happy"), None),
            ("难过", Pose(state="sad", eyes="sad", mouth="frown"), Bubble("需要任务。")),
            (
                "爱心",
                Pose(
                    state="happy",
                    t=0.7,
                    bob=3,
                    eyes="heart",
                    mouth="open",
                    particles=(Particle("heart", 110, 130, 1.0), Particle("heart", 190, 120, 0.8)),
                ),
                None,
            ),
            (
                "第一次见面",
                Pose(state="idle", t=0.2),
                Bubble("我是大虎，虎式坦克。右键可以打开菜单。"),
            ),
            (
                "状态",
                Pose(state="idle", t=0.2),
                Bubble(
                    "能量 72 · 心情 85\n电量 60 · 能量星 1/3\n被摸 12 · 补给 3\n演练 5",
                    "status",
                ),
            ),
            ("待机模式", Pose(state="sleep", t=0.4, eyes="sleep", gun=-0.4), Bubble("待机模式……")),
            (
                "能量星",
                Pose(
                    state="idle",
                    t=0.2,
                    particles=(
                        Particle("star", 120, 140, 1.0),
                        Particle("energy", 180, 170, 0.9),
                        Particle("star", 210, 110, 0.8),
                    ),
                ),
                None,
            ),
        ]
    return [
        ("待机", Pose(state="idle", t=0.4), None),
        ("眨眼", Pose(state="idle", t=0.4, blink=1.0), None),
        (
            "走路",
            Pose(state="walk", t=0.4, facing=1, bob=2, leg=1.0, tail=0.6),
            None,
        ),
        (
            "开心",
            Pose(
                state="happy",
                t=0.3,
                bob=5,
                eyes="happy",
                mouth="open",
                particles=(
                    Particle("heart", 70, 145, 1.0),
                    Particle("heart", 170, 130, 0.8),
                    Particle("star", 188, 180, 0.9),
                ),
            ),
            Bubble("嗷呜～今天也要开心！"),
        ),
        ("睡觉", Pose(state="sleep", t=1.1, eyes="sleep", squash=0.08), None),
        ("吃叶子", Pose(state="eat", t=0.7, mouth="chew", action_t=0.7), None),
        (
            "玩耍",
            Pose(state="play", t=0.5, bob=5, arm=0.8, eyes="happy", mouth="open"),
            Bubble("接住！"),
        ),
        (
            "被拎起",
            Pose(state="drag", t=0.2, eyes="wide", mouth="o", arm=1.0),
            Bubble("哇！放我下来～"),
        ),
        ("下落", Pose(state="fall", t=0.3, eyes="wide", mouth="o", arm=0.7), None),
        ("落地", Pose(state="land", t=0.05, squash=0.18, eyes="happy"), None),
        ("难过", Pose(state="sad", eyes="sad", mouth="frown"), Bubble("陪我玩一会儿嘛…")),
        (
            "爱心眼",
            Pose(
                state="happy",
                t=0.7,
                bob=3,
                eyes="heart",
                mouth="open",
                particles=(Particle("heart", 90, 130, 1.0), Particle("heart", 150, 120, 0.8)),
            ),
            None,
        ),
        ("第一次见面", Pose(state="idle", t=0.2), Bubble("你好呀，我是小绿！右键可以打开菜单～")),
        ("状态", Pose(state="idle", t=0.2), Bubble("饱食 72 · 心情 85\n精力 60 · 金币 1/3\n被摸 12 · 吃叶 3 · 玩耍 5", "status")),
        ("夜晚", Pose(state="sleep", t=0.4, eyes="sleep", squash=0.06), Bubble("晚安…")),
        ("惊讶", Pose(state="idle", t=0.2, eyes="wide", mouth="o"), None),
    ]


def main(path: str | None = None) -> Path:
    global CELL_W, CELL_H
    CELL_W = config.BASE_W
    CELL_H = config.BASE_H
    out = Path(path) if path else ROOT / ("preview_%s.png" % config.SKIN)
    renderer = SpriteRenderer()
    sheet_w = COLS * CELL_W
    sheet_h = 64 + ROWS * (CELL_H + LABEL_H) + FOOTER_H
    sheet = Image.new("RGB", (sheet_w, sheet_h), (250, 247, 240))
    draw = ImageDraw.Draw(sheet)
    outline_color = config.PALETTE["outline"]
    draw.text((24, 18), f"{config.APP_NAME} · 造型预览", font=_font(24, bold=True), fill=outline_color)

    backgrounds = [
        _gradient(CELL_W, CELL_H, (246, 241, 230), (226, 231, 220)),
        _gradient(CELL_W, CELL_H, (44, 52, 58), (22, 26, 30)),
        _gradient(CELL_W, CELL_H, (205, 227, 245), (246, 218, 190)),
        _checkerboard(CELL_W, CELL_H),
    ]

    for index, (label, pose, bubble) in enumerate(scenes()):
        row, col = divmod(index, COLS)
        x = col * CELL_W
        y = 64 + row * (CELL_H + LABEL_H)
        bg = backgrounds[row % len(backgrounds)].copy()
        scale = 1.0
        rgba = renderer.render(pose, bubble, scale)
        if scale != 1.0:
            rgba = rgba.resize((CELL_W, CELL_H), Image.Resampling.LANCZOS)
        cell = _chroma_on_background(rgba, bg)
        if label == "主炮开火":
            _paste_chroma(cell, shell_image(64, -30), (cell.width - 70, 66))
        sheet.paste(cell, (x, y))
        draw.text((x + 12, y + CELL_H + 5), label, font=_font(16, bold=True), fill=outline_color)
        draw.rectangle((x, y, x + CELL_W - 1, y + CELL_H - 1), outline=(190, 180, 164))

    footer_top = 64 + ROWS * (CELL_H + LABEL_H)
    if config.SKIN == "dahu":
        footer = _gradient(sheet_w, FOOTER_H, (232, 238, 246), (214, 230, 224))
        footer_note = "桌面上有三颗能量星，大虎会走过去吸收；每颗让装甲扩张 10%。"
    else:
        footer = _gradient(sheet_w, FOOTER_H, (246, 238, 214), (232, 241, 220))
        footer_note = "桌上有三个金币，小绿会走过去吃掉；每吃一个长大 10%。"
    sheet.paste(footer, (0, footer_top))
    draw = ImageDraw.Draw(sheet)
    draw.text((24, footer_top + 14), f"{config.PICKUP_NAME} ×{config.PICKUP_TOTAL}",
              font=_font(22, bold=True), fill=outline_color)
    draw.text((24, footer_top + 48), footer_note, font=_font(16), fill=outline_color)
    for index in range(config.PICKUP_TOTAL):
        pickup = pickup_rgba(64)
        sheet.paste(pickup, (sheet_w - 250 + index * 74, footer_top + 28), pickup)

    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"preview written: {out} ({sheet.width}x{sheet.height})")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skin", choices=["xiaolv", "dahu"], default=None,
                        help="皮肤已在导入前按命令行/env 选定；此参数仅作校验显示")
    parser.add_argument("path", nargs="?")
    args = parser.parse_args()
    main(args.path)
