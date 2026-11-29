# -*- coding: utf-8 -*-
"""
=============================================================
  团子桌宠 v1.5 · 礼物功能共享模块（Windows / macOS 通用）
=============================================================
  - PALETTE      基础 24 色调色板
  - GiftCanvas   画布模型（PIL 像素画板 + 笔画记录 / 撤销 / 清除）
  - classify     本地形状识别（类别 + 主色 + 颜色清单）
  - GiftCabin    礼物舱存储（PNG + gifts.json）
  - ai_name_gift 把礼物特征描述给聊天模型，让团子起名收礼
  平台层只需负责：把鼠标事件喂给画布、把 compose_ui 的画面贴到窗口上。
"""

import json
import math
import os
import time

from PIL import Image, ImageDraw, ImageFont

# 基础 24 色（名字 + RGB）
PALETTE = [
    ("红", (230, 50, 50)), ("橙", (250, 140, 30)), ("黄", (250, 210, 40)),
    ("草绿", (120, 190, 60)), ("绿", (30, 150, 70)), ("青", (40, 190, 190)),
    ("天蓝", (90, 160, 250)), ("蓝", (50, 70, 220)), ("紫", (150, 80, 220)),
    ("玫红", (225, 60, 140)), ("粉", (255, 150, 190)), ("桃", (255, 180, 150)),
    ("金黄", (240, 180, 70)), ("米黄", (250, 235, 180)), ("棕", (140, 95, 55)),
    ("深棕", (95, 60, 35)), ("深红", (160, 35, 35)), ("薄荷", (150, 230, 200)),
    ("薰衣草", (195, 175, 245)), ("灰", (150, 150, 150)), ("深灰", (95, 95, 95)),
    ("浅灰", (210, 210, 210)), ("白", (245, 245, 245)), ("黑", (35, 35, 35)),
]

CANVAS_W = 256
CANVAS_H = 256
BRUSH = 6
PAL_COLS = 8
SWATCH = 26
BTN_W, BTN_H = 62, 30
BTN_LABELS = ["撤销", "清除", "送出", "关掉"]


# =============================================================
#  画布模型
# =============================================================
class GiftCanvas:
    def __init__(self, w=CANVAS_W, h=CANVAS_H, bg=(255, 255, 255, 255),
                 brush=BRUSH):
        self.w, self.h = w, h
        self.bg = bg
        self.brush = brush
        self.color = PALETTE[0][1]
        self.img = Image.new("RGBA", (w, h), bg)
        self.strokes = []          # 每笔 = (颜色, [(x,y)...])，撤销用
        self._cur = None           # 当前笔画的点列表

    # ---------- 笔画 ----------
    def stroke_start(self, x, y):
        # v1.6.4：每笔记录自己的颜色，撤销重绘才正确
        self._cur = (self.color, [(int(x), int(y))])

    def stroke_move(self, x, y):
        if self._cur is None:
            self.stroke_start(x, y)
            return
        _col, pts = self._cur
        p0 = pts[-1]
        p1 = (int(x), int(y))
        if max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1])) < 2:
            return
        d = ImageDraw.Draw(self.img)
        d.line([p0, p1], fill=self.color, width=self.brush)
        d.ellipse([p1[0] - self.brush // 2, p1[1] - self.brush // 2,
                   p1[0] + self.brush // 2, p1[1] + self.brush // 2],
                  fill=self.color)
        pts.append(p1)

    def stroke_end(self):
        if self._cur:
            col, pts = self._cur
            if len(pts) == 1:      # 单击也要落一个点，和撤销重绘保持一致
                d = ImageDraw.Draw(self.img)
                d.ellipse([pts[0][0] - self.brush // 2,
                           pts[0][1] - self.brush // 2,
                           pts[0][0] + self.brush // 2,
                           pts[0][1] + self.brush // 2],
                          fill=col)
            self.strokes.append(self._cur)
            self._cur = None

    def undo(self):
        if not self.strokes:
            return
        self.strokes.pop()
        self.img = Image.new("RGBA", (self.w, self.h), self.bg)
        d = ImageDraw.Draw(self.img)
        for col, pts in self.strokes:
            if len(pts) == 1:
                d.ellipse([pts[0][0] - self.brush // 2,
                           pts[0][1] - self.brush // 2,
                           pts[0][0] + self.brush // 2,
                           pts[0][1] + self.brush // 2],
                          fill=col)
            else:
                d.line(pts, fill=col, width=self.brush, joint="curve")

    def clear(self):
        self.strokes = []
        self._cur = None
        self.img = Image.new("RGBA", (self.w, self.h), self.bg)

    # ---------- 识别用数据 ----------
    def ink_pixels(self):
        """非背景像素列表 [(x,y,r,g,b)]。

        阈值 8：白色画笔（245）与纯白画布差 10，必须算墨点，
        否则用白笔画的东西全被当成背景。
        """
        px = self.img.load()
        bg = self.bg
        ink = []
        for y in range(self.h):
            for x in range(self.w):
                p = px[x, y]
                if p[3] > 0 and (abs(p[0] - bg[0]) > 8 or abs(p[1] - bg[1]) > 8
                                 or abs(p[2] - bg[2]) > 8):
                    ink.append((x, y, p[0], p[1], p[2]))
        return ink


# =============================================================
#  形状识别（纯 PIL，不依赖 numpy）
# =============================================================
def _nearest_color(rgb):
    best, bd = PALETTE[0], 1 << 30
    for name, c in PALETTE:
        d = (c[0] - rgb[0]) ** 2 + (c[1] - rgb[1]) ** 2 + (c[2] - rgb[2]) ** 2
        if d < bd:
            bd, best = d, (name, c)
    return best[0]


def _components(mask, w, h):
    seen = [[False] * w for _ in range(h)]
    comps = []
    for y in range(h):
        for x in range(w):
            if mask[y][x] and not seen[y][x]:
                stack, size = [(x, y)], 0
                seen[y][x] = True
                while stack:
                    cx, cy = stack.pop()
                    size += 1
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
                comps.append(size)
    return comps


def _rdp(points, eps):
    """Ramer–Douglas–Peucker 折线简化（闭合多边形）。"""
    if len(points) < 3:
        return points

    def dist(p, a, b):
        if a == b:
            return math.hypot(p[0] - a[0], p[1] - a[1])
        abx, aby = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((p[0] - a[0]) * abx + (p[1] - a[1]) * aby)
                      / (abx * abx + aby * aby)))
        return math.hypot(p[0] - a[0] - t * abx, p[1] - a[1] - t * aby)

    def rec(pts):
        dmax, idx = 0.0, -1
        a, b = pts[0], pts[-1]
        for i in range(1, len(pts) - 1):
            d = dist(pts[i], a, b)
            if d > dmax:
                dmax, idx = d, i
        if dmax > eps and idx > 0:
            return rec(pts[:idx + 1])[:-1] + rec(pts[idx:])
        return [pts[0], pts[-1]]

    closed = points + [points[0]]
    return _prune_collinear(rec(closed)[:-1])


def _prune_collinear(pts):
    """去掉「直线上的假顶点」：角度排序会在边的中点处断开，
    例如正方形边缘中点的夹角是 180°，不算真角点。"""
    if len(pts) < 3:
        return pts
    out = []
    n = len(pts)
    for i in range(n):
        a, b, c = pts[(i - 1) % n], pts[i], pts[(i + 1) % n]
        v1 = (a[0] - b[0], a[1] - b[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        d1 = math.hypot(*v1)
        d2 = math.hypot(*v2)
        if d1 < 1e-6 or d2 < 1e-6:
            continue
        cosv = (v1[0] * v2[0] + v1[1] * v2[1]) / (d1 * d2)
        if cosv < -0.94:          # 夹角 > 160° 视为直线
            continue
        out.append(b)
    return out


def classify(img_or_canvas):
    """识别画作 → dict：category / category_cn / colors / dominant / comps。

    category: empty | candies | heart | snake | star | circle | square
              | rect | triangle | doodle
    """
    canvas = img_or_canvas if isinstance(img_or_canvas, GiftCanvas) else None
    if canvas is None:
        raise TypeError("需要 GiftCanvas")
    ink = canvas.ink_pixels()

    res = {"category": "empty", "category_cn": "白纸一张", "colors": [],
           "dominant": "白色", "comps": 0}
    if not ink:
        return res

    w, h = canvas.w, canvas.h
    mask = [[False] * w for _ in range(h)]
    xs = [p[0] for p in ink]
    ys = [p[1] for p in ink]
    for x, y, *_ in ink:
        mask[y][x] = True
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bw, bh = max(1, x1 - x0 + 1), max(1, y1 - y0 + 1)
    aspect = bw / bh
    fill = len(ink) / max(1, bw * bh)

    # —— 颜色统计 ——
    counts = {}
    for p in ink:
        name = _nearest_color((p[2], p[3], p[4]))
        counts[name] = counts.get(name, 0) + 1
    colors = sorted(counts, key=lambda k: -counts[k])
    res["colors"] = colors[:5]
    res["dominant"] = colors[0]

    # —— 连通域 ——
    comps = _components(mask, w, h)
    res["comps"] = len(comps)

    # —— 轮廓 → 顶点数（先降采样到每边最多 128）——
    step = max(1, max(w, h) // 128)
    contour = set()
    for y in range(0, h, step):
        for x in range(0, w, step):
            if not mask[y][x]:
                continue
            for nx, ny in ((x + step, y), (x - step, y), (x, y + step), (x, y - step)):
                if not (0 <= nx < w and 0 <= ny < h) or not mask[ny][nx]:
                    contour.add((x, y))
                    break
    vertices = 0
    if len(contour) >= 3:
        cx = sum(p[0] for p in contour) / len(contour)
        cy = sum(p[1] for p in contour) / len(contour)
        ordered = sorted(contour, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
        if len(ordered) > 400:          # 抽样防爆栈
            ordered = ordered[::len(ordered) // 400 + 1]
        vertices = len(_rdp(ordered, eps=max(2.5, max(w, h) * 0.015)))

    # —— 圆润度（用轮廓点而非全部墨点：实心圆的墨点分布天然不均匀）——
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rr = []
    for x, y in contour:
        rr.append(math.hypot((x - cx) / max(1, bw / 2), (y - cy) / max(1, bh / 2)))
    if rr:                             # 全画布涂满时轮廓为空，不能除零
        mean = sum(rr) / len(rr)
        var = sum((r - mean) ** 2 for r in rr) / len(rr)
        roundness = math.sqrt(var) / max(0.05, mean)
    else:
        roundness = 1.0

    # —— 左右对称度 ——
    sym = 0
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            mx = x1 - (x - x0)
            if mask[y][x] and mask[y][mx]:
                sym += 1
    symmetry = sym / len(ink)

    # —— 爱心特征：顶部宽、底部窄、中央有凹口 ——
    top_rows = mask[y0:y0 + max(1, bh // 3)]
    bot_rows = mask[y0 + max(1, 2 * bh // 3):y1 + 1]
    top_w = sum(1 for row in top_rows for v in row if v)
    bot_w = sum(1 for row in bot_rows for v in row if v)
    mid_x = (x0 + x1) // 2
    dip = any(not mask[y][mid_x] for y in range(y0, y0 + max(1, bh // 4)))

    # —— 分类规则 ——
    cat = "doodle"
    if len(comps) >= 4:
        cat = "candies"
    elif symmetry > 0.62 and 0.55 <= aspect <= 1.5 and dip and top_w > bot_w * 1.15:
        cat = "heart"
    elif aspect > 2.2:
        cat = "snake"
    elif vertices >= 25 and roundness < 0.30:
        cat = "circle"              # 描边圆：轮廓顶点极多且很圆润
    elif vertices <= 4 and fill <= 0.55:
        cat = "triangle"
    elif vertices <= 4:
        cat = ("square" if aspect < 1.6 else "rect")
    elif vertices >= 7 and fill < 0.55:
        cat = "star"
    elif roundness < 0.30 and 0.6 <= aspect <= 1.35:
        cat = "circle"
    elif vertices >= 7:
        cat = "star"
    elif roundness < 0.34:
        cat = "circle"

    res["category"] = cat
    res["category_cn"] = {
        "empty": "白纸一张", "candies": "好多颗小糖果", "heart": "一颗爱心",
        "snake": "一条长长的东西", "star": "一颗闪闪的星星",
        "circle": "圆圆的小东西", "square": "方方正正的小饼干",
        "rect": "一块长方形的礼物", "triangle": "尖尖的小三角",
        "doodle": "一幅神秘的涂鸦",
    }[cat]
    return res


# =============================================================
#  AI 起名（把特征描述交给聊天模型，让团子猜）
# =============================================================
GIFT_AI_SYSTEM = (
    "你是「团子」，一只呆萌的糯米团子小猫桌宠。主人用画板画了一个礼物送给你。\n"
    "你会先谢谢主人，再给礼物起一个可爱的名字（可以夸张地猜它是什么），"
    "最后开心地收下。回复 25 字以内，说中文，不要引号、不要 Markdown。"
)


def ai_name_gift(chat_fn, category_cn, colors):
    """chat_fn(messages, **kw) -> (ok, text)。失败返回 None。"""
    prompt = ("主人在画板上画了一个礼物：形状看起来像「%s」，"
              "用了这些颜色：%s。请以团子的口吻猜猜这是什么礼物、"
              "给它起名并收下。" % (category_cn, "、".join(colors) or "看不清"))
    try:
        ok, reply = chat_fn([{"role": "system", "content": GIFT_AI_SYSTEM},
                             {"role": "user", "content": prompt}],
                            temperature=1.0, max_tokens=60, retries=1)
        return reply if ok and reply else None
    except Exception:
        return None


def local_name(category_cn, dominant):
    return "「%s的%s」" % (dominant, category_cn)


# =============================================================
#  礼物舱存储
# =============================================================
class GiftCabin:
    def __init__(self, data_dir):
        self.dir = os.path.join(data_dir, "gifts")
        self.index_file = os.path.join(self.dir, "gifts.json")
        self.items = []
        try:
            with open(self.index_file, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, list):
                self.items = d
        except Exception:
            pass

    def add(self, img, category, label, colors):
        """保存一张礼物 PNG 并登记。"""
        os.makedirs(self.dir, exist_ok=True)
        base = "gift_%s" % time.strftime("%Y%m%d_%H%M%S")
        fname = base + ".png"
        path = os.path.join(self.dir, fname)
        n = 1
        while os.path.exists(path):
            n += 1
            fname = "%s_%d.png" % (base, n)   # 基础名只算一次，避免跨秒跳号
            path = os.path.join(self.dir, fname)
        img.save(path)
        item = {"file": os.path.basename(path), "t": time.time(),
                "category": category, "label": label, "colors": colors}
        self.items.append(item)
        self._save()
        return item

    def _save(self):
        try:
            with open(self.index_file, "w", encoding="utf-8") as f:
                json.dump(self.items, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load(self, fname):
        try:
            return Image.open(os.path.join(self.dir, fname)).convert("RGBA")
        except Exception:
            return None


# =============================================================
#  界面合成（两个平台共用同一套画板 UI 的像素布局）
# =============================================================
UI_PAD = 10
UI_W = CANVAS_W + UI_PAD * 2
UI_H = (CANVAS_H + UI_PAD + 3 * SWATCH + 4 * 6 + UI_PAD + BTN_H + UI_PAD)


def _font(size):
    try:
        import platform
        cands = []
        if platform.system() == "Darwin":
            cands += ["/System/Library/Fonts/PingFang.ttc",
                      "/System/Library/Fonts/STHeiti Light.ttc"]
        windir = os.environ.get("WINDIR", r"C:\Windows")
        cands += [os.path.join(windir, "Fonts", "msyh.ttc"),
                  os.path.join(windir, "Fonts", "simhei.ttf"),
                  "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
                  # Linux 常见 CJK 字体兜底
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                  "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                  "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"]
        for p in cands:
            if p and os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    continue
    except Exception:
        pass
    return ImageFont.load_default()


def canvas_rect():
    return (UI_PAD, UI_PAD, UI_PAD + CANVAS_W, UI_PAD + CANVAS_H)


def palette_rects():
    y0 = UI_PAD + CANVAS_H + UI_PAD
    rects = []
    for i in range(len(PALETTE)):
        col, row = i % PAL_COLS, i // PAL_COLS
        x = UI_PAD + col * (SWATCH + 4)
        y = y0 + row * (SWATCH + 4)
        rects.append((x, y, x + SWATCH, y + SWATCH))
    return rects


def button_rects():
    y = UI_H - UI_PAD - BTN_H
    rects = []
    for i in range(4):
        x = UI_PAD + i * (BTN_W + 8)
        rects.append((x, y, x + BTN_W, y + BTN_H))
    return rects


def compose_ui(canvas, sel_idx=None, send_busy=False):
    """把画布 + 调色板 + 按钮合成一张 UI 图。"""
    img = Image.new("RGBA", (UI_W, UI_H), (252, 250, 246, 255))
    d = ImageDraw.Draw(img)
    font = _font(14)
    small = _font(11)

    # 画布区（白底 + 边框）
    x0, y0, x1, y1 = canvas_rect()
    img.paste(canvas.img, (x0, y0))
    d.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], outline=(180, 170, 155, 255))

    # 调色板
    for i, r in enumerate(palette_rects()):
        name, c = PALETTE[i]
        d.rounded_rectangle([r[0], r[1], r[2], r[3]], radius=5,
                            fill=c + (255,),
                            outline=(60, 55, 50, 255) if i == sel_idx else (0, 0, 0, 60),
                            width=2 if i == sel_idx else 1)
    # 按钮
    for i, r in enumerate(button_rects()):
        label = BTN_LABELS[i]
        busy = send_busy and label == "送出"
        fillc = (200, 195, 185, 255) if busy else (255, 255, 255, 255)
        d.rounded_rectangle([r[0], r[1], r[2], r[3]], radius=8, fill=fillc,
                            outline=(120, 110, 100, 255))
        text = "送出中…" if busy else label
        if font:
            bb = d.textbbox((0, 0), text, font=font)
            tw = bb[2] - bb[0]
            d.text(((r[0] + r[2]) / 2 - tw / 2 - bb[0],
                    (r[1] + r[3]) / 2 - 9), text, font=font, fill=(70, 62, 54, 255))
    return img


def hit_test(x, y):
    """命中测试 → (kind, payload)：
    kind: canvas / color / undo / clear / send / close / None"""
    if x is None or y is None:
        return (None, None)
    x0, y0, x1, y1 = canvas_rect()
    if x0 <= x <= x1 and y0 <= y <= y1:
        return ("canvas", None)
    for i, r in enumerate(palette_rects()):
        if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return ("color", i)
    for i, r in enumerate(button_rects()):
        if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return (["undo", "clear", "send", "close"][i], None)
    return (None, None)


# =============================================================
#  礼物舱画廊合成
# =============================================================
GAL_COLS = 3
GAL_ROWS = 4
THUMB = 96
GAL_W = GAL_COLS * THUMB + (GAL_COLS + 1) * 12
GAL_H = GAL_ROWS * (THUMB + 34) + (GAL_ROWS + 1) * 8 + 44


def compose_gallery(cabin, page=0):
    """page 从 0 开始，每页 GAL_COLS*GAL_ROWS 个。"""
    per = GAL_COLS * GAL_ROWS
    total_pages = max(1, (len(cabin.items) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    img = Image.new("RGBA", (GAL_W, GAL_H), (250, 248, 243, 255))
    d = ImageDraw.Draw(img)
    font = _font(13)
    small = _font(10)
    d.text((12, 10), "团子的礼物舱（%d 件礼物）" % len(cabin.items),
           font=font, fill=(90, 78, 66, 255))
    d.text((GAL_W - 12, 12), "第 %d / %d 页" % (page + 1, total_pages),
           font=font, fill=(120, 110, 100, 255), anchor="ra")
    items = cabin.items[::-1][page * per:(page + 1) * per]
    for i, it in enumerate(items):
        col, row = i % GAL_COLS, i // GAL_COLS
        x = 12 + col * (THUMB + 12)
        y = 40 + row * (THUMB + 34 + 8)
        thumb = cabin.load(it.get("file", ""))
        if thumb is None:
            thumb = Image.new("RGBA", (THUMB, THUMB), (235, 232, 225, 255))
        else:
            thumb.thumbnail((THUMB, THUMB), Image.LANCZOS)
        img.paste(thumb, (x + (THUMB - thumb.width) // 2,
                          y + (THUMB - thumb.height) // 2))
        d.rectangle([x - 1, y - 1, x + THUMB + 1, y + THUMB + 1],
                    outline=(180, 170, 155, 255))
        label = str(it.get("label", ""))[:10]
        if small:
            d.text((x + THUMB // 2, y + THUMB + 6), label, font=small,
                   fill=(110, 98, 86, 255), anchor="mm")
    # 翻页 + 关闭按钮
    by = GAL_H - 34
    d.rounded_rectangle([12, by, 96, by + 26], radius=8,
                        fill=(255, 255, 255, 255), outline=(120, 110, 100, 255))
    d.text((54, by + 13), "上一页", font=font, fill=(70, 62, 54, 255), anchor="mm")
    cx0 = GAL_W // 2 - 40
    d.rounded_rectangle([cx0, by, cx0 + 80, by + 26], radius=8,
                        fill=(255, 240, 240, 255), outline=(200, 130, 120, 255))
    d.text((GAL_W // 2, by + 13), "关闭", font=font, fill=(170, 70, 60, 255),
           anchor="mm")
    d.rounded_rectangle([GAL_W - 96, by, GAL_W - 12, by + 26], radius=8,
                        fill=(255, 255, 255, 255), outline=(120, 110, 100, 255))
    d.text((GAL_W - 54, by + 13), "下一页", font=font, fill=(70, 62, 54, 255),
           anchor="mm")
    return img, page, total_pages


def gallery_hit(x, y, h=None):
    """h 参数保留兼容旧调用；x 范围用 GAL_W（曾误用 h 导致关闭/下一页死区）。"""
    by = GAL_H - 34
    if by <= y <= by + 26:
        if 12 <= x <= 96:
            return "prev"
        if GAL_W - 96 <= x <= GAL_W - 12:
            return "next"
        if GAL_W // 2 - 40 <= x <= GAL_W // 2 + 40:
            return "close"
    return None
