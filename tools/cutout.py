"""把黑底 webp 抠成透明 PNG。"""
from PIL import Image, ImageFilter
from collections import deque
import sys, os

SRC = r"C:\Users\86136\Downloads\6a397bce09e055Cc.webp"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "cat.png")
THR = 52          # 亮度阈值：低于视为背景
ERODE = 1         # 向内收缩 1px，去掉黑边
BLUR = 1.1        # 边缘羽化

im = Image.open(SRC).convert("RGBA")
w, h = im.size
px = im.load()


def lum(p):
    return (p[0] * 299 + p[1] * 587 + p[2] * 114) // 1000


is_dark = [lum(px[x, y]) <= THR for y in range(h) for x in range(w)]
bg = bytearray(w * h)
q = deque()
for x in range(w):
    for y in (0, h - 1):
        i = y * w + x
        if is_dark[i] and not bg[i]:
            bg[i] = 1
            q.append((x, y))
for y in range(h):
    for x in (0, w - 1):
        i = y * w + x
        if is_dark[i] and not bg[i]:
            bg[i] = 1
            q.append((x, y))
while q:
    x, y = q.popleft()
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < w and 0 <= ny < h:
            i = ny * w + nx
            if not bg[i] and is_dark[i]:
                bg[i] = 1
                q.append((nx, ny))

mask = [0 if bg[y * w + x] else 1 for y in range(h) for x in range(w)]

# 收紧掩码，消除黑边光晕
if ERODE:
    m2 = mask[:]
    for y in range(h):
        for x in range(w):
            i = y * w + x
            if not mask[i]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h) or not mask[ny * w + nx]:
                    m2[i] = 0
                    break
    # 只收缩不消除主体
    if sum(m2) > sum(mask) * 0.5:
        mask = m2

a = Image.new("L", (w, h))
a.putdata([255 if m else 0 for m in mask])
if BLUR:
    a = a.filter(ImageFilter.GaussianBlur(BLUR))
    a = a.point(lambda v: 0 if v < 40 else (255 if v > 215 else v))

out = im.copy()
out.putalpha(a)
bbox = a.getbbox()
print("size", im.size, "bbox", bbox, "kept px", sum(mask))
out.save(OUT)
print("saved", OUT, os.path.getsize(OUT), "bytes")
