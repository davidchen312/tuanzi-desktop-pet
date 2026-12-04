# -*- coding: utf-8 -*-
"""把小耄源图抠成高质量透明贴图（v2，带边缘去暗边 + 2x 超采样）。

处理流程：
  1. 深色背景从四边泛洪（亮度阈值）→ 只保留最大连通域（剔除水印）
  2. 掩码收边 1px → 距离域软 alpha（边缘 1.5px 过渡）
  3. 边缘颜色置换（color bleed）：半透明像素的 RGB 用邻近不透明像素
     的颜色填充，去掉照片背景混入的暗边光晕
  4. 2x LANCZOS 放大 + 轻量锐化，得到 580x660 的高质量贴图

产出：partners/assets/xiaomao.png（2x）+ preview 预览图。
"""
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)  # partners/
SRC = os.path.join(ROOT, "assets_xiaomao_src.png")
OUT = os.path.join(ROOT, "assets", "xiaomao.png")
PREVIEW = os.path.join(ROOT, "preview_xiaomao_cutout.png")
THR = 92          # 亮度阈值：低于视为背景（深色 bokeh）
ERODE = 1
FEATHER = 1.5     # 软 alpha 过渡半径（源图像素）
BLEED_PASSES = 8  # 边缘颜色置换迭代次数
UPSCALE = 2       # 贴图放大倍数
SHARP = (1.2, 70, 1)  # UnsharpMask(radius, percent, threshold)


def lum(p):
    return (p[0] * 299 + p[1] * 587 + p[2] * 114) // 1000


def build_alpha(src: Image.Image):
    """返回 (binary_mask: np.bool_)，与源图同尺寸。"""
    w, h = src.size
    px = src.load()
    is_dark = np.zeros((h, w), dtype=bool)
    for y in range(h):
        for x in range(w):
            is_dark[y, x] = lum(px[x, y]) <= THR

    bg = np.zeros((h, w), dtype=bool)
    q = deque()

    def seed(x, y):
        if is_dark[y, x] and not bg[y, x]:
            bg[y, x] = True
            q.append((x, y))

    for x in range(w):
        seed(x, 0)
        seed(x, h - 1)
    for y in range(h):
        seed(0, y)
        seed(w - 1, y)
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and not bg[ny, nx] and is_dark[ny, nx]:
                bg[ny, nx] = True
                q.append((nx, ny))

    fg = ~bg
    # 只保留最大连通域（剔除水印等小岛）
    seen = np.zeros((h, w), dtype=bool)
    best, best_size = None, 0
    for start in range(w * h):
        sy, sx = divmod(start, w)
        if not fg[sy, sx] or seen[sy, sx]:
            continue
        cells = []
        qq = deque([(sx, sy)])
        seen[sy, sx] = True
        while qq:
            x, y = qq.popleft()
            cells.append((x, y))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and fg[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    qq.append((nx, ny))
        if len(cells) > best_size:
            best, best_size = cells, len(cells)
    mask = np.zeros((h, w), dtype=bool)
    for x, y in best:
        mask[y, x] = True

    # 收边
    if ERODE:
        m = mask.copy()
        for y in range(h):
            for x in range(w):
                if not mask[y, x]:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < w and 0 <= ny < h) or not mask[ny, nx]:
                        m[y, x] = False
                        break
        if m.sum() > mask.sum() * 0.5:
            mask = m
    return mask


def soft_alpha(mask: np.ndarray) -> np.ndarray:
    """二值掩码 → 软 alpha（0~1 float）。"""
    img = Image.fromarray((mask * 255).astype(np.uint8), "L")
    img = img.filter(ImageFilter.GaussianBlur(FEATHER))
    a = np.asarray(img, dtype=np.float32) / 255.0
    a = np.clip((a - 0.25) / 0.55, 0.0, 1.0)
    return a


def color_bleed(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """把半透明边缘的 RGB 换成邻近不透明像素颜色（去掉背景混色暗边）。"""
    out = rgb.copy()
    known = alpha >= 0.999
    for _ in range(BLEED_PASSES):
        if known.all():
            break
        # 8 邻域已知像素的均值
        acc = np.zeros_like(out)
        cnt = np.zeros(out.shape[:2], dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                ys = slice(max(0, dy), out.shape[0] + min(0, dy))
                xs = slice(max(0, dx), out.shape[1] + min(0, dx))
                ys2 = slice(max(0, -dy), out.shape[0] - max(0, dy))
                xs2 = slice(max(0, -dx), out.shape[1] - max(0, dx))
                k = known[ys, xs]
                c = cnt[ys2, xs2]
                a = acc[ys2, xs2]
                c += k.astype(np.float32)
                a += out[ys, xs] * k[..., None]
                cnt[ys2, xs2] = c
                acc[ys2, xs2] = a
        todo = (~known) & (cnt > 0)
        if not todo.any():
            break
        out[todo] = (acc[todo] / cnt[todo][:, None])
        known = known | todo
    return out


def main():
    src = Image.open(SRC).convert("RGB")
    w, h = src.size
    rgb = np.asarray(src, dtype=np.float32)

    mask = build_alpha(src)
    alpha = soft_alpha(mask)
    rgb = color_bleed(rgb, alpha)

    rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8),
                      (alpha * 255).astype(np.uint8)])
    out = Image.fromarray(rgba, "RGBA")

    # 裁掉全透明边
    bbox = out.getchannel("A").getbbox()
    if bbox:
        out = out.crop(bbox)

    # 2x 放大 + 锐化
    if UPSCALE > 1:
        out = out.resize((out.width * UPSCALE, out.height * UPSCALE),
                         Image.LANCZOS)
        out = out.filter(ImageFilter.UnsharpMask(*SHARP))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT)
    print("贴图:", OUT, out.size, os.path.getsize(OUT), "bytes")

    # 预览：棋盘格 + 深/浅底色各一张
    cw, ch = out.size
    for bgname, bgcol in (("checker", None), ("dark", (40, 36, 34))):
        board = Image.new("RGB", (cw, ch), bgcol or (210, 210, 210))
        if bgcol is None:
            d = ImageDraw.Draw(board)
            step = 16
            for yy in range(0, ch, step):
                for xx in range(0, cw, step):
                    if (xx // step + yy // step) % 2:
                        d.rectangle((xx, yy, xx + step - 1, yy + step - 1),
                                    fill=(246, 246, 246))
        board.paste(out, (0, 0), out)
        board.save(PREVIEW.replace(".png", "_%s.png" % bgname))
        print("预览:", PREVIEW.replace(".png", "_%s.png" % bgname), board.size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
