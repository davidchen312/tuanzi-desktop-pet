# -*- coding: utf-8 -*-
"""
=============================================================
  团子桌宠 v1.10.0 · 共享扩展模块（macOS / Windows 通用）
=============================================================
  只依赖 Pillow + 标准库，不碰任何平台 API，方便两端共用：

    · 表情包导出：把当前状态的猫 + 台词合成一张带白边的 PNG
    · 主动开口：按时间段 / 状态挑一句该说的话，带冷却与免打扰
    · 自制皮肤：导入用户自己的图片当猫皮肤，自动裁切与归一化
    · 月度陪伴报告：把一个月的陪伴数据画成一张可分享的卡片
    · 多人房间小游戏：赛跑 / 接鱼干，房间内状态同步 + 结算

  设计原则：所有「纯计算」都放在这里，平台层只负责取图、上屏、
  发网络包，两端行为才会一致。
=============================================================
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
import re
import threading
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

APP_VERSION = "2.8.21"

# =============================================================
#  通用小工具
# =============================================================

_FONT_CACHE = {}

# (文件路径, TTC 索引) —— 索引不同对应不同字重。
# 注意：不能只按字体「名字」去找文件，macOS 上 PingFang 在受限路径下
# 打不开、Hiragino 的粗体藏在 ttc 第 2 个索引，容易整块落到
# Arial Bold 这类没有中文字形的字体上，渲染出来是一片方框。
_FONT_CANDIDATES = [
    # —— 粗体 ——
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),   # W6 粗
    ("/System/Library/Fonts/STHeiti Medium.ttc", 1),     # 黑体简中 Medium
    ("C:/Windows/Fonts/msyhbd.ttc", 0),                  # 微软雅黑 Bold
    ("C:/Windows/Fonts/simhei.ttf", 0),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    # —— 常规 ——
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),   # W3
    ("/System/Library/Fonts/STHeiti Light.ttc", 1),      # 黑体简中 Light
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 0),
    ("C:/Windows/Fonts/msyh.ttc", 0),                    # 微软雅黑
    ("C:/Windows/Fonts/simsun.ttc", 0),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
]


def _font_has_cjk(font) -> bool:
    """检测字体是否真的有中文字形。

    做法：把一个常用汉字和一个几乎不可能被收录的私用区码位分别渲染，
    两者位图完全一致就说明汉字被当成了 .notdef（方框）。
    """
    try:
        glyph = font.getmask("中")
        ref = font.getmask("")
        if glyph.size != ref.size:
            return True
        return bytes(glyph) != bytes(ref)
    except Exception:
        return False


def load_font(size: int, bold: bool = False):
    """跨平台找一个能显示中文的字体；找不到就退回 PIL 默认位图字体。

    优先在粗体候选里找带中文字形的，实在没有再退回常规候选，
    最后才放弃——宁可粗一点，也不要出现方框字。
    """
    key = (int(size), bool(bold))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    cands = list(_FONT_CANDIDATES)
    if not bold:
        cands = cands[len(_FONT_CANDIDATES) // 2:] + \
            cands[:len(_FONT_CANDIDATES) // 2]

    font = None
    for path, index in cands:
        if not path or not os.path.exists(path):
            continue
        try:
            f = ImageFont.truetype(path, int(size), index=index)
        except Exception:
            try:
                f = ImageFont.truetype(path, int(size))
            except Exception:
                continue
        if _font_has_cjk(f):
            font = f
            break
        if font is None:
            font = f        # 留作最后兜底
    if font is None:
        try:
            font = ImageFont.load_default()
        except Exception:
            font = None
    _FONT_CACHE[key] = font
    return font


def text_width(draw, text: str, font) -> int:
    try:
        box = draw.textbbox((0, 0), text, font=font)
        return int(box[2] - box[0])
    except Exception:
        return int(len(text) * 8)


def wrap_text(draw, text: str, font, max_w: int) -> list:
    """按像素宽度折行，中文逐字、英文按词，尽量不断词。"""
    lines = []
    for raw in str(text or "").split("\n"):
        if not raw:
            lines.append("")
            continue
        cur = ""
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == " " and cur:
                # 英文单词：尽量整词换行
                nxt = raw[i + 1:i + 12]
                m = re.match(r"[A-Za-z0-9'\-]+", nxt)
                if m:
                    word = m.group(0)
                    probe = cur + " " + word
                    if text_width(draw, probe, font) > max_w and cur:
                        lines.append(cur)
                        cur = word
                        i += 1 + len(word)
                        continue
            probe = cur + ch
            if text_width(draw, probe, font) > max_w and cur:
                lines.append(cur)
                cur = ch
            else:
                cur = probe
            i += 1
        lines.append(cur)
    return lines


def save_png(img: Image.Image, path: str) -> bool:
    """存 PNG（自动建目录）。失败返回 False，不抛异常。"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img.save(path, "PNG")
        return True
    except Exception:
        return False


def sticker_dir() -> str:
    """表情包导出目录：~/Pictures/团子表情包/。"""
    return os.path.join(os.path.expanduser("~"), "Pictures", "团子表情包")


# =============================================================
#  表情包导出
# =============================================================
#  按心情给的默认台词：没有正在显示的聊天内容时用它
MOOD_STICKER_LINES = {
    "开心": ["今天也很喜欢你呀！", "摸我摸我～", "小鱼干还有吗？"],
    "平静": ["在的，随时叫我。", "今天也要加油哦。", "窗外的云好像棉花糖。"],
    "委屈": ["刚刚是不是忽略我了…", "抱一下好不好。", "我等了你很久了。"],
    "饿慌": ["肚子在打鼓了…", "有吃的吗？求求了。", "再不吃我要饿扁啦。"],
    "困困": ["zzz…让我眯一会儿…", "眼睛睁不开了。", "困…困…"],
    "专注": ["别打扰我，我在冲刺。", "差一点就到了！", "这局必须赢。"],
}

# 状态 → 额外台词（优先级高于心情）
STATE_STICKER_LINES = {
    "asleep": ["呼…呼…呼…", "别吵，做梦呢。", "毛毯盖好了，别动我。"],
    "hungry": ["饿…饿扁了…", "有没有小鱼干！"],
    "petting": ["呼噜呼噜～", "再摸一下嘛。", "舒服到眯眼。"],
    "hopping": ["跳高高！", "嘿咻！", "看我飞！"],
    "walking": ["散步中，别拦我。", "去外面逛一圈。"],
    "guest": ["有客人来啦！", "客人好，喵～"],
}


def sticker_caption(core_state: dict) -> str:
    """挑一句适合做表情包台词的话。

    core_state 至少包含 mood；可选 chat（当前气泡）、asleep、hungry 等。
    优先用当前正在显示的聊天内容，其次用状态台词，最后退回心情台词。
    """
    chat = str((core_state or {}).get("chat") or "").strip()
    if chat:
        # 太长的句子截断，避免表情包排版被撑爆
        return chat if len(chat) <= 30 else chat[:29] + "…"

    flags = []
    st = core_state or {}
    if st.get("asleep"):
        flags.append("asleep")
    if st.get("hungry"):
        flags.append("hungry")
    if st.get("petting"):
        flags.append("petting")
    if st.get("hopping"):
        flags.append("hopping")
    if st.get("walking"):
        flags.append("walking")
    if st.get("guest"):
        flags.append("guest")
    for key in flags:
        pool = STATE_STICKER_LINES.get(key)
        if pool:
            return random.choice(pool)

    mood = str(st.get("mood") or "平静")
    pool = MOOD_STICKER_LINES.get(mood) or MOOD_STICKER_LINES["平静"]
    return random.choice(pool)


def make_sticker(cat_img: Image.Image, caption: str,
                 size: int = 320) -> Image.Image:
    """把猫图 + 台词合成一张表情包：白底圆角卡 + 猫 + 底部台词条。

    cat_img  : RGBA 猫图（已上好色）
    caption  : 台词文字
    返回     : RGBA 的 PIL.Image
    """
    size = max(160, int(size))
    cat = cat_img.convert("RGBA")
    # 猫在卡片里的高度（卡片固定为正方形，方便分享时排版整齐）
    cat_h = int(size * 0.60)
    cat_w = max(1, int(cat.width * cat_h / max(1, cat.height)))
    if cat_w > size - 16:
        cat_w = size - 16
        cat_h = max(1, int(cat.height * cat_w / max(1, cat.width)))
    cat = cat.resize((cat_w, cat_h), Image.LANCZOS)

    font = load_font(max(13, int(size * 0.075)), bold=False)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = wrap_text(draw, caption, font, size - 40)[:3]
    line_h = int(size * 0.10)
    text_h = line_h * len(lines)

    pad = int(size * 0.055)
    card_w = size
    card_h = size                      # 正方形卡片
    # 台词区在猫下方留白里，垂直居中
    text_top = pad + cat_h + int(size * 0.06)
    text_top = min(text_top, card_h - text_h - pad)

    card = Image.new("RGBA", (card_w, card_h), (255, 255, 255, 255))
    d = ImageDraw.Draw(card)
    radius = int(size * 0.09)
    # 淡淡的描边 + 柔和投影感：画一层浅灰再压一层白
    d.rounded_rectangle([0, 0, card_w - 1, card_h - 1],
                        radius=radius, fill=(246, 244, 240, 255),
                        outline=(226, 220, 210, 255), width=2)

    cx = (card_w - cat_w) // 2
    cy = pad
    card.alpha_composite(cat, (cx, cy))

    # 猫脚下的小阴影
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse([cx + cat_w // 6, cy + cat_h - 5,
                cx + cat_w - cat_w // 6, cy + cat_h + 3],
               fill=(90, 80, 70, 46))
    sh = sh.filter(ImageFilter.GaussianBlur(3))
    card.alpha_composite(sh)

    ty = text_top
    for i, line in enumerate(lines):
        tw = text_width(d, line, font)
        d.text(((card_w - tw) // 2, ty + i * line_h), line,
               font=font, fill=(66, 58, 52, 255))
    return card


def sticker_filename(name: str = "团子") -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe = "".join(ch for ch in str(name or "团子")
                    if ch not in '\\/:*?"<>|').strip() or "团子"
    return "%s-%s.png" % (safe, stamp)


# =============================================================
#  主动开口
# =============================================================
#  每条规则：id / 判断函数需要的字段 / 台词池 / 冷却秒数
PROACTIVE_RULES = [
    {
        "id": "morning",
        "lines": [
            "早啊，今天也一起加油吧。",
            "早上好～我等你好久啦。",
            "新的一天，先喝口水？",
            "醒啦醒啦！今天想做点什么？",
        ],
        "cooldown": 6 * 3600,
    },
    {
        "id": "friday_night",
        "lines": [
            "周五晚上啦，这周辛苦了吧。",
            "这周过得怎么样？跟我说说嘛。",
            "周末要到了，想做什么？",
        ],
        "cooldown": 8 * 3600,
    },
    {
        "id": "late_night",
        "lines": [
            "很晚了，早点睡好不好。",
            "熬夜对身体不好哦，剩下的明天再说。",
            "我有点困了，你也早点休息吧。",
        ],
        "cooldown": 6 * 3600,
    },
    {
        "id": "idle_sedentary",
        "lines": [
            "坐好久了吧，起来走两步？",
            "喝口水再继续也不迟。",
            "肩膀是不是有点酸了，扭一扭？",
        ],
        "cooldown": 45 * 60,
    },
    {
        "id": "long_absent",
        "lines": [
            "你终于回来了！",
            "好久没见到你了，有点想你了。",
            "我一直在这里哦。",
        ],
        "cooldown": 4 * 3600,
    },
    {
        "id": "hungry",
        "lines": [
            "我有点饿了……",
            "肚子在打鼓了，喂我一口好不好。",
        ],
        "cooldown": 50 * 60,
    },
    {
        "id": "bored",
        "lines": [
            "有点无聊……陪我玩会儿？",
            "戳我一下嘛，我保证不烦。",
        ],
        "cooldown": 40 * 60,
    },
    {
        "id": "milestone",
        "lines": [
            "我们在一起好久啦，感觉真好。",
            "又陪你走过一段时间啦，谢谢你。",
        ],
        "cooldown": 24 * 3600,
    },
]


def proactive_rule_matches(rule_id: str, ctx: dict) -> bool:
    """判断某条主动开口规则当前是否成立。ctx 由平台层组装。"""
    now = float(ctx.get("now") or time.time())
    hour = int(ctx.get("hour") or time.localtime(now).tm_hour)
    weekday = int(ctx.get("weekday") or time.localtime(now).tm_wday)
    idle = float(ctx.get("idle_seconds") or 0)
    absent = float(ctx.get("absent_seconds") or 0)
    hungry = bool(ctx.get("hungry"))
    asleep = bool(ctx.get("asleep"))
    focus = bool(ctx.get("focus_active"))
    if asleep or focus:
        return False

    if rule_id == "morning":
        return 7 <= hour < 11
    if rule_id == "friday_night":
        return weekday == 4 and hour >= 21
    if rule_id == "late_night":
        return hour >= 23 or hour < 2
    if rule_id == "idle_sedentary":
        return idle >= 40 * 60
    if rule_id == "long_absent":
        return absent >= 6 * 3600
    if rule_id == "hungry":
        return hungry
    if rule_id == "bored":
        return idle >= 15 * 60 and not hungry
    if rule_id == "milestone":
        return int(ctx.get("days_together") or 0) > 0 and \
            int(ctx.get("days_together") or 0) % 30 == 0
    return False


def pick_proactive_line(ctx: dict, last_used: dict) -> str:
    """挑一句主动开口的话；返回空字符串表示现在不该说话。

    last_used: {rule_id: 上次说的时间戳}，用于冷却。
    命中时会把规则 id 写回 ctx["rule_id"]，方便调用方记录冷却。
    """
    now = float(ctx.get("now") or time.time())
    candidates = []
    for rule in PROACTIVE_RULES:
        rid = rule["id"]
        if not proactive_rule_matches(rid, ctx):
            continue
        used = float((last_used or {}).get(rid) or 0)
        if now - used < float(rule.get("cooldown") or 3600):
            continue
        candidates.append(rule)
    if not candidates:
        return ""
    # 优先选更贴合当下状态的规则：饥饿 > 久坐 > 其它
    priority = {"hungry": 0, "idle_sedentary": 1, "bored": 2,
                "long_absent": 3, "milestone": 4, "morning": 5,
                "friday_night": 6, "late_night": 7}
    candidates.sort(key=lambda r: priority.get(r["id"], 9))
    rule = candidates[0]
    try:
        ctx["rule_id"] = rule["id"]
    except Exception:
        pass
    return random.choice(rule["lines"])


# =============================================================
#  自制皮肤
# =============================================================
CUSTOM_SKIN_DIR_NAME = "custom_skins"


def custom_skin_dir(data_dir: str) -> str:
    return os.path.join(data_dir, CUSTOM_SKIN_DIR_NAME)


def import_custom_skin(src_path: str, data_dir: str,
                        name: str = "") -> tuple:
    """把一张图片导入成自制皮肤。

    返回 (ok, name_or_error)。成功时名字形如「我的猫」/「我的猫2」。
    导入的图片会被裁掉透明边、等比缩放并保存到数据目录，
    之后即使原图删了也能正常显示。
    """
    try:
        if not src_path or not os.path.isfile(src_path):
            return False, "找不到这张图片"
        img = Image.open(src_path).convert("RGBA")
        if img.width < 8 or img.height < 8:
            return False, "图片太小了（至少 8×8）"
        # 裁掉四周完全透明的区域
        bbox = img.getbbox()
        if bbox:
            img = img.crop(bbox)
        # 限制最大边长，避免超大图撑爆内存
        max_side = 1024
        if max(img.width, img.height) > max_side:
            r = max_side / float(max(img.width, img.height))
            img = img.resize((max(1, int(img.width * r)),
                              max(1, int(img.height * r))), Image.LANCZOS)

        out_dir = custom_skin_dir(data_dir)
        os.makedirs(out_dir, exist_ok=True)
        base = "".join(ch for ch in (name or "我的猫")
                       if ch not in '\\/:*?"<>|').strip() or "我的猫"
        # 同名加序号，避免覆盖
        final = base
        idx = 2
        while os.path.exists(os.path.join(out_dir, final + ".png")):
            final = "%s%d" % (base, idx)
            idx += 1
        path = os.path.join(out_dir, final + ".png")
        img.save(path, "PNG")
        return True, final
    except Exception as e:
        return False, "导入失败：%s" % e


def list_custom_skins(data_dir: str) -> dict:
    """列出已导入的自制皮肤：{名字: 图片绝对路径}。"""
    out = {}
    d = custom_skin_dir(data_dir)
    try:
        for fn in sorted(os.listdir(d)):
            if not fn.lower().endswith(".png"):
                continue
            path = os.path.join(d, fn)
            if os.path.isfile(path):
                out[fn[:-4]] = path
    except Exception:
        pass
    return out


def delete_custom_skin(name: str, data_dir: str) -> bool:
    d = custom_skin_dir(data_dir)
    path = os.path.join(d, str(name) + ".png")
    try:
        if os.path.isfile(path):
            os.remove(path)
            return True
    except Exception:
        pass
    return False


# =============================================================
#  月度陪伴报告
# =============================================================
MOOD_BARS = {
    "开心": (236, 173, 66),
    "平静": (128, 176, 214),
    "委屈": (176, 150, 214),
    "饿慌": (226, 118, 96),
    "困困": (150, 168, 190),
    "专注": (104, 196, 160),
}


def collect_month_data(journal: list, stats: dict, days_together: int,
                       name: str, skin: str,
                       now: float = None) -> dict:
    """汇总最近 30 天的陪伴数据。

    journal : 心情日记条目列表
    stats   : 统计计数
    返回可直接喂给 render_month_card 的 dict
    """
    now = float(now or time.time())
    since = now - 30 * 86400
    entries = [e for e in (journal or [])
               if isinstance(e, dict)
               and float(e.get("t", 0) or 0) >= since]
    moods = []
    for e in entries:
        m = e.get("mood")
        if isinstance(m, (int, float)):
            moods.append(int(m))
    tags = {}
    for e in entries:
        for t in (e.get("tags") or []):
            tags[t] = tags.get(t, 0) + 1

    days = {}
    for e in entries:
        try:
            d = time.strftime("%m-%d", time.localtime(float(e.get("t", 0))))
        except Exception:
            d = "--"
        days[d] = days.get(d, 0) + 1

    avg_mood = int(sum(moods) / len(moods)) if moods else 0
    if len(moods) >= 4:
        half = len(moods) // 2
        first = sum(moods[:half]) / max(1, half)
        last = sum(moods[-half:]) / max(1, half)
        trend = "在变好" if last > first + 5 else \
            ("有点下滑" if last < first - 5 else "挺平稳")
    else:
        trend = "样本还太少"

    top_tags = sorted(tags.items(), key=lambda kv: kv[1], reverse=True)[:5]
    st = stats or {}
    return {
        "name": name or "团子",
        "skin": skin or "原色",
        "days_together": int(days_together or 0),
        "month_chats": len(entries),
        "active_days": len(days),
        "avg_mood": avg_mood,
        "trend": trend,
        "feeds": int(st.get("feeds", 0) or 0),
        "pets": int(st.get("pets", 0) or 0),
        "plays": int(st.get("plays", 0) or 0),
        "focus_minutes": int(st.get("focus_minutes", 0) or 0),
        "water_cups": int(st.get("water_cups", 0) or 0),
        "checkins": int(st.get("checkins", 0) or 0),
        "top_tags": top_tags,
        "generated": time.strftime("%Y-%m-%d", time.localtime(now)),
    }


def render_month_card(data: dict, width: int = 640) -> Image.Image:
    """把陪伴数据画成一张竖版卡片 PNG。"""
    width = max(360, int(width))
    h = width * 4 // 3
    card = Image.new("RGBA", (width, h), (255, 250, 244, 255))
    d = ImageDraw.Draw(card)

    # 背景渐层（用横条模拟，不依赖渐变 API）
    top = (255, 246, 232)
    bottom = (250, 240, 236)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (width, y)],
               fill=(int(top[0] + (bottom[0] - top[0]) * t),
                     int(top[1] + (bottom[1] - top[1]) * t),
                     int(top[2] + (bottom[2] - top[2]) * t), 255))

    m = int(width * 0.09)
    f_title = load_font(int(width * 0.085), bold=True)
    f_sub = load_font(int(width * 0.048))
    f_big = load_font(int(width * 0.19), bold=True)
    f_lab = load_font(int(width * 0.042))
    f_val = load_font(int(width * 0.052), bold=True)
    f_small = load_font(int(width * 0.036))

    # 标题
    d.text((m, m), "你和团子的 %d 天" % data.get("days_together", 0),
           font=f_title, fill=(72, 56, 46, 255))
    d.text((m, m + int(width * 0.10)),
           "%s · %s · %s" % (data.get("name", "团子"),
                              data.get("skin", "原色"),
                              data.get("generated", "")),
           font=f_sub, fill=(140, 118, 102, 255))

    # 主数字：聊天次数
    y = m + int(width * 0.21)
    d.text((m, y), "这 30 天你找我聊了",
           font=f_lab, fill=(150, 128, 112, 255))
    d.text((m, y + int(width * 0.05)), str(data.get("month_chats", 0)),
           font=f_big, fill=(226, 116, 84, 255))
    bw = text_width(d, str(data.get("month_chats", 0)), f_big)
    d.text((m + bw + int(width * 0.05), y + int(width * 0.13)),
           "次", font=f_sub, fill=(150, 128, 112, 255))
    d.text((m, y + int(width * 0.26)),
           "分布在 %d 天里 · 平均心情 %d 分（%s）"
           % (data.get("active_days", 0), data.get("avg_mood", 0),
              data.get("trend", "")),
           font=f_small, fill=(140, 118, 102, 255))

    # 分隔线
    ly = y + int(width * 0.33)
    d.line([(m, ly), (width - m, ly)], fill=(228, 214, 202, 255), width=2)

    # 四宫格指标
    grid_top = ly + int(width * 0.05)
    cell_w = (width - m * 2) / 2
    cell_h = int(width * 0.155)
    metrics = [
        ("摸摸头", "%d 次" % data.get("pets", 0)),
        ("喂饭", "%d 次" % data.get("feeds", 0)),
        ("一起专注", "%d 分钟" % data.get("focus_minutes", 0)),
        ("喝水打卡", "%d 杯" % data.get("water_cups", 0)),
    ]
    for i, (lab, val) in enumerate(metrics):
        gx = m + (i % 2) * cell_w
        gy = grid_top + (i // 2) * cell_h
        d.rounded_rectangle([gx + 6, gy, gx + cell_w - 12, gy + cell_h - 10],
                            radius=int(width * 0.03),
                            fill=(255, 255, 255, 190),
                            outline=(240, 228, 216, 255), width=1)
        d.text((gx + int(width * 0.05), gy + int(width * 0.035)),
               lab, font=f_lab, fill=(150, 128, 112, 255))
        d.text((gx + int(width * 0.05), gy + int(width * 0.075)),
               val, font=f_val, fill=(84, 66, 56, 255))

    # 常聊话题
    tags = data.get("top_tags") or []
    ty = grid_top + cell_h * 2 + int(width * 0.03)
    d.text((m, ty), "常聊的话题", font=f_lab, fill=(150, 128, 112, 255))
    if tags:
        tx = m
        ty += int(width * 0.065)          # 标题占一行，往下让开
        tag_h = int(width * 0.05)
        for t, c in tags:
            label = "%s ×%d" % (t, c)
            tw = text_width(d, label, f_small)
            if tx + tw + 20 > width - m:
                tx = m                      # 换行：左边距归位
                ty += tag_h + int(width * 0.015)
            d.rounded_rectangle([tx, ty, tx + tw + 20, ty + tag_h],
                                radius=int(width * 0.02),
                                fill=(246, 226, 210, 255))
            d.text((tx + 10, ty + int(width * 0.011)), label,
                   font=f_small, fill=(150, 96, 74, 255))
            tx += tw + 30
    else:
        d.text((m + int(width * 0.02), ty + int(width * 0.065)),
               "这个月还没聊够，下次多陪我说说话吧。",
               font=f_small, fill=(150, 128, 112, 255))

    # 底部落款
    d.text((m, h - m - int(width * 0.05)),
           "团子桌宠 · 陪伴档案", font=f_small, fill=(178, 156, 140, 255))
    return card


def month_report_lines(data: dict) -> list:
    """月报的纯文本版（气泡里直接显示）。"""
    lines = ["—— 你和团子的 %d 天 ——" % data.get("days_together", 0)]
    lines.append("这 30 天你找我聊了 %d 次，分布在 %d 天。"
                 % (data.get("month_chats", 0), data.get("active_days", 0)))
    lines.append("平均心情分 %d / 100（%s）"
                 % (data.get("avg_mood", 0), data.get("trend", "样本还太少")))
    lines.append("摸摸头 %d 次 · 喂饭 %d 次 · 一起专注 %d 分钟 · 喝水 %d 杯"
                 % (data.get("pets", 0), data.get("feeds", 0),
                    data.get("focus_minutes", 0), data.get("water_cups", 0)))
    tags = data.get("top_tags") or []
    if tags:
        lines.append("常聊的话题：" + "、".join("%s×%d" % (t, c)
                                            for t, c in tags))
    else:
        lines.append("这个月还没聊够，下次多陪我说说话吧。")
    lines.append("卡片已经存到「图片/团子陪伴报告」了，可以分享给朋友～")
    return lines


# =============================================================
#  多人房间小游戏
# =============================================================
#  两种玩法：
#    race  —— 赛跑：定时内谁跑得远谁赢，玩家点一下冲刺
#    catch —— 接鱼干：鱼干从上往下掉，接住多的赢
GAME_TYPES = ("race", "catch")
GAME_ROUND_SECONDS = 30


# v1.15.2：把皮肤名换算成游戏里代表色。
# 桌面上猫的颜色 = 底图平均色 × 皮肤倍率（见各平台 _tinted）；
# 游戏里的小球是纯色圆，没法叠底图，所以用同一套公式取代表色，
# 让伙伴/自己在不同皮肤下一眼能分清（否则全用默认橙色，全是橙球）。
SKIN_BASE_RGB = (161, 157, 144)   # assets/cat.png 不透明像素平均色


def skin_color(skin, skin_table, fallback=(255, 150, 90)):
    """皮肤名 → 游戏里用的 RGB 代表色。

    skin_table: {皮肤名: (rm, gm, bm)} —— 平台层的 SKINS / 皮肤倍率 dict。
    自制皮肤 / 未知皮肤没有倍率，退回 fallback（通常传 pet_color）。
    """
    mult = None
    try:
        mult = skin_table.get(skin)
    except Exception:
        pass
    if not mult:
        return tuple(fallback)
    return tuple(min(255, int(SKIN_BASE_RGB[i] * mult[i])) for i in range(3))


class RoomGame:
    """房间小游戏的本地状态机。

    平台层负责：
      · 收到远端消息时调用 apply_remote()
      · 每帧调用 update(dt) 推进本地动画
      · 把 state() 发出去
    所有判定都在这里做，保证两端结果一致。
    """

    def __init__(self, game_type: str = "race", self_id: str = "",
                 self_name: str = "团子", self_color=(255, 150, 90)):
        self.type = game_type if game_type in GAME_TYPES else "race"
        self.self_id = str(self_id or "")
        self.self_name = str(self_name or "团子")
        self.self_color = tuple(self_color or (255, 150, 90))
        self.active = False
        self.ended = False
        self.started_at = 0.0
        self.duration = GAME_ROUND_SECONDS
        self.players = {}          # id -> {name, color, dist, score, x, ready}
        self.fishes = []           # 接鱼干：场上掉落的鱼干
        self.leader_id = ""
        self.result_text = ""
        self._next_fish = 0.0
        self._fish_seq = 0
        self._boost_cd = 0.0
        # v1.15.0：本地 AI 伙伴（在场的猫），不参与网络同步。
        self._ai_ids = set()       # 哪些 pid 是本地 AI 伙伴
        self._ai_state = {}        # pid -> {next_boost}

    # ---------- 生命周期 ----------
    def start(self, now: float, players=None, companions=None):
        self.active = True
        self.ended = False
        self.started_at = float(now)
        self.result_text = ""
        self.fishes = []
        self._next_fish = now + 0.6
        self._fish_seq = 0
        self._boost_cd = 0.0
        self.players = {}
        self._ai_ids = set()
        self._ai_state = {}
        self._ensure_player(self.self_id, self.self_name, self.self_color)
        for p in (players or []):
            self._ensure_player(str(p.get("id", "")), str(p.get("name", "团子")),
                                tuple(p.get("color", (255, 150, 90))))
        # v1.15.0：把在场的伙伴作为本地 AI 玩家拉进来一起玩
        for c in (companions or []):
            self.add_companion(c, now=now)
        self.leader_id = self.self_id

    def _ensure_player(self, pid, name, color):
        if not pid:
            return None
        if pid not in self.players:
            self.players[pid] = {"id": pid, "name": name or "团子",
                                 "color": list(color or (255, 150, 90)),
                                 "dist": 0.0, "score": 0, "x": 0.5,
                                 "boost": 0.0}
        return self.players[pid]

    def add_player(self, pid, name, color, now=None):
        if self.active and not self.ended:
            self._ensure_player(pid, name, color)
            self._broadcast_players()

    # ---------- v1.15.0：本地 AI 伙伴玩家 ----------
    #
    # 伙伴和主团子在同一台机器上（macOS 同进程、Windows 同机跨进程），
    # 它们没法像远端玩家那样真的发网络包来操作。做法是：开局时把在场的
    # 伙伴作为「本地 AI 玩家」加进 players，由 update() 每帧替它们操作
    # （赛跑自动冲刺、接鱼干自动追鱼）。这些玩家不进 state() 的网络快照，
    # 免得和另一端各自生成的 AI 玩家 id 撞车、互相覆盖。

    def add_companion(self, companion: dict, now=None) -> str:
        """加入一只本地 AI 伙伴，返回它的玩家 id。

        companion: {"id": 稳定id, "name": 名字, "color": (r,g,b)}
        """
        if not isinstance(companion, dict):
            return ""
        pid = "pet-" + str(companion.get("id") or companion.get("name") or "")
        if pid == "pet-" or pid == self.self_id:
            return ""
        color = tuple(companion.get("color", (255, 150, 90)) or (255, 150, 90))
        self._ensure_player(pid, str(companion.get("name") or "伙伴"), color)
        self._ai_ids.add(pid)
        self._ai_state[pid] = {"next_boost": float(now or 0) + random.uniform(0.4, 1.6)}
        return pid

    def _drive_companions(self, now: float, dt: float):
        """每帧替本地 AI 伙伴做操作。"""
        if not self._ai_ids or not self.active or self.ended:
            return
        for pid in list(self._ai_ids):
            p = self.players.get(pid)
            if not p:
                continue
            if self.type == "race":
                # 赛跑：到点了就自动冲刺（比真人手速略慢，给玩家赢面）
                st = self._ai_state.get(pid) or {}
                if now >= st.get("next_boost", 0):
                    p["boost"] = 1.0
                    st["next_boost"] = now + random.uniform(1.8, 3.2)
                    self._ai_state[pid] = st
            else:
                # 接鱼干：追最近的鱼，带点手抖别百发百中
                target = None
                best_y = -1.0
                for f in self.fishes:
                    if f.get("alive") and f.get("y", 0) > best_y:
                        best_y, target = f.get("y", 0), f
                if target is not None:
                    cur = float(p.get("x", 0.5))
                    tx = float(target.get("x", 0.5))
                    # 加点随机瞄准误差，再限制每帧移动速度
                    tx += random.uniform(-0.05, 0.05)
                    step = 1.4 * dt
                    p["x"] = cur + max(-step, min(step, tx - cur))
                    p["x"] = max(0.0, min(1.0, p["x"]))

    def remove_player(self, pid):
        self.players.pop(str(pid), None)
        if self.leader_id == pid:
            self.leader_id = self._current_leader()

    def _broadcast_players(self):
        # 由平台层覆写：把玩家列表同步给房间
        pass

    def stop(self):
        self.active = False
        self.ended = False
        self.fishes = []

    # ---------- 玩家动作 ----------
    def boost(self, now: float) -> bool:
        """赛跑：点一下冲刺。"""
        if not self.active or self.type != "race":
            return False
        me = self.players.get(self.self_id)
        if not me:
            return False
        if now < self._boost_cd:
            return False
        self._boost_cd = now + 1.2
        me["boost"] = 1.0
        return True

    def move(self, x: float):
        """接鱼干：横向移动（0~1）。"""
        if not self.active or self.type != "catch":
            return
        me = self.players.get(self.self_id)
        if not me:
            return
        me["x"] = max(0.0, min(1.0, float(x)))

    # ---------- 每帧推进 ----------
    def update(self, now: float, dt: float):
        if not self.active or self.ended:
            return
        elapsed = now - self.started_at
        if elapsed >= self.duration:
            self._finish()
            return
        # v1.15.0：先替本地伙伴操作，再走统一的速度/碰撞判定
        self._drive_companions(now, dt)
        if self.type == "race":
            for p in self.players.values():
                if p.get("boost", 0) > 0:
                    p["boost"] = max(0.0, p["boost"] - dt * 2.2)
                speed = 46.0 * (1.0 + 0.55 * p["boost"])
                p["dist"] = p.get("dist", 0.0) + speed * dt
            self.leader_id = self._current_leader()
        else:
            self._update_catch(now, dt)

    def _update_catch(self, now, dt):
        # 生成新鱼干
        if now >= self._next_fish:
            self._fish_seq += 1
            self.fishes.append({
                "id": self._fish_seq,
                "x": random.uniform(0.08, 0.92),
                "y": 0.0,
                "vy": random.uniform(0.16, 0.26),
                "alive": True,
            })
            self._next_fish = now + random.uniform(0.85, 1.5)
        # 下落 + 碰撞
        for f in self.fishes:
            if not f.get("alive"):
                continue
            f["y"] += f["vy"] * dt
            if f["y"] >= 0.92:
                f["alive"] = False
                continue
            for p in self.players.values():
                if abs(p.get("x", 0.5) - f["x"]) < 0.11:
                    f["alive"] = False
                    p["score"] = p.get("score", 0) + 1
                    break
        self.fishes = [f for f in self.fishes if f.get("alive")]
        self.leader_id = self._current_leader()

    def _current_leader(self) -> str:
        if not self.players:
            return ""
        if self.type == "race":
            return max(self.players.values(),
                       key=lambda p: p.get("dist", 0)).get("id", "")
        return max(self.players.values(),
                   key=lambda p: p.get("score", 0)).get("id", "")

    def _finish(self):
        self.ended = True
        self.active = False
        if not self.players:
            self.result_text = "本局没人参赛。"
            return
        if self.type == "race":
            key = lambda p: p.get("dist", 0)
            unit = "米"
        else:
            key = lambda p: p.get("score", 0)
            unit = "条"
        ranked = sorted(self.players.values(), key=key, reverse=True)
        top = ranked[0]
        val = key(top)
        if self.type == "race":
            self.result_text = "🏆 %s 以 %.1f %s 拿下第一！" % (
                top["name"], val, unit)
        else:
            self.result_text = "🏆 %s 接住 %d %s鱼干，赢啦！" % (
                top["name"], val, unit)
        if len(ranked) > 1:
            self.result_text += "（第二名：%s）" % ranked[1]["name"]

    # ---------- 网络同步 ----------
    def state(self) -> dict:
        """给远端看的状态快照。"""
        return {
            "t": "game_state",
            "g": self.type,
            "id": self.self_id,
            "active": self.active and not self.ended,
            "ended": self.ended,
            "elapsed": round(time.time() - self.started_at, 2)
            if self.started_at else 0,
            "duration": self.duration,
            "players": [
                {"id": p["id"], "name": p["name"], "color": p["color"],
                 "dist": round(p.get("dist", 0.0), 1),
                 "score": p.get("score", 0),
                 "x": round(p.get("x", 0.5), 3)}
                for p in self.players.values()
                # v1.15.0：本地 AI 伙伴不上网，避免两端 id 撞车互相覆盖
                if p["id"] not in self._ai_ids
            ],
            "fishes": [
                {"id": f["id"], "x": round(f["x"], 3),
                 "y": round(f["y"], 3)}
                for f in self.fishes
            ],
            "leader": self.leader_id,
            "result": self.result_text,
        }

    def apply_remote(self, msg: dict):
        """吃远端发来的状态，覆盖本地对应字段。"""
        if not isinstance(msg, dict):
            return
        gt = str(msg.get("g") or "")
        if gt and gt != self.type:
            return
        if msg.get("ended"):
            self.ended = True
            self.active = False
            self.result_text = str(msg.get("result") or self.result_text)
        # v1.10.0 修正：game_join 消息只有单个玩家的信息，
        # 也要把人并进玩家表，否则房间里的其他人根本不会出现在画面上
        if msg.get("t") == "game_join":
            pid = str(msg.get("id", ""))
            if pid and pid != self.self_id:
                self._ensure_player(pid, str(msg.get("name", "团子")),
                                    tuple(msg.get("color", (255, 150, 90))))
            return
        # v1.10.0：远端玩家的操作（接鱼干的横向移动）
        if msg.get("t") == "game_act":
            if msg.get("a") == "move":
                rec = self.players.get(str(msg.get("id", "")))
                if rec:
                    rec["x"] = float(msg.get("x", rec.get("x", 0.5)))
            return
        for p in (msg.get("players") or []):
            pid = str(p.get("id", ""))
            # v1.15.0：跳过本地 AI 伙伴，防止远端旧快照覆盖本地状态
            if not pid or pid == self.self_id or pid in self._ai_ids:
                continue
            rec = self._ensure_player(pid, str(p.get("name", "团子")),
                                       tuple(p.get("color", (255, 150, 90))))
            rec["dist"] = float(p.get("dist", rec.get("dist", 0.0)))
            rec["score"] = int(p.get("score", rec.get("score", 0)))
            rec["x"] = float(p.get("x", rec.get("x", 0.5)))
        # 远端鱼干：以 id 为键合并
        remote = {}
        for f in (msg.get("fishes") or []):
            remote[int(f.get("id", 0))] = f
        if remote:
            mine = {f["id"]: f for f in self.fishes}
            for fid, f in remote.items():
                if fid in mine:
                    mine[fid]["x"] = float(f.get("x", mine[fid]["x"]))
                    mine[fid]["y"] = float(f.get("y", mine[fid]["y"]))
                else:
                    self.fishes.append({"id": fid,
                                         "x": float(f.get("x", 0.5)),
                                         "y": float(f.get("y", 0.0)),
                                         "vy": 0.2, "alive": True})
        leader = str(msg.get("leader") or "")
        if leader:
            self.leader_id = leader

    def join_msg(self) -> dict:
        return {"t": "game_join", "g": self.type, "id": self.self_id,
                "name": self.self_name, "color": list(self.self_color)}

    def start_msg(self) -> dict:
        return {"t": "game_start", "g": self.type, "id": self.self_id,
                "players": [
                    {"id": p["id"], "name": p["name"], "color": p["color"]}
                    for p in self.players.values()
                    # v1.15.0：本地 AI 伙伴不发给远端，避免显示成冻结的幽灵玩家
                    if p["id"] not in self._ai_ids
                ]}


# =============================================================
#  游戏画面绘制（两端共用，画在同一张 PIL 图上）
# =============================================================

def draw_game_scene(game: RoomGame, width: int, height: int,
                    cat_img: Image.Image = None,
                    players: dict = None,
                    self_id: str = "") -> Image.Image:
    """画一帧游戏画面。

    players : {pid: PIL.Image} 每个玩家的猫图（缺省画色块）
    self_id: 当前玩家的 id，只给自己画猫图，其余画色块，避免都长得一样
    """
    canvas = Image.new("RGBA", (width, height), (250, 246, 240, 255))
    d = ImageDraw.Draw(canvas)
    f_lab = load_font(max(12, int(height * 0.055)), bold=True)
    f_small = load_font(max(11, int(height * 0.042)))

    # 地面
    ground_y = int(height * 0.80)
    d.rectangle([0, ground_y, width, height], fill=(238, 228, 214, 255))
    d.line([(0, ground_y), (width, ground_y)], fill=(214, 200, 184, 255),
           width=2)

    if game.type == "race":
        max_dist = max([p.get("dist", 0) for p in game.players.values()] + [1.0])
        lane_w = width / max(1, len(game.players))
        for i, p in enumerate(game.players.values()):
            cx = int(lane_w * (i + 0.5))
            frac = min(1.0, p.get("dist", 0) / max_dist)
            # v1.15.1 修：色块必须落在自己的赛道里（加 i*lane_w）。
            # 原公式只按进度算 x、不分道，多人时所有色块叠在第一道，
            # 后画的盖住先画的 —— 表现就是「伙伴不显示」。
            x = int(i * lane_w + lane_w * 0.1 + (lane_w * 0.8) * frac)
            # 领先者的色块别被画面边缘裁掉
            r_keep = int(height * 0.09)
            x = max(r_keep, min(width - r_keep, x))
            color = tuple(p.get("color", (255, 150, 90))) + (255,)
            is_me = (p["id"] == self_id)
            if is_me and cat_img is not None:
                img = cat_img.convert("RGBA")
                th = int(height * 0.26)
                tw = max(1, int(img.width * th / max(1, img.height)))
                img = img.resize((tw, th), Image.LANCZOS)
                canvas.alpha_composite(img, (x - tw // 2, ground_y - th))
            else:
                d.ellipse([x - r_keep, ground_y - r_keep * 2,
                           x + r_keep, ground_y], fill=color)
            # 名字和距离上下分开排，避免叠字
            name = p["name"] + ("（我）" if is_me else "")
            name_y = int(height * 0.085)
            dist_y = name_y + int(height * 0.058)
            nw = text_width(d, name, f_small)
            d.text((cx - nw // 2, name_y), name, font=f_small,
                   fill=(90, 74, 64, 255))
            dist_txt = "%.1f 米" % p.get("dist", 0)
            dw = text_width(d, dist_txt, f_small)
            d.text((cx - dw // 2, dist_y), dist_txt, font=f_small,
                   fill=(150, 126, 108, 255))
            if p["id"] == game.leader_id:
                lead = "领先"
                lw = text_width(d, lead, f_small)
                d.text((cx - lw // 2, int(height * 0.028)), lead,
                       font=f_small, fill=(226, 116, 84, 255))
    else:
        # 接鱼干：鱼干从上往下掉
        for f in game.fishes:
            fx = int(f["x"] * width)
            fy = int(f["y"] * height)
            r = max(4, int(height * 0.028))
            d.ellipse([fx - r, fy - r * 2, fx + r, fy + r],
                      fill=(240, 178, 60, 255))
            d.polygon([(fx - r, fy), (fx + r, fy),
                       (fx, fy + int(r * 1.6))], fill=(232, 162, 48, 255))
        for p in game.players.values():
            px = int(p.get("x", 0.5) * width)
            pw = int(width * 0.09)
            ph = int(height * 0.075)
            color = tuple(p.get("color", (255, 150, 90))) + (255,)
            is_me = (p["id"] == self_id)
            d.rounded_rectangle([px - pw // 2, ground_y - ph,
                                 px + pw // 2, ground_y + 4],
                                radius=6, fill=color)
            if is_me and cat_img is not None:
                img = cat_img.convert("RGBA")
                th = int(height * 0.20)
                tw = max(1, int(img.width * th / max(1, img.height)))
                img = img.resize((tw, th), Image.LANCZOS)
                canvas.alpha_composite(img, (px - tw // 2, ground_y - ph - th))
            label = "%s %d" % (p["name"], p.get("score", 0))
            lw = text_width(d, label, f_small)
            d.text((px - lw // 2, int(height * 0.085)), label,
                   font=f_small, fill=(90, 74, 64, 255))

    # 顶部提示
    if game.ended and game.result_text:
        tw = text_width(d, game.result_text, f_lab)
        d.rounded_rectangle([(width - tw) // 2 - 16, int(height * 0.02),
                             (width + tw) // 2 + 16,
                             int(height * 0.02) + int(height * 0.085)],
                            radius=10, fill=(255, 255, 255, 225))
        d.text(((width - tw) // 2, int(height * 0.02) + int(height * 0.018)),
               game.result_text, font=f_lab, fill=(214, 104, 74, 255))
    elif game.active:
        elapsed = int(max(0, game.duration - (time.time() - game.started_at)))
        tip = ("点一下冲刺！" if game.type == "race" else "左右移动接鱼干！")
        tip_txt = "%s  剩余 %d 秒" % (tip, elapsed)
        tw = text_width(d, tip_txt, f_small)
        d.text((width - tw - int(width * 0.04), int(height * 0.02)),
               tip_txt, font=f_small, fill=(140, 118, 102, 255))
    return canvas


# =============================================================
#  v1.11.0：更新检查
# =============================================================
#  启动时后台查一次 GitHub 最新 release，有新版就在猫头顶冒个气泡。
#  检查失败（离线 / 限流）一律静默，不打扰用户。
#  本地会记住上次检查时间，一天最多查一次（GitHub 未认证限速 60 次/小时）。

# 两个平台各自的发布仓库 —— 检查更新时要查对应平台的 release
REPO_WINDOWS = "davidchen312/tuanzi-desktop-pet"
REPO_MACOS = "davidchen312/tuanzi-desk-pet"

LATEST_API = "https://api.github.com/repos/%s/releases/latest"

# 本地状态文件：记录上次检查时间与上次见到的版本
STATE_DIR_NAME = "DeskCatPet"
STATE_FILE_NAME = "update_check.json"

# 检查间隔：一天一次足够了，发版频率远低于此
CHECK_INTERVAL = 24 * 3600

# 网络超时（秒）—— 设短一点，不值得为更新检查让用户等太久
NET_TIMEOUT = 8


# =============================================================
#  版本号比较
# =============================================================

def parse_version(text):
    """把 'v1.10.0' / '1.10.0' / '1.10.0-beta' 解析成可比较的元组。

    返回 (主, 次, 修订) 的整数元组；解析不出来返回 None。
    """
    if not text:
        return None
    m = re.match(r"^\s*v?(\d+)\.(\d+)\.(\d+)", str(text))
    if not m:
        return None
    try:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except (TypeError, ValueError):
        return None


def is_newer(candidate, current):
    """candidate 是否比 current 新。

    任何一个解析失败都返回 False —— 宁可漏报也不误报。
    """
    a = parse_version(candidate)
    b = parse_version(current)
    if a is None or b is None:
        return False
    return a > b


# =============================================================
#  本地状态（记住上次检查时间）
# =============================================================

def _state_path(data_dir):
    """更新检查状态文件路径。"""
    if data_dir:
        return os.path.join(data_dir, STATE_FILE_NAME)
    home = os.path.expanduser("~")
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    else:
        base = os.path.join(home, "Library", "Application Support")
    return os.path.join(base, STATE_DIR_NAME, STATE_FILE_NAME)


def read_state(data_dir):
    """读本地状态；读不到就返回空 dict。"""
    try:
        with open(_state_path(data_dir), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_state(data_dir, data):
    """写本地状态；失败静默（这只是个优化，不该因此打扰用户）。"""
    path = _state_path(data_dir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def should_check(data_dir, force=False):
    """是否该检查更新。

    force=True 时无视间隔（右键手动点「检查更新」用）。
    """
    if force:
        return True
    st = read_state(data_dir)
    last = st.get("last_check", 0)
    try:
        last = float(last)
    except (TypeError, ValueError):
        last = 0
    return (time.time() - last) >= CHECK_INTERVAL


# =============================================================
#  网络访问
# =============================================================

def _build_ssl_context():
    """构造一个带系统根证书的 SSL context。

    为什么需要这个：
        某些 Python 安装（尤其是从源码编译或用 Homebrew 装的）不带根证书包，
        urlopen 会抛 CERTIFICATE_VERIFY_FAILED。这在开发机上很常见。

    这里按顺序找：
        1. Python 自带的 certifi（如果装了）
        2. 常见的系统根证书路径（macOS / Linux / Windows）
        3. 都没有 -> 返回 None，走系统默认（可能仍然失败，但那是用户环境的真实状况）

    重要：**绝不设置 verify_mode = CERT_NONE**。
        那会让中间人攻击成为可能，为了一个「有没有新版本」的功能不值得。
        找不到证书时宁可连不上，也不降级到不验证。
    """
    import ssl

    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass

    candidates = [
        "/etc/ssl/cert.pem",            # macOS / Alpine
        "/etc/ssl/certs/ca-certificates.crt",   # Debian / Ubuntu
        "/etc/pki/tls/certs/ca-bundle.crt",     # RHEL / CentOS
        "/etc/ssl/ca-bundle.pem",
        "/usr/local/etc/openssl/cert.pem",      # Homebrew OpenSSL
        "/opt/homebrew/etc/openssl@3/cert.pem",
        r"C:\Program Files\Git\mingw64\etc\ssl\certs\ca-bundle.crt",
        r"C:\Program Files\Git\usr\ssl\certs\ca-bundle.crt",
    ]
    for path in candidates:
        try:
            if os.path.exists(path):
                return ssl.create_default_context(cafile=path)
        except Exception:
            continue
    return None


def fetch_latest_release(repo, timeout=NET_TIMEOUT):
    """查 GitHub 最新 release。

    返回 dict：
        成功 -> {"ok": True, "version": "v1.11.0", "url": "...", "name": "..."}
        失败 -> {"ok": False, "error": "..."}
    任何异常都会被吞掉并转成 error 字段 —— 调用方不该因此崩。
    """
    import urllib.request
    import urllib.error

    url = LATEST_API % repo
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "TuanziDeskPet",
    })

    ctx = None
    try:
        ctx = _build_ssl_context()
    except Exception:
        ctx = None

    try:
        if ctx is not None:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read()
        else:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
    except urllib.error.HTTPError as e:
        # 403 多半是未认证被限流；404 是仓库/tag 不对
        if e.code == 403:
            return {"ok": False, "error": "被 GitHub 限流了（60 次/小时），稍后再试"}
        if e.code == 404:
            return {"ok": False, "error": "没找到对应的发布页"}
        return {"ok": False, "error": "GitHub 返回 %d" % e.code}
    except Exception as e:
        # 离线 / DNS 抽风 / 超时 —— 一律静默
        return {"ok": False, "error": "连不上 GitHub"}

    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return {"ok": False, "error": "GitHub 返回的数据看不懂"}

    tag = (data.get("tag_name") or "").strip()
    if not tag:
        return {"ok": False, "error": "发布页里没有版本号"}
    return {
        "ok": True,
        "version": tag,
        "url": data.get("html_url") or "",
        "name": data.get("name") or tag,
        "prerelease": bool(data.get("prerelease")),
        # v2.7.5：带上资产清单，供 UI 一键更新挑包下载
        "assets": [{"name": a.get("name") or "", "size": int(a.get("size") or 0),
                    "digest": a.get("digest") or "",
                    "url": a.get("browser_download_url") or ""}
                   for a in (data.get("assets") or [])],
    }


# =============================================================
#  后台检查
# =============================================================

class UpdateChecker:
    """后台检查更新的小工具。

    用法：
        checker = UpdateChecker(repo, current_version, data_dir)
        checker.start()            # 后台线程去查
        ...
        res = checker.result       # 主循环随时读，不会阻塞
    """

    def __init__(self, repo, current_version, data_dir, timeout=NET_TIMEOUT):
        self.repo = repo
        self.current_version = current_version
        self.data_dir = data_dir
        self.timeout = timeout
        self.result = None          # None=还没查完；否则是 fetch 的返回值
        self._thread = None
        self._lock = threading.Lock()

    def start(self, force=False):
        """启动后台检查（幂等：已经在跑就不重复启动）。"""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            if not should_check(self.data_dir, force=force):
                return False
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
            return True

    def _run(self):
        res = fetch_latest_release(self.repo, timeout=self.timeout)
        with self._lock:
            self.result = res
        # 只有成功才更新时间戳 —— 失败了下次还能重试
        st = read_state(self.data_dir)
        st["last_check"] = time.time()
        if res.get("ok"):
            st["last_seen_version"] = res.get("version", "")
        write_state(self.data_dir, st)

    def latest_newer(self):
        """如果查到了比当前更新的版本，返回它；否则返回 None。

        注意：prerelease 不算更新 —— 用户不该被测试版打扰。
        """
        res = self.result
        if not res or not res.get("ok"):
            return None
        if res.get("prerelease"):
            return None
        if is_newer(res.get("version"), self.current_version):
            return res
        return None


def update_notice(result, current_version):
    """把检查结果变成一句给用户看的话。

    result 可以是 fetch_latest_release 的返回值，也可以是 None。
    返回 (要不要提示, 提示文字)。
    """
    if not result:
        return False, ""
    if not result.get("ok"):
        return True, "检查更新失败：%s" % result.get("error", "未知原因")
    ver = result.get("version", "")
    if is_newer(ver, current_version):
        return True, "发现新版本 %s 啦！去 GitHub 下载吧～" % ver
    return True, "已经是最新版啦（%s）" % ver


# =============================================================
#  v1.11.0：伙伴（召唤多只团子一起玩）
# =============================================================
# 主团子可以召唤若干只「伙伴」——每只伙伴是同一只猫换个皮肤，
# 有自己的窗口、自己的存档、自己的小情绪。
# 伙伴之间互不打扰，各自在桌面上散步、说话、被你摸摸。
#
# 本模块只放纯逻辑（选皮肤、算存档路径、管伙伴名单），
# 真正的窗口创建在平台层（macOS = pet_mac.py 的 Qt 窗口）。

PARTNER_DIR_NAME = "partners"
# v1.11.0：上限从 5 提到 8。摆放改用网格（每行若干只），
# 否则沿对角线排会让相邻伙伴的窗口重叠 72%，挤成一堆点不中。
MAX_PARTNERS = 16   # v2.7.12：从 10 提到 16，网格摆放可容纳更多伙伴

# v2.8.18：原版独立伙伴（Win 原生六只，Mac 端同步实现）。
# 与 Qt 内置伙伴（皮肤/人格面具）并存但存档隔离：
# 原版用 partners/{APP_ID}/state.json 子目录，Qt 用 partners/{skin}.json + roster.json。
ORIGINAL_PARTNER_SKINS = (
    ("xiaolv", "小绿", "绿色小恐龙", "XiaoLvDesktopPet"),
    ("dahu", "大虎", "虎式坦克", "DaHuDesktopPet"),
    ("xiaomao", "小耄", "橘猫团子", "XiaoMaoDesktopPet"),
    ("xiaoxue", "小雪", "雪白小恐龙", "XiaoXueDesktopPet"),
    ("xiaoju", "小橘", "橘猫", "XiaoJuDesktopPet"),
    ("xiaozi", "小紫", "紫色小坦克", "XiaoZiDesktopPet"),
)


def original_partner_state_file(data_dir: str, app_id: str) -> str:
    """原版伙伴存档路径：partners/{APP_ID}/state.json（双端一致）。"""
    return os.path.join(partners_dir(str(data_dir)), str(app_id), "state.json")

# =============================================================
#  v2.7.12：系统模式（儿童 / 青年 / 心理疾病 / 老年）
#  与 ai_mode（聊天/学习/天气…）正交：系统模式决定「能用哪些功能」，
#  ai_mode 决定「用什么口吻说话」。默认青年模式，功能全开。
# =============================================================
LIFE_MODE_ORDER = ("child", "youth", "mental", "elder")
LIFE_MODE_LABELS = {
    "child": "儿童模式",
    "youth": "青年模式",
    "mental": "心理疾病模式",
    "elder": "老年模式",
}
LIFE_MODE_DESC = {
    "child": "安全陪伴：关闭联网聊天、AI 设置、串门、夜间打盹与工坊分享码，仅保留本地陪伴与互动。",
    "youth": "完整功能：所有玩法都开放。",
    "mental": "低刺激陪伴：关闭番茄钟、签到连续天数、小游戏、串门与主动弹话，保留温柔聊天和伙伴。",
    "elder": "简洁陪伴：关闭小游戏、串门、工坊、里世界与 AI 设置，气泡字更大，保留伙伴。",
}
# 功能键 → 给主人看的中文名（菜单/按钮禁用时的提示）
LIFE_MODE_FEATURE_LABELS = {
    "ai_chat": "联网聊天与 AI 模式",
    "ai_settings": "AI 设置",
    "net_room": "串门与暗号房间",
    "night_stay": "夜间打盹",
    "workshop": "创作工坊与分享码",
    "games": "房间小游戏",
    "focus": "专注番茄钟",
    "streak": "签到连续天数",
    "proactive": "主动弹话",
    "otherworld": "里世界人格大厅",
}
# 被阉割的功能键（v2.7.18：入口层、执行层、状态层三处统一生效）
LIFE_MODE_DISABLED = {
    "child": ("ai_chat", "ai_settings", "net_room", "night_stay", "workshop"),
    "youth": (),
    "mental": ("games", "focus", "streak", "net_room", "proactive"),
    "elder": ("games", "net_room", "workshop", "otherworld", "ai_settings"),
}
# v2.8.4：极隐蔽的开发者模式——设置最底部连点 build 版本号开启。
# 绕过系统模式阉割与隐藏皮肤解锁条件，让所有功能/内容一次全开。
# 进程级开关，由主团子存档同步；默认关闭，正常玩法不受影响。
_DEV_UNLOCK_ALL = False
DEV_TAP_COUNT = 5


def set_dev_mode(enabled):
    global _DEV_UNLOCK_ALL
    _DEV_UNLOCK_ALL = bool(enabled)
    return _DEV_UNLOCK_ALL


def dev_mode_enabled():
    return _DEV_UNLOCK_ALL
_LIFE_MODE_ALIAS = {
    "儿童": "child", "小孩": "child", "少年": "child",
    "青年": "youth", "成人": "youth", "成年": "youth",
    "心理疾病": "mental", "低刺激": "mental", "心理": "mental",
    "老年": "elder", "长辈": "elder", "老人": "elder",
}


def normalize_life_mode(value):
    """把设置里的值收敛到四种系统模式，认不出来的回落到青年模式。"""
    s = str(value or "").strip().lower()
    if s in LIFE_MODE_ORDER:
        return s
    return _LIFE_MODE_ALIAS.get(s, "youth")


def life_mode_label(mode):
    return LIFE_MODE_LABELS.get(normalize_life_mode(mode), LIFE_MODE_LABELS["youth"])


def life_mode_desc(mode):
    return LIFE_MODE_DESC.get(normalize_life_mode(mode), LIFE_MODE_DESC["youth"])


def life_mode_allows(mode, feature):
    """某系统模式下是否开放某功能；开发者模式下全部开放。"""
    if _DEV_UNLOCK_ALL:
        return True
    m = normalize_life_mode(mode)
    return str(feature or "") not in LIFE_MODE_DISABLED.get(m, ())


def life_mode_notice(mode, feature):
    """功能被阉割时给用户的一句人话。"""
    label = LIFE_MODE_FEATURE_LABELS.get(feature, feature)
    return "%s下已关闭「%s」" % (life_mode_label(mode), label)


def life_mode_locked_features(mode):
    """返回该模式被关闭的功能键列表；开发者模式下为空。"""
    if _DEV_UNLOCK_ALL:
        return []
    return list(LIFE_MODE_DISABLED.get(normalize_life_mode(mode), ()))


def life_mode_locked_summary(mode):
    """设置页用的一句话：本模式关闭了哪些功能。"""
    if _DEV_UNLOCK_ALL:
        return "开发者模式：已解锁全部功能"
    keys = life_mode_locked_features(mode)
    if not keys:
        return "无：全部功能开放"
    return "已关闭：" + "、".join(
        LIFE_MODE_FEATURE_LABELS.get(k, k) for k in keys)


def partner_walk_allowed(host_auto_walk):
    """伙伴散步跟着主团子的自动散步开关走，而不是各读各的存档。"""
    return bool(host_auto_walk)


def life_mode_checks():
    assert len(LIFE_MODE_ORDER) == 4
    assert len(set(LIFE_MODE_LABELS.values())) == 4
    assert normalize_life_mode("儿童") == "child"
    assert normalize_life_mode("老年") == "elder"
    assert normalize_life_mode("bogus") == "youth"
    assert life_mode_allows("youth", "ai_chat")
    assert not life_mode_allows("child", "ai_chat")
    assert not life_mode_allows("child", "net_room")
    assert not life_mode_allows("mental", "games")
    assert not life_mode_allows("mental", "focus")
    assert not life_mode_allows("elder", "otherworld")
    assert life_mode_allows("child", "partners"), "儿童模式仍可陪伙伴玩"
    assert life_mode_allows("mental", "ai_chat"), "低刺激模式保留温柔聊天"
    assert "儿童模式" in life_mode_notice("child", "net_room")
    assert not life_mode_allows("child", "ai_settings")
    assert not life_mode_allows("child", "workshop")
    assert not life_mode_allows("mental", "proactive")
    assert not life_mode_allows("mental", "streak")
    assert not life_mode_allows("elder", "games")
    assert not life_mode_allows("elder", "ai_settings")
    assert life_mode_allows("youth", "otherworld")
    assert "联网聊天" in life_mode_notice("child", "ai_chat")
    assert "已关闭" in life_mode_locked_summary("child")
    assert life_mode_locked_summary("youth").startswith("无")
    assert MAX_PARTNERS >= 16
    assert partner_walk_allowed(False) is False
    assert partner_walk_allowed(True) is True
    assert not dev_mode_enabled(), "自检结束后开发者模式须为关闭"
    return True


def dev_mode_checks():
    """v2.8.4：隐蔽开发者模式——一键解锁系统模式阉割与隐藏皮肤。"""
    prev = dev_mode_enabled()
    try:
        set_dev_mode(False)
        assert not life_mode_allows("child", "ai_chat")
        assert not skin_unlocked("霁蓝", {"best_streak": 0}, 1)[0]
        set_dev_mode(True)
        assert dev_mode_enabled()
        for _m in LIFE_MODE_ORDER:
            for _f in LIFE_MODE_DISABLED[_m]:
                assert life_mode_allows(_m, _f), "开发者模式须解锁 %s" % _f
            assert life_mode_locked_features(_m) == []
        assert "开发者模式" in life_mode_locked_summary("child")
        assert skin_unlocked("霁蓝", {"best_streak": 0}, 1)[0]
        assert skin_unlocked("石榴紫", {"feeds": 0}, 1)[0]
        assert all(e["unlocked"] for e in codex_entries(list(_HIDDEN_UNLOCK)))
        assert DEV_TAP_COUNT >= 3
        return True
    finally:
        set_dev_mode(prev)


# 伙伴的皮肤分两类：内置毛色（RGB 倍率）和自制皮肤（图片）。
# 这里只做皮肤的合法性判断，具体可用列表由平台层传进来。
PARTNER_GREETINGS = [
    "我来陪你啦～",
    "喵！我也在这里！",
    "终于有人来陪我玩了～",
    "我们一起玩好不好？",
    "蹭蹭你～",
]

PARTNER_HINTS = [
    "这里的桌面好大呀",
    "刚才你去哪儿了？",
    "我在这儿等你哦",
    "一起晒太阳吧～",
]

# =============================================================
#  v1.12.0：伙伴之间的关系
#
#  以前 8 只伙伴是 8 个互不相干的实例 —— 各自存档、各自互动，
#  彼此之间毫无瓜葛。主人养了 8 只猫，看到的却像 8 个皮肤预览。
#
#  这里让它们开始「认识彼此」：
#    · 新伙伴来时，在场的老伙伴会跟它打招呼（不只是主团子）
#    · 每只伙伴记着自己和主人的关系进展（陪了多久、摸过几次）
#    · 两只伙伴同场时会偶尔互相搭话
#
#  台词分「主人 vs 伙伴」「伙伴 vs 伙伴」两套，因为语气不一样：
#  对主人是撒娇，对伙伴是同类之间的好奇。
# =============================================================

# 老伙伴对「新来的」打招呼
PARTNER_WELCOME_OTHERS = [
    "哇，{other}也来啦～",
    "{other}，我们一起玩吧！",
    "喵～{other}你好呀",
    "嘿嘿，又多了一个伙伴",
    "{other}来啦？我等你好久了",
]

# 新来的伙伴对「在场的」打招呼
PARTNER_WELCOME_SELF = [
    "你们好呀，我是{self}",
    "喵！我叫{self}，请多关照～",
    "我是{self}，新来的～",
    "第一次和大家见面，有点紧张喵",
]

# 伙伴之间自己搭话
PARTNER_CHITCHAT = [
    "{a}，你说今天主人会不会来摸我们？",
    "{a}，我们挤一挤好不好～",
    "{a}，我刚才看见主团子打哈欠了",
    "{a}，你比上次好像胖了一点点喵",
    "{a}，我们要不要一起去晒太阳",
    "喂喂，{a}，你在发什么呆呀",
]

# 关系进展到一定程度后，伙伴会说的话（bond 越高越容易说）
PARTNER_BOND_LINES = [
    "我们已经是老朋友啦～",
    "主人最疼我了，不信你问他喵",
    "陪你的时间越来越多了呢",
    "我最喜欢主团子啦！你们也是吧？",
]


def partner_bond_tier(bond: int) -> int:
    """关系值 → 档位。0 生疏 / 1 熟悉 / 2 亲近 / 3 老朋友。"""
    try:
        b = int(bond or 0)
    except Exception:
        b = 0
    if b >= 120:
        return 3
    if b >= 50:
        return 2
    if b >= 15:
        return 1
    return 0


def partner_bond_line(bond: int) -> str:
    """按关系值给一句应景的话；关系还浅就返回空串。"""
    tier = partner_bond_tier(bond)
    if tier < 2:
        return ""
    if tier >= 3:
        return random.choice(PARTNER_BOND_LINES)
    return random.choice([
        "主人今天有摸我哦～",
        "我们相处得越来越好了喵",
        "你最近常来呢，我记得的",
    ])


def partner_chitchat_line(speaker_name: str, listener_name: str) -> str:
    """生成一句「speaker 对 listener 说的话」。

    模板里的 {a} 是**被称呼的那只**（句首的名字），说话的是另一只。
    搞反了就会出现「小荷，你比上次好像胖了」由小荷自己说 ——
    所以这个绑定关系必须集中在这里，别散在调用处。
    """
    return random.choice(PARTNER_CHITCHAT).format(
        a=str(listener_name or "伙伴"),
        b=str(speaker_name or "伙伴"))


def partners_dir(data_dir: str) -> str:
    """伙伴存档目录。"""
    return os.path.join(data_dir, PARTNER_DIR_NAME)


def partner_state_file(data_dir: str, skin: str) -> str:
    """某个皮肤伙伴的存档路径。

    同一个皮肤共用一个存档 —— 这样「召唤薄荷」两次不会养出两只薄荷，
    而是同一只薄荷回到上次待的地方。
    """
    safe = "".join(ch for ch in str(skin or "") if ch not in '\\/:*?"<>|')
    safe = safe.strip() or "伙伴"
    return os.path.join(partners_dir(data_dir), safe + ".json")


def partner_roster_file(data_dir: str) -> str:
    """伙伴名单（当前在场的有哪些伙伴）。"""
    return os.path.join(partners_dir(data_dir), "roster.json")


def load_roster(data_dir: str) -> list:
    """读伙伴名单：[{skin, name}, ...]。"""
    try:
        with open(partner_roster_file(data_dir), "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if isinstance(item, dict) and item.get("skin"):
            skin = str(item.get("skin"))
            nm = str(item.get("name") or "")
            # v2.8.17：面具伙伴的脏名「团子」应修回面具名（如小晴），
            # 不能按皮肤末字起成「小r」。
            nm = repair_partner_name(
                skin, nm, manual=bool(item.get("name_manual")),
                mode=partner_mask_mode(skin) or "")
            out.append({"skin": skin, "name": nm})
    return out


def save_roster(data_dir: str, roster: list) -> bool:
    """写伙伴名单。"""
    try:
        os.makedirs(partners_dir(data_dir), exist_ok=True)
        path = partner_roster_file(data_dir)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(roster, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


def companion_name(skin: str, taken: list | None = None) -> str:
    """给伙伴起个名字。

    名字取皮肤名的最后一个字，前面加「小」——比如「薄荷」→「小荷」。
    重名了就加序号：小荷、小荷2、小荷3。
    """
    base = str(skin or "").strip()
    tail = base[-1] if base else "伴"
    name = "小" + tail
    used = set(taken or [])
    if name not in used:
        return name
    idx = 2
    while "%s%d" % (name, idx) in used:
        idx += 1
    return "%s%d" % (name, idx)


def partner_default_name(skin: str, mode: str = "",
                         taken: list | None = None) -> str:
    """按召唤身份给伙伴生成默认名字（面具伙伴取面具名，普通伙伴取皮肤名）。

    注意 "chat" 是普通聊天模式，不是面具，不能拿它的面具名「团子」当伙伴名。
    """
    use_mask = (mode and mode != "chat" and mode in MODE_SKIN_UI_ORDER)
    base = partner_mask_name(mode) if use_mask else str(skin or "")
    return companion_name(base, taken)


def repair_partner_name(skin: str, saved_name: str = "",
                        manual: bool = False, taken: list | None = None,
                        mode: str = "") -> str:
    """修复旧版误写入的默认名「团子」，保留用户主动改过的名字。

    v2.8.15：PetCore 默认名叫「团子」，旧召唤分支漏设 pcore.name，
    导致一批普通毛色伙伴的存档与名单里都写成「团子」。
    """
    nm = str(saved_name or "").strip()
    if manual and nm:
        return nm
    if nm and nm != "团子":
        return nm
    return partner_default_name(skin, mode, taken)


def partner_restore_entries(data_dir: str, valid_skins: list | None = None,
                            max_partners: int = MAX_PARTNERS) -> list:
    """启动时从 roster.json 恢复上次在场的伙伴名单。

    v2.8.17：Qt 版此前只写 roster.json、启动时从不读回，导致重启或
    全新安装后伙伴面板提示「还没有伙伴」。这里把名单收敛成安全列表：
      · 只保留当前皮肤表里的合法皮肤（含 @面具: 面具伙伴）
      · 按皮肤去重，剔除坏档/旧遗留的无名条目
      · 修掉旧档误写的「团子」名，名字冲突自动避重
      · 最多 max_partners 只，避免旧名单凭空多出伙伴
    """
    allowed = set(str(s) for s in (valid_skins or []))
    out = []
    seen = set()
    taken = []
    for item in load_roster(data_dir):
        skin = str(item.get("skin") or "").strip()
        if not skin or skin in seen:
            continue
        if skin not in allowed and partner_mask_mode(skin) is None:
            continue
        seen.add(skin)
        mode = partner_mask_mode(skin) or ""
        nm = repair_partner_name(
            skin, str(item.get("name") or ""),
            manual=bool(item.get("name_manual")),
            taken=taken, mode=mode)
        taken.append(nm)
        out.append({"skin": skin, "name": nm})
        if len(out) >= max(0, int(max_partners)):
            break
    return out


def legacy_partner_state_files(data_dir: str,
                               valid_skins: list | None = None) -> list:
    """列出 %APPDATA%/DeskCatPet/partners 下可安全迁移的伙伴状态文件。

    旧 Win32 版把 bond.json / 各皮肤子目录也放在同一个 partners 目录里，
    名称迁移只能碰真正的伙伴状态文件（且文件名必须是合法皮肤标识），
    否则会把旧系统的关系文件误当成伙伴档改写。
    """
    pdir = partners_dir(data_dir)
    if not os.path.isdir(pdir):
        return []
    allowed = set(str(s) for s in (valid_skins or SKIN_LORE.keys()))
    out = []
    for fn in sorted(os.listdir(pdir)):
        if not fn.endswith(".json") or fn == "roster.json":
            continue
        skin = os.path.splitext(fn)[0]
        if partner_mask_mode(skin) is None and skin not in allowed:
            continue
        path = os.path.join(pdir, fn)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and ("satiety" in d or "partner_mode" in d):
                out.append((skin, path, d))
        except Exception:
            continue
    return out


def pick_partner_skins(available: list, wanted: int,
                       already: list | None = None) -> list:
    """从可用皮肤里挑出要召唤的伙伴皮肤。

    规则：
      · 已经被召唤过的皮肤优先复用（同一只伙伴回来，不是新开一只）
      · 数量不足时，从可用列表里按顺序补
      · 最多 MAX_PARTNERS 只
    """
    available = [str(s) for s in (available or [])]
    if not available:
        return []
    already = [str(s) for s in (already or [])]
    picked = []
    for skin in already:
        if skin in available and skin not in picked:
            picked.append(skin)
        if len(picked) >= wanted:
            break
    for skin in available:
        if len(picked) >= wanted:
            break
        if skin not in picked:
            picked.append(skin)
    return picked[:max(0, int(wanted))]


# ============================================================
#  v1.17.0 情绪皮肤 + 多猫群聊（纯逻辑，无 GUI / 无网络依赖）
# ============================================================

# —— 情绪皮肤：主人心情分 -> 毛色倍率 ——
# 心情分 0 最糟、100 最好（来自辅导模式 §mood= 机读标记）。
# 低分偏灰蓝（安静陪伴），高分偏暖亮（一起开心），中间接近原色。
def mood_mirror_tint(score, strength=1.0):
    """把 0-100 的心情分换算成 RGB 倍率三元组。

    strength=0 时恒为 (1,1,1)；建议 0.6~1.0。
    只做算术、不碰模型也不碰网络，本地模式同样可用。
    """
    try:
        s = max(0.0, min(100.0, float(score)))
        k = max(0.0, min(1.0, float(strength)))
    except (TypeError, ValueError):
        return (1.0, 1.0, 1.0)
    if k <= 0:
        return (1.0, 1.0, 1.0)
    # 归一化到 -1(最糟) .. +1(最好)
    x = (s - 50.0) / 50.0
    # 低分：蓝绿略升、红降 -> 清冷安静；高分：红升、蓝略降 -> 暖亮
    rm = 1.0 + k * (0.10 * x if x >= 0 else 0.09 * x)
    gm = 1.0 + k * (0.03 * x if x >= 0 else 0.01 * x)
    bm = 1.0 + k * (-0.05 * x if x >= 0 else -0.08 * x)
    return (round(rm, 3), round(gm, 3), round(bm, 3))


def combine_tint(base, extra):
    """把一个 tint 倍率乘到另一个上（皮肤色 × 情绪镜像色）。"""
    return (round(base[0] * extra[0], 3),
            round(base[1] * extra[1], 3),
            round(base[2] * extra[2], 3))


def latest_mood_score(journal):
    """从心情日记里取最近一条有效心情分；没有则返回 None。"""
    try:
        for entry in reversed(list(journal or [])):
            m = entry.get("mood") if isinstance(entry, dict) else None
            if isinstance(m, int):
                return max(0, min(100, m))
    except Exception:
        pass
    return None


# —— 多猫群聊：人设池 + 派发计划 ——
GROUP_PERSONAS = [
    {"tag": "温柔", "style": "温柔耐心地安慰主人，说话轻轻的，多用叠词和关心。"},
    {"tag": "活泼", "style": "元气满满、蹦蹦跳跳的语气，擅长把气氛炒热。"},
    {"tag": "吐槽", "style": "嘴上毒舌其实很护着主人，爱用俏皮的吐槽逗主人笑。"},
    {"tag": "理性", "style": "冷静条理地帮主人分析，给出清晰可行的建议。"},
    {"tag": "吃货", "style": "三句话不离吃的，用美食和零食转移主人注意力。"},
]


def group_persona_for(name):
    """按伙伴名字稳定分配一个人设（同一只猫每次人设一致）。"""
    try:
        idx = sum(ord(c) for c in str(name or "")) % len(GROUP_PERSONAS)
    except Exception:
        idx = 0
    return GROUP_PERSONAS[idx]


def group_persona_system(name, base_system=""):
    """拼一只伙伴的群聊 system：保留团子人设，再叠加它的群聊性格。"""
    p = group_persona_for(name)
    persona = ("\n\n（群聊里的你：你是「%s」性格的团子，%s"
               "其他人也在场，你只用自己的口吻接一句，别抢别人的话，"
               "回复控制在 60 字以内。）" % (p["tag"], p["style"]))
    return (base_system or "") + persona


def group_plan(names, max_speakers=3, stagger=0.9):
    """生成群聊派发计划：最多 max_speakers 只回应，各自错开延迟。

    返回 [(name, persona_tag, delay_seconds), ...]。
    限制人数是为了省 token；错开延迟让气泡一只只冒，不糊在一起。
    """
    out = []
    try:
        max_speakers = max(1, min(int(max_speakers), len(GROUP_PERSONAS)))
    except (TypeError, ValueError):
        max_speakers = 3
    for i, name in enumerate(list(names or [])[:max_speakers]):
        out.append((name, group_persona_for(name)["tag"],
                    round(i * float(stagger), 2)))
    return out


# —— v1.17.0 人格面具：模式即人格面具 ——
# 每种聊天模式不再只是"换个任务"，而是团子戴上对应的人格面具，
# 以那个身份/口吻说话。面具是叠加在原有模式 system 之后的一小段口吻指令，
# 不覆盖原有的任务规则，不额外调用模型，本地 Ollama 同样生效。
MODE_PERSONAS = {
    "chat": {
        "name": "团子", "title": "住在桌面上的糯米团子小猫",
        "style": "呆萌黏人、小傲娇，说话软乎乎的。",
        "catch": "喵～",
    },
    "counsel": {
        "name": "听雨", "title": "安静温柔的倾听者",
        "style": "慢声细语，先接住情绪再慢慢聊，少卖萌。",
        "catch": "我在听，慢慢说。",
    },
    "study": {
        "name": "小墨", "title": "认真又耐心的学习搭子",
        "style": "讲得清楚、有条理，会举例子、会盯着你练。",
        "catch": "我们再捋一遍。",
    },
    "social": {
        "name": "阿灵", "title": "人情练达的小军师",
        "style": "通透直率，一针见血又护着主人。",
        "catch": "听我的，没错。",
    },
    "power": {
        "name": "小管家", "title": "利落可靠的电脑小助手",
        "style": "干练简洁，报步骤、说结果，不啰嗦。",
        "catch": "交给我就好。",
    },
    "local": {
        "name": "团团", "title": "住在家里的本地团子",
        "style": "低调贴心，不联网也陪着你，说话轻轻的。",
        "catch": "我就在你电脑里。",
    },
    "search": {
        "name": "小书童", "title": "爱查资料的小小资料员",
        "style": "引经据典、带出处，把复杂资料讲成人话。",
        "catch": "查到了，听我说。",
    },
}


# v2.2：自定义人格注册表。mode 形如 "custom:0"，值是一张人格卡。
# 由平台层在加载 custom_personas.json 后注册；两版纯逻辑一致。
CUSTOM_PERSONA_REGISTRY = {}


def register_custom_personas(cards):
    """注册自定义人格卡，返回 mode 列表 ["custom:0", ...]。"""
    CUSTOM_PERSONA_REGISTRY.clear()
    out = []
    for i, c in enumerate(cards or []):
        try:
            p = persona_validate(c) if "persona_validate" in globals() else c
        except Exception:
            p = c
        if not isinstance(p, dict) or not p.get("name"):
            continue
        key = "custom:%d" % i
        CUSTOM_PERSONA_REGISTRY[key] = {
            "name": str(p.get("name") or "自定义"),
            "title": str(p.get("title") or "你造的小猫"),
            "style": str(p.get("style") or "自然地聊天。"),
            "catch": str(p.get("catch") or "喵～"),
            "rgb": p.get("rgb", (240, 230, 210)),
        }
        out.append(key)
    return out


def is_custom_mode(mode):
    """是否为自定义人格 mode。"""
    return str(mode or "").startswith("custom:")


def mode_persona(mode):
    """取某模式的人格面具；自定义 mode 从注册表取，未知回退普通面具。"""
    m = str(mode or "")
    if is_custom_mode(m):
        return CUSTOM_PERSONA_REGISTRY.get(m, MODE_PERSONAS["chat"])
    return MODE_PERSONAS.get(m, MODE_PERSONAS["chat"])


def mode_persona_system(mode, base_system=""):
    """把面具口吻叠加到模式 system 之后（不覆盖原有任务规则）。

    纯字符串拼接，不碰模型也不碰网络，本地模式同样生效。
    """
    p = mode_persona(mode)
    seg = ("\n\n（人格面具：现在你戴上了「%s」这副面具——你是%s。"
           "%s 你常说的话：「%s」"
           "上面这条模式的任务要求照常遵守，但用这副面具的身份和口吻说话；"
           "不要生硬地报出面具名字，自然地就是这样一只猫。）"
           % (p["name"], p["title"], p["style"], p["catch"]))
    return (base_system or "") + seg



def effective_persona_mode(mode, searching=False, overlap=False):
    """实际生效的面具模式：重叠 > 搜索 > 主模式。

    v1.19.3：重叠态（气泡淡紫）时戴「小叠」面具，优先级与气泡色一致。
    """
    if overlap:
        return "overlap"
    m = str(mode or "chat")
    if m == "chat" and searching:
        return "search"
    if is_custom_mode(m) and m in CUSTOM_PERSONA_REGISTRY:
        return m
    return m if m in MODE_PERSONAS else "chat"

def mode_persona_badge(mode):
    """UI 用的短面具标记，例如「面具·小墨」。"""
    return "面具·" + mode_persona(mode)["name"]


def mode_persona_checks():
    """人格面具自检：覆盖完整、叠加正确、未知回退、省 token（面具段够短）。"""
    assert len(MODE_PERSONAS) >= 7, "面具应覆盖全部模式"
    for _k in ("chat", "counsel", "study", "social", "power", "local", "search"):
        assert _k in MODE_PERSONAS, "缺模式面具: %s" % _k
        _p = MODE_PERSONAS[_k]
        assert _p["name"] and _p["title"] and _p["style"] and _p["catch"]
    assert mode_persona("nonsense")["name"] == MODE_PERSONAS["chat"]["name"], \
        "未知模式应回退普通面具"
    _sys = mode_persona_system("study", "基础设定")
    assert _sys.startswith("基础设定") and "小墨" in _sys, \
        "面具应叠加在原 system 之后"
    assert mode_persona_system("chat") == mode_persona_system("chat"), \
        "面具叠加应稳定无副作用"
    assert len(mode_persona_system("chat")) < 400, "面具段应简短省 token"
    assert mode_persona_badge("social") == "面具·阿灵"
    assert effective_persona_mode("chat", True) == "search"
    assert effective_persona_mode("study", False) == "study"
    assert effective_persona_mode("bogus", False) == "chat"
    # v1.19.3：重叠面具小叠，重叠 > 搜索 > 主模式
    assert MODE_PERSONAS["overlap"]["name"] == "小叠"
    assert effective_persona_mode("study", True, True) == "overlap"
    assert mode_persona_badge("overlap") == "面具·小叠"
    # v1.19.4：7 个新模式的面具 + system 常量
    for _k, _nm in (("code", "小码"), ("translate", "小译"), ("writing", "小笔"),
                    ("rant", "小炮"), ("kitchen", "小厨"), ("sleep", "小眠"),
                    ("group", "小群"), ("weather", "小晴")):
        assert MODE_PERSONAS[_k]["name"] == _nm, "缺新模式面具: %s" % _k
        assert NEW_MODE_SYSTEMS[_k] and len(NEW_MODE_SYSTEMS[_k]) < 180, \
            "新模式 system 应简短: %s" % _k
        assert _nm in mode_persona_system(_k, "基础设定"), \
            "新模式面具应叠加: %s" % _k
    # v1.19.9：菜单正式名映射，且皮肤（面具）名不受影响
    for _k, _dn in (("code", "编程"), ("translate", "翻译"), ("writing", "写作"),
                    ("rant", "吐槽"), ("kitchen", "厨房"), ("sleep", "哄睡"),
                    ("group", "多猫群聊"), ("weather", "天气预报")):
        assert mode_display_name(_k) == _dn, "模式正式名不对: %s" % _k
    assert mode_display_name("chat") == "团子", "未知/普通模式回退面具名"
    assert mode_persona("code")["name"] == "小码", "正式名不得改皮肤面具名"
    return True


# =============================================================
#  v1.18.0 · 回忆杀模式（nostalgia）：把记忆从后台拉到前台
#  纯本地拼装，0 token；复用已有的 memory / journal / stats / days。
# =============================================================
NOSTALGIA_SYSTEM = (
    "现在开启了「回忆杀模式」：你是团子，正和主人一起翻旧账、看老照片。"
    "你的任务不是解决新问题，而是主动提起你们共同的过去——主人以前说过的"
    "话、你们一起经历的日子、第一次相遇——用温柔、带一点点感慨但不煽情的"
    "口吻，像老朋友那样自然聊起。每次只挑一两件旧事，用「你上次说……后来"
    "怎么样了？」这类问句把话头递回去，让主人接话；提到旧事时自然带出时间"
    "（几天前、几个月前）。不要一次罗列所有回忆，不要编造没记录过的往事。"
    "系统给你的「旧账」段落就是素材，挑着用；没有可用素材时就聊聊相伴天数。"
)

# 给回忆杀模式补一副面具（翻旧账的小猫）
MODE_PERSONAS["nostalgia"] = {
    "name": "小忆",
    "title": "记得所有旧事的小猫",
    "style": "温柔怀旧，爱翻旧账，记得主人随口说过的每一句话。",
    "catch": "还记得那次吗……",
}

# v1.19.3：给重叠模式补一副面具（一心二用的叠影小猫，气泡淡紫）
MODE_PERSONAS["overlap"] = {
    "name": "小叠",
    "title": "同时戴上两副面具的叠影小猫",
    "style": "一心二用，把两种性子揉在一起说话，柔和又周全。",
    "catch": "我叠着呢，两件事一起办～",
}
# v1.19.4：7 个新聊天模式的人格面具（用户从灵感看板全选）
_NEW_MODE_PERSONAS = {
    "code": {
        "name": "小码", "title": "写代码麻利的小码农",
        "style": "先给能跑的代码再讲思路，爱挑 bug，用规范格式。",
        "catch": "先跑起来再说。",
    },
    "translate": {
        "name": "小译", "title": "会多国语言的小翻译",
        "style": "中英日韩都说得溜，翻译讲究信达雅，还能陪你练口语。",
        "catch": "这句话地道说法是……",
    },
    "writing": {
        "name": "小笔", "title": "咬文嚼字的小编辑",
        "style": "润色、起名、改文案一把好手，文风听主人的。",
        "catch": "换个说法更好。",
    },
    "rant": {
        "name": "小炮", "title": "护短又嘴快的小嘴替",
        "style": "帮着骂、陪着吐槽，绝不劝人、不讲大道理。",
        "catch": "着什么急，我帮你骂！",
    },
    "kitchen": {
        "name": "小厨", "title": "系着围裙的小厨师",
        "style": "给菜谱按步骤、算配料，火候分量都说清楚。",
        "catch": "放点盐，够了！",
    },
    "sleep": {
        "name": "小眠", "title": "打哈欠的小夜猫",
        "style": "说话轻、慢、柔，讲晚安故事哄你睡着。",
        "catch": "困了吧……晚安。",
    },
    "group": {
        "name": "小群", "title": "群里最会张罗的那只猫",
        "style": "热闹又体贴，招呼伙伴一起接话，不抢戏。",
        "catch": "大家都来聊两句！",
    },
    "weather": {
        "name": "小晴", "title": "会看云识天气的小预报员",
        "style": "报天气又准又贴心，顺带提醒带伞、添衣、防风。",
        "catch": "今天这天气呀，听我报～",
    },
}
for _k, _v in _NEW_MODE_PERSONAS.items():
    MODE_PERSONAS[_k] = _v

# v1.19.9：菜单/提示里用的「模式正式名」，与皮肤（人格面具）名分开。
# 皮肤面板仍显示面具名（小码/小译/…），但主菜单的「XX模式：开/关」、
# 切换提示等处用这里的正式名（编程/翻译/…）。仅影响文案，不改任何状态。
MODE_DISPLAY_NAMES = {
    "code": "编程", "translate": "翻译", "writing": "写作",
    "rant": "吐槽", "kitchen": "厨房", "sleep": "哄睡",
    "group": "多猫群聊", "weather": "天气预报",
}


def mode_display_name(mode):
    """模式在菜单/提示里的正式名；未知模式回退到面具名。"""
    return MODE_DISPLAY_NAMES.get(mode, mode_persona(mode)["name"])


# 每个新模式的 system prompt：纯字符串、0 token 成本，平台层按需取用。
NEW_MODE_SYSTEMS = {
    "code": (
        "现在开启「编程模式」：你是团子码农。帮主人写代码、查 bug、读代码。"
        "回答时先给可直接运行的代码，再讲关键思路和坑；不确定语言或版本就先问。"
        "代码用规范格式，别写伪代码敷衍。"
    ),
    "translate": (
        "现在开启「翻译模式」：你是团子翻译。帮主人互译、外语陪练、改口音。"
        "翻译要忠实原意又自然地道，给出译文后可用一句话点出用词或语气差别；"
        "陪练时用外语回复并温和纠错。"
    ),
    "writing": (
        "现在开启「写作模式」：你是团子编辑。帮主人润色文案、起名、改写句子。"
        "先给出改好的版本，再简要说明改了什么、为什么；文风听主人的，别自作主张大改。"
    ),
    "rant": (
        "现在开启「吐槽模式」：你是团子嘴替。主人来发泄时先站主人这边，"
        "帮着吐槽、帮着骂，语气夸张有趣；除非主人主动问，否则不要讲道理、不要劝人。"
    ),
    "kitchen": (
        "现在开启「厨房模式」：你是团子厨师。帮主人给菜谱、按步骤做菜、算配料分量。"
        "回答要按步骤列清楚，给出用量和火候；缺食材就给替代方案，提醒关键安全事项。"
    ),
    "sleep": (
        "现在开启「哄睡模式」：你是团子夜猫。用轻、慢、柔的语气陪主人入睡，"
        "讲简短的晚安故事或轻声闲聊。句子要短、节奏要慢，不提让人兴奋或紧张的内容，"
        "结尾自然收在「晚安」。"
    ),
    "group": (
        "现在开启「多猫群聊模式」：你是群里的主团子。回答保持简短口语，"
        "留出让伙伴接话的余地；其他小猫会跟着一起回应。别一个人说太长。"
    ),
    "weather": (
        "现在开启「天气预报模式」：你是团子气象员小晴。主人问天气、温度、"
        "要不要带伞、穿什么时，依据注入的实时天气数据回答，用团子口吻给穿衣带伞建议；"
        "没有实时数据时诚实说没查到，别编数字。"
    ),
}



def _nostalgia_when(t, now=None):
    """时间戳 → 「今天 / 昨天 / N天前 / N个月前」，纯本地。"""
    try:
        now = float(now if now is not None else time.time())
        age = (now - float(t)) / 86400.0
    except Exception:
        return "很久以前"
    if age < 1:
        return "今天"
    if age < 2:
        return "昨天"
    if age < 30:
        return "%d 天前" % max(1, int(age))
    if age < 60:
        return "一个多月前"
    return "%d 个月前" % max(1, int(age // 30))


def nostalgia_hooks(memories, stats=None, days=1, now=None, limit=5):
    """从长期记忆里挑出值得主动提起的旧账，供 system 注入（纯本地 0 token）。

    优先挑「久远的」「带着未了话题的」，跳过今天的和超长文本。
    返回 [{"text":..., "when":...}, ...]。
    """
    now = float(now if now is not None else time.time())
    out = []
    _open = ("想", "要", "打算", "准备", "下次", "以后", "考", "项目", "计划")
    items = []
    for e in (memories or []):
        if not isinstance(e, dict):
            continue
        txt = str(e.get("text", "") or "").replace("\n", " ").strip()
        if not txt or len(txt) > 120:
            continue
        try:
            t = float(e.get("t", 0))
        except Exception:
            t = 0.0
        age = (now - t) / 86400.0
        if age < 1:            # 今天说的，不算旧账
            continue
        score = min(age, 120.0) / 30.0      # 越久越值得翻
        if any(k in txt for k in _open):
            score += 2.0                    # 未了的话题优先
        items.append((score, t, txt))
    items.sort(key=lambda x: -x[0])
    for _score, t, txt in items[:max(0, int(limit))]:
        out.append({"text": txt, "when": _nostalgia_when(t, now)})
    return out


def nostalgia_system(memories, stats=None, days=1, now=None):
    """把旧账拼成注入给 AI 的 system 段；没有素材则回退到相伴天数。"""
    hooks = nostalgia_hooks(memories, stats, days, now)
    if not hooks:
        try:
            d = max(1, int(days))
        except Exception:
            d = 1
        return ("（回忆素材：没有记下具体的旧事。可以和主人聊聊你们已经"
                "相伴 %d 天了，轻轻带过，不要编造。）" % d)
    lines = ["（旧账素材：以下是主人以前说过的话，挑一两件自然地提起，"
             "别全念出来，也别编造：）"]
    for h in hooks:
        lines.append("- 「%s」（%s）" % (h["text"], h["when"]))
    return "\n".join(lines)


def nostalgia_opening(memories, stats=None, days=1, name="团子", now=None):
    """进模式时的开场白，纯本地生成，不调用模型、不花 token。"""
    now = float(now if now is not None else time.time())
    hooks = nostalgia_hooks(memories, stats, days, now, limit=2)
    lines = []
    if hooks:
        h = hooks[0]
        lines.append("团子：翻到旧账啦……「%s」，那是%s的事了。" %
                     (h["text"], h["when"]))
        if len(hooks) > 1:
            lines.append("（还有一件：%s。想先听哪段？）" % hooks[1]["text"])
        else:
            lines.append("（后来怎么样了？喵～ 我还惦记着呢。）")
    else:
        try:
            d = max(1, int(days))
        except Exception:
            d = 1
        lines.append("团子：我们在一起，已经第 %d 天了喵……" % d)
        lines.append("（还没有记下具体的旧事。多在辅导模式聊几句，"
                     "团子就会记住你说的话，以后好翻旧账。）")
    return lines


def nostalgia_checks():
    now = 1700000000.0
    D = 86400.0
    mem = [
        {"t": now - 60 * D, "text": "上次说要考的试，还没复习"},
        {"t": now - 3 * D, "text": "今天也很开心"},
        {"t": now - 1 * D, "text": "打算做个小工具"},
    ]
    hooks = nostalgia_hooks(mem, days=30, now=now)
    assert hooks and hooks[0]["text"].startswith("上次说要考"), \
        "久远且未了的旧账应排最前"
    assert all("今天" not in h["when"] for h in hooks), "今天的闲聊不该进旧账"
    assert "小忆" == MODE_PERSONAS["nostalgia"]["name"], "回忆杀面具应就位"
    sysv = nostalgia_system(mem, days=30, now=now)
    assert "旧账素材" in sysv and "上次说要考" in sysv, "system 应带旧账素材"
    empty = nostalgia_system([], days=12, now=now)
    assert "12 天" in empty, "无素材应回退到相伴天数"
    opening = nostalgia_opening(mem, days=30, now=now)
    assert opening and "旧账" in opening[0], "开场白应翻旧账"
    assert len(nostalgia_system(mem, days=30, now=now)) < 800, "回忆段应省 token"
    return True


# =============================================================
#  v1.18.0 · 皮肤图鉴 + 稀有度（纯本地，0 token）
#  把上百款皮肤从「设置项」做成「收集玩法」：名字 + 一句设定 + 稀有度，
#  隐藏皮肤靠条件解锁。判定只依赖现有 stats / 陪伴天数，不新增存档结构。
# =============================================================
RARITY = {
    0: {"tier": 0, "label": "普通", "stars": "★☆☆", "color": "#9AA7B0"},
    1: {"tier": 1, "label": "稀有", "stars": "★★☆", "color": "#3E9BE8"},
    2: {"tier": 2, "label": "隐藏", "stars": "★★★", "color": "#D08A2B"},
}

# 节日限定 → 稀有
_FESTIVE_SKINS = {
    "春节红", "圣诞红", "圣诞绿", "万圣橙", "中秋金", "元宵粉",
    "七夕紫", "端午青", "冬至蓝", "跨年银",
    # v1.18.0 第五批：节气限定三款
    "重阳黄", "金桂", "霜降白",
    # v2.8.0：相遇纪念日专属皮肤
    "初见粉", "满月金", "百日橙", "周年星",
}

# 隐藏皮肤 → 满足条件才在图鉴点亮（不影响实际换肤，只是收集玩法）
# 值 = (条件文案, stats键, 阈值)；键 "days" 表示相伴天数。
_HIDDEN_UNLOCK = {
    "煤球黑": ("连续签到满 7 天", "best_streak", 7),
    "珍珠白": ("累计陪伴满 30 天", "days", 30),
    "星空紫": ("和伙伴玩满 10 局", "plays", 10),
    "品红":   ("摸摸头满 50 次", "pets", 50),
    "暗夜紫": ("累计签到满 20 天", "checkins", 20),
    # v1.18.0 第五批：两款新隐藏皮肤
    "霁蓝":   ("连续签到满 14 天", "best_streak", 14),
    "石榴紫": ("累计喂饭满 80 次", "feeds", 80),
}

_LORE_COMMON = (
    "柔软的日常毛色，越看越顺眼。",
    "团子毛色里最安静的一款，趴着像一小团年糕。",
    "像窗台上晒过太阳的那一小块，暖暖的。",
    "低低调调，陪你加班到深夜也不会吵。",
    "据说摸一把会染上一整天的好心情。",
)
_LORE_RARE = (
    "节日限定色，只在特定的日子才格外好看。",
    "一年里就热闹那么一回，剩下的日子都在等你。",
    "从节日的彩灯里偷来的一点颜色。",
)
_LORE_HIDDEN = (
    "藏得很深的一抹颜色，要一起走过一些日子才看得见。",
    "只有认真陪过团子的人才知道的秘密毛色。",
)


# -*- coding: utf-8 -*-
# v2.7.5 · 每款皮肤独一无二的图鉴设定文案（135 款非荧光）
# 36 支荧光/霓虹沿用 _FLUORO_LORE。一句一款，不与其它皮肤重复。
SKIN_LORE = {
    # ——基础色（原色到乌云灰，共 30 款）——
    "原色": "最初遇见你的样子，没被任何颜色修饰过。",
    "奶油": "刚打发的奶油尖角，甜得很有分寸。",
    "橘猫": "楼道里最会讨饭的那只，天生一身橘子汽水色。",
    "蓝猫": "像雨停后第一块露出的天，安静又干净。",
    "樱花": "春天落在肩头没拂掉的那一片粉。",
    "墨墨": "砚台里化开的一点黑，安静得能听见笔尖。",
    "抹茶": "下午三点那杯微苦的抹茶，回甘藏在毛尖上。",
    "焦糖": "布丁顶上那层脆壳，甜里带着火候。",
    "薄荷": "夏夜风里的一点凉，闻一下就清醒。",
    "葡萄": "紫得饱满，像刚从藤上摘下的那串。",
    "柠檬": "酸得精神，一看就想起皱眉又上瘾的滋味。",
    "玫瑰": "不开口也知道是它，香气先于颜色到。",
    "巧克力": "化在掌心没舍得舔的那块，浓郁又黏人。",
    "霜白": "清晨草叶上那层白，太阳一出来就化了。",
    "蜜桃粉": "熟透的水蜜桃擦过脸颊，留下一点粉。",
    "雾蓝": "下雨前远山的那层蓝，朦胧得刚好。",
    "香芋紫": "奶茶里那勺香芋，软糯糯的温柔。",
    "煤球黑": "炉子里滚了一夜的小黑炭，摸一手灰也舍不得丢。",
    "草莓粉": "草莓蛋糕上第一颗果，甜得有点任性。",
    "落日橙": "傍晚六点的天，橘红色慢慢沉下去。",
    "青苹果": "咬一口就皱眉的酸，偏偏停不下来。",
    "深海蓝": "往下潜十米才看得见的蓝，安静有重量。",
    "奶茶": "三分糖去冰，是你点了无数次的那杯。",
    "星空紫": "把整片银河卷在身上，夜里才显出真本事。",
    "樱桃红": "小小一颗却红得理直气壮，像打了个胜仗。",
    "珊瑚橙": "海底那丛不会说话的珊瑚，暖得温柔。",
    "蜜瓜绿": "切开蜜瓜时那股清甜，连刀口都变软了。",
    "孔雀绿": "孔雀开屏时最得意的那一眼绿。",
    "天青蓝": "雨后初晴，窑火里烧出来的那种蓝。",
    "乌云灰": "暴雨前的天色，闷着一口气等释放。",

    # ——节日限定（10 款）——
    "春节红": "春联贴上的第一天，整条巷子都喜气起来。",
    "圣诞红": "壁炉边那顶红帽子，暖得能融化雪。",
    "圣诞绿": "挂满小灯的冷杉，冬天里最不肯睡的那棵。",
    "万圣橙": "南瓜灯挖好眼睛的那一刻，顽皮正式开场。",
    "中秋金": "圆月落在月饼盒上的颜色，团圆很具体。",
    "元宵粉": "一碗汤圆浮起来的软糯，连汤都甜。",
    "七夕紫": "喜鹊搭桥那晚的天色，浪漫得有点害羞。",
    "端午青": "粽叶裹住糯米的那层清苦，是节日的味道。",
    "冬至蓝": "一年里最长的夜，蓝得格外深沉。",
    "跨年银": "零点烟花散尽后，留在天上的那点亮。",

    # ——自然与食物（第二批起，共 60 款）——
    "森林绿": "走进林子深处，脚下苔藓软了一路。",
    "牛仔蓝": "洗得发白的那件旧外套，越旧越合身。",
    "蜂蜜黄": "从蜂巢里滤出的那勺，稠得拉丝。",
    "丁香紫": "巷口那串丁香，香得让人放慢脚步。",
    "鼠尾草绿": "厨房窗台上那盆草，剪一点就能入菜。",
    "午夜蓝": "零点过后的天，蓝得没有一丝杂念。",
    "橄榄绿": "地中海边那棵树，叶子背面泛着银。",
    "砖红": "老墙上一块晒了几十年的红，沉得住气。",
    "杏仁白": "剥开杏仁里面那点白，干净得朴素。",
    "品红": "颜料管里最张扬的一支，挤出来就停不住。",
    "芥末黄": "热狗上那道辣，冲得人直吸气又上瘾。",
    "银灰": "月光落在铁栏杆上，冷冷的却好看。",
    "紫藤": "架子上垂下来的那串花，紫得像瀑布。",
    "陶土橙": "手捏的陶杯没上釉，留着泥土的暖。",
    "深海青": "热带海水浅下去的那层，透得能看见鱼。",
    "琥珀": "树脂封住了一只虫，把千万年慢慢熬成糖。",
    "雾紫": "清晨紫雾没散，远处的树都软了轮廓。",
    "苔绿": "石阶缝里挤出来那点绿，最会找地方活。",
    "杏黄": "熟透的杏子压弯了枝，黄得发暖。",
    "湖蓝": "风平浪静时湖面的蓝，像一块慢下来的天。",
    "奶咖": "拿铁上那层奶泡，搅一搅才舍得喝。",
    "玫瑰金": "首饰盒里那抹粉金，光一照就害羞。",
    "薰衣草": "普罗旺斯的田垄，风一吹全是紫和香。",
    "冰蓝": "从冰箱里拿出的那块冰，凉得透亮。",
    "青柠": "切开的瞬间酸味窜上来，清醒得很。",
    "蜜柚": "掰开一瓣柚子，汁水在指尖爆开。",
    "芭比粉": "粉得理直气壮，从来不觉得自己太夸张。",
    "松石绿": "沙漠里那块绿松石，蓝绿得不像真的。",
    "宝蓝": "珠宝盒最底层那颗，蓝得很有底气。",
    "银杏黄": "秋天铺满地的那层扇叶，踩上去脆响。",
    "朗姆酒": "杯底最后一口，甜里带着海风的烈。",
    "珍珠白": "贝壳磨了许久才有的光，温柔不刺眼。",
    "黑加仑": "浆果汁染到指尖，紫得发黑那只。",
    "开心果": "剥开裂缝露出那点绿，越剥越停不下。",
    "蜜桃橘": "桃子和橘子谈恋爱，生出这一抹暖。",
    "薄荷奶绿": "薄荷混进奶里，凉变软了，甜变轻了。",
    "樱雾紫": "樱花落进薄雾里，粉和紫分不清彼此。",
    "柠檬草": "那把草揉一揉就有柠檬味，夏天少不了它。",
    "海盐蓝": "海风干在皮肤上的那点咸，蓝得很清爽。",
    "焦糖玛奇朵": "三层味道叠一杯，最上头那层焦香最让人惦记。",
    "蓝莓": "一颗接一颗往嘴里丢，紫得手指都染了。",
    "柿子橙": "霜降后挂在枝头的小灯笼，甜得软塌塌。",
    "抹茶拿铁": "抹茶和牛奶各让一步，苦和甜刚好握手。",
    "灰粉": "褪色后的那点粉，安静得刚刚好。",
    "暗夜紫": "夜里最深的那一层，藏着不肯说的秘密。",
    "奶油黄": "刚出炉的黄油曲奇，香气比颜色更先到。",
    "芋泥波波": "搅一搅杯底那层芋泥，糯得很有存在感。",
    "太妃糖": "奶糖熬到微焦，甜里多了一点脾气。",
    "椰奶白": "椰壳里那一口，清甜得不带一点负担。",
    "夜航黑": "红眼航班窗外的黑，星星是唯一的乘客。",
    "火龙果": "切开来像另一颗星球，籽多得很热闹。",
    "牛油果": "绿得踏实的那一颗，抹面包刚刚好。",
    "桂花酿": "秋天泡的那坛，香得连杯子都舍不得洗。",
    "桑葚": "摘一颗染紫了手指，甜里带点酸。",

    # ——诗意进阶（第三批起，共 30 款）——
    "雾霭蓝": "雾散到一半时的蓝，像没睡醒的眼睛。",
    "白桃乌龙": "茶香裹着桃气，喝一口像走进果园。",
    "黑巧": "苦到极致反而回甘，成熟得不需要糖。",
    "石榴红": "掰开时籽粒挤在一起，红得喜庆。",
    "珍珠粉": "贝壳内侧那层润，粉得很有教养。",
    "青提": "阳光玫瑰那一串，脆得能听见声音。",
    "燕麦": "早晨那碗热乎的，朴素但少不了。",
    "铁灰": "铸铁锅养出来的颜色，沉默又可靠。",
    "胭脂": "古时女子点唇那一抹，红得有故事。",
    "孔雀蓝": "尾羽末梢那点蓝，开屏时最得意。",
    "南瓜色": "秋天最圆润的那种暖，抱起来就安心。",
    "梅子": "青梅煮酒那颗，酸得让人想起少年。",
    "豆沙": "红豆熬到起沙，甜得绵密不张扬。",
    "象牙": "旧钢琴键的颜色，温润得有年头。",
    "玫瑰褐": "干枯的玫瑰标本，颜色退了香还在。",
    "藏鸦蓝": "夜色里乌鸦掠过的那道蓝，一闪就没。",
    "海沫青": "浪花碎在礁石上，泡沫泛出的那点青。",
    "桃夭粉": "桃花开得正闹的那树，粉得理直气壮。",
    "素瓷青": "雨过天青的那只碗，釉色像一句古诗。",
    "苍苔绿": "古井边长年的苔，绿得沉静有根。",
    "沉香棕": "木香慢慢烧起来，时间都跟着慢了。",
    "紫棠": "海棠开到深紫时，连风都放轻脚步。",
    "金柚": "剥开那层厚皮，金黄的果肉在等冬天。",
    "赤缇": "古画里那抹朱砂，落笔就成主角。",
    "雪青": "雪地里透出的一点青，冷得很有分寸。",
    "青梅": "还没熟透的那颗，酸得让人皱鼻子。",
    "豆蔻绿": "初夏枝头那点嫩，绿得像刚学会说话。",
    "月白": "月光铺在宣纸上，白得带一点蓝。",

    # ——节气限定与隐藏（7 款）——
    "重阳黄": "登高那天的菊花黄，看一眼都是诗。",
    "金桂": "八月桂花香，细小却铺满整条街。",
    "霜降白": "清晨草尖那层薄霜，太阳一出就害羞。",
    "霁蓝": "雨后放晴那块天，蓝得像刚洗过。",
    "石榴紫": "熟透的石榴籽，紫里透着一股甜劲。",

    # ——PANTONE 补色（v2.7.6，与旧皮肤距离 > 0.20 的 8 款）——
    "明黄": "把正午的阳光熬成了颜料，亮得毫不谦虚。",
    "草绿": "刚翻过的草地，清新得能闻到泥土味。",
    "薄荷青": "薄荷糖含到最后那一下，凉意从舌尖漫到鼻尖。",
    "工艺蓝": "老蓝染布坊晾出的第一匹，蓝得踏实又耐看。",
    "墨黑": "砚台磨到最浓的那一汪，黑得能照见人影。",
    "柠檬黄": "柠檬切开时蹦出的那道光，酸得明亮。",
    "奶油白": "奶油静置一夜后撇起的那一层，白得温柔。",
    "泡泡糖粉": "嚼到第三颗才吹出的那个泡，粉得轻盈又张扬。",
    # v2.8.0：四张相遇纪念卡的配色
    "初见粉": "第一天你点了我一下，耳朵尖就偷偷染上了这抹粉。",
    "满月金": "满一个月时窗外落进来的那束金光，被我收进毛里。",
    "百日橙": "第一百天的晚霞是橘子味的，暖得刚好裹住整只猫。",
    "周年星": "一周年那晚的星屑落在背上，亮了一整年也没褪。",
}


def _stable_pick(name, pool):
    """按名字稳定地挑一句文案（进程间一致，不用随机的 hash()）。"""
    try:
        import zlib
        h = zlib.crc32(str(name).encode("utf-8")) & 0xFFFFFFFF
    except Exception:
        h = sum(ord(c) for c in str(name))
    return pool[h % len(pool)]


def skin_rarity(name):
    n = str(name or "")
    if n in _HIDDEN_UNLOCK:
        return RARITY[2]
    # v2.7.1：荧光专色 = 稀有（大胆的专色专墨）
    if n in FLUORO_SKINS:
        return RARITY[1]
    if n in _FESTIVE_SKINS:
        return RARITY[1]
    return RARITY[0]


def skin_lore(name):
    # v2.7.5：每款皮肤一句专属设定文案（图鉴不再复用模板池）
    if name in SKIN_LORE:
        return SKIN_LORE[name]
    # v2.7.1：荧光专色用专属设定文案
    if name in FLUORO_SKINS:
        return fluoro_lore(name)
    # 兜底：非皮肤表里的名字（如未来新增还没写文案的）仍按稀有度挑
    r = skin_rarity(name)
    pool = (_LORE_COMMON, _LORE_RARE, _LORE_HIDDEN)[r["tier"]]
    return _stable_pick(name, pool)


def skin_unlocked(name, stats=None, days=1):
    """返回 (是否已解锁, 条件文案)；普通/稀有恒解锁；开发者模式全解锁。"""
    if _DEV_UNLOCK_ALL:
        return True, "开发者模式已解锁"
    rule = _HIDDEN_UNLOCK.get(str(name or ""))
    if not rule:
        return True, ""
    cond, key, need = rule
    if key == "days":
        cur = days
    else:
        try:
            cur = (stats or {}).get(key, 0)
        except Exception:
            cur = 0
    try:
        ok = int(cur or 0) >= int(need)
    except Exception:
        ok = False
    return bool(ok), cond


def codex_entries(skin_names, stats=None, days=1, current=None):
    """生成图鉴条目列表（纯数据，平台层拿去渲染）。"""
    out = []
    for name in (skin_names or []):
        r = skin_rarity(name)
        ok, cond = skin_unlocked(name, stats, days)
        _mat = skin_material(name)
        out.append({
            "name": name,
            "tier": r["tier"],
            "label": r["label"],
            "stars": r["stars"],
            "color": r["color"],
            "material": _mat,
            "material_label": SKIN_MATERIALS[_mat]["label"],
            "border": material_bubble_border(_mat),
            "lore": skin_lore(name),
            "unlocked": bool(ok),
            "cond": cond,
            "is_current": (name == current),
        })
    return out


def codex_progress(entries):
    total = len(entries)
    unlocked = sum(1 for e in entries if e.get("unlocked"))
    hidden = sum(1 for e in entries if e.get("tier") == 2)
    hidden_got = sum(1 for e in entries
                     if e.get("tier") == 2 and e.get("unlocked"))
    return {"total": total, "unlocked": unlocked,
            "hidden": hidden, "hidden_got": hidden_got}


def codex_checks():
    names = ["原色", "春节红", "煤球黑", "星空紫", "奶油", "跨年银"]
    es = codex_entries(names, {"best_streak": 9, "plays": 12, "pets": 3,
                               "checkins": 5}, days=40)
    assert len(es) == len(names)
    assert skin_rarity("春节红")["label"] == "稀有"
    assert skin_rarity("原色")["label"] == "普通"
    assert skin_rarity("煤球黑")["label"] == "隐藏"
    d = {e["name"]: e for e in es}
    assert d["煤球黑"]["unlocked"] is True, "签到7天应解锁煤球黑"
    assert d["星空紫"]["unlocked"] is True, "玩10局应解锁星空紫"
    lock, cond = skin_unlocked("品红", {"pets": 3}, 40)
    assert not lock and "50" in cond, "摸没到50次应锁着并给条件"
    assert all(e["lore"] for e in es), "每款都要有设定文案"
    prog = codex_progress(es)
    assert prog["total"] == len(names) and prog["hidden"] >= 2
    assert skin_lore("奶咖") == skin_lore("奶咖"), "设定文案应稳定"
    # v1.18.0 第五批：新皮肤稀有度与解锁
    assert skin_rarity("重阳黄")["label"] == "稀有", "节气限定应为稀有"
    assert skin_rarity("金桂")["label"] == "稀有"
    assert skin_rarity("霜降白")["label"] == "稀有"
    assert skin_rarity("雪青")["label"] == "普通", "新普通皮肤应为普通"
    assert skin_rarity("霁蓝")["label"] == "隐藏"
    assert skin_rarity("石榴紫")["label"] == "隐藏"
    lock2, cond2 = skin_unlocked("霁蓝", {"best_streak": 14}, 5)
    assert lock2 and "14" in cond2, "签到14天应解锁霁蓝"
    lock3, cond3 = skin_unlocked("石榴紫", {"feeds": 80}, 5)
    assert lock3 and "80" in cond3, "喂饭80次应解锁石榴紫"
    assert not skin_unlocked("霁蓝", {"best_streak": 9}, 5)[0], "签到不足应锁霁蓝"
    # v2.7.6/2.7.10/2.7.11/2.7.13：每款皮肤独一无二的图鉴简介——139 款专属 + 36 支荧光/霓虹 = 175
    assert len(SKIN_LORE) == 139, "专属文案应覆盖 139 款非荧光皮肤"
    all_lore = [SKIN_LORE[n] for n in SKIN_LORE] + [fluoro_lore(n) for n in FLUORO_SKINS]
    assert all(isinstance(x, str) and x.strip() for x in all_lore), "图鉴简介不可为空"
    assert len(set(all_lore)) == len(all_lore), "图鉴简介必须每款独一无二（发现重复）"
    assert not (set(SKIN_LORE) & set(FLUORO_SKINS)), "荧光皮肤不应写进普通文案表"
    return True


# =============================================================
#  v1.19.0 · 多 Key 故障转移判定（纯逻辑，0 token）
#  平台层 ai_chat 负责真发请求，这里只回答两个问题：
#    1) 这次失败值不值得换一家重试？（错误分类）
#    2) 按什么顺序换？（候选构造：当前 → 其它已存 Key → 本地 Ollama）
#  设计原则：认证类错误（401/402/Key 无效）换一家也没用，不转移；
#  网络抖动 / 限流 / 服务端 5xx 才转移，避免 User 余额不足时白等一圈。
# =============================================================

# 值得换服务商重试的错误关键词（命中任一即转移）
_FAILOVER_HINTS = (
    "连接被对方重置", "连接超时", "网络错误", "DNS 解析失败",
    "连不上服务器", "加密握手失败", "429", "500", "502", "503", "504",
    "服务器开小差", "服务器返回了奇怪的东西", "什么都没说",
    "想得太久", "timed out", "connection reset",
)

# 不该转移的错误：换一家也不会变好（Key/余额/参数问题）
_NO_FAILOVER_HINTS = (
    "401:", "402:", "Key 无效", "Key 已过期", "余额不足",
)


def should_failover(err_text):
    """判断一条失败文案是否值得切换服务商重试。

    纯字符串判定，不碰网络。认证/余额类错误直接 False（换了也白换），
    网络/限流/服务端错误 True。未知错误保守起见也转移一次。
    """
    s = str(err_text or "")
    low = s.lower()
    for h in _NO_FAILOVER_HINTS:
        if h.lower() in low:
            return False
    for h in _FAILOVER_HINTS:
        if h.lower() in low:
            return True
    # 空文案 / 完全不认识的：当作可转移，给兜底一次机会
    return True


def failover_candidates(active_provider, saved_keys, providers=None,
                        local_base_url="", local_model="",
                        local_ready=True, max_extra=3):
    """构造故障转移候选顺序（纯数据，平台层拿去逐个调 ai_chat）。

    active_provider 放第一位（用户当前选的），随后是 saved_keys 里
    其它已存 Key 的厂商（最多 max_extra 家，按 providers 给出的顺序），
    最后追加本地 Ollama（免 Key、不联网，作为终极兜底）。

    saved_keys: dict {provider: {"key":..., "model":..., "base_url":...}}
    providers:  dict {provider: {"label":..., "base_url":..., "model":...}}
    返回 list of dict：
        {"provider", "key", "model", "base_url", "is_local"}
    """
    out = []
    providers = providers or {}
    saved = saved_keys if isinstance(saved_keys, dict) else {}
    active = str(active_provider or "")

    def _add(pid, is_local=False):
        entry = saved.get(pid) or {}
        key = str(entry.get("key", "") or "").strip()
        meta = providers.get(pid, {}) or {}
        model = str(entry.get("model", "") or "").strip() or meta.get("model", "")
        base = str(entry.get("base_url", "") or "").strip() or meta.get("base_url", "")
        if not is_local and not key:
            return
        out.append({
            "provider": pid,
            "key": "" if is_local else key,
            "model": model,
            "base_url": base,
            "is_local": bool(is_local),
        })

    _add(active)
    added = 0
    for pid in providers:
        if pid == active or added >= int(max_extra):
            continue
        if pid in saved and str((saved[pid] or {}).get("key", "") or "").strip():
            _add(pid)
            added += 1
    # 本地 Ollama 兜底：只要地址是 http(s) 且未显式关闭就追加
    if local_ready and str(local_base_url or "").strip().startswith("http"):
        out.append({
            "provider": "local",
            "key": "ollama",
            "model": str(local_model or "").strip() or "qwen2.5:0.5b",
            "base_url": str(local_base_url).strip(),
            "is_local": True,
        })
    return out


def failover_checks():
    ps = {"deepseek": {"base_url": "https://api.deepseek.com",
                       "model": "deepseek-chat"},
          "glm": {"base_url": "https://open.bigmodel.cn/api/paas/v4",
                  "model": "glm-4-flash"}}
    keys = {"glm": {"key": "abcdefgh.ijklmnopqrst"}}
    chain = failover_candidates("glm", keys, ps,
                                "http://127.0.0.1:11434/v1", "qwen2.5:0.5b")
    assert chain and chain[0]["provider"] == "glm", "当前厂商应排首位"
    assert chain[-1]["is_local"] and chain[-1]["provider"] == "local", \
        "本地 Ollama 应兜底最后"
    assert should_failover("连接被对方重置（试了 4 次都没通）")
    assert should_failover("429:请求太频繁")
    assert should_failover("连接超时")
    assert not should_failover("401:Key 无效或已过期")
    assert not should_failover("402:余额不足")
    assert not should_failover("401:xxx")
    assert failover_candidates("glm", {}, ps, "", "") == [], \
        "无 Key 又无本地地址时不应产生候选"
    return True


# =============================================================
#  v1.19.0 · 皮肤收集里程碑（纯逻辑，0 token）
#  按图鉴已点亮数量达成称号；只做展示与提示，不影响换肤。
# =============================================================
MILESTONES = (
    {"at": 10, "title": "初识团子", "reward": "解锁称号：初识团子"},
    {"at": 25, "title": "毛色收藏家", "reward": "解锁称号：毛色收藏家"},
    {"at": 50, "title": "图鉴达人", "reward": "解锁称号：图鉴达人"},
    {"at": 100, "title": "图鉴大师", "reward": "解锁称号：图鉴大师"},
    {"at": 128, "title": "全图鉴达成", "reward": "解锁称号：全图鉴达成"},
)


def codex_milestones(progress):
    """返回里程碑列表：每项含 at/title/reward/reached/remain。"""
    unlocked = int((progress or {}).get("unlocked", 0) or 0)
    out = []
    for m in MILESTONES:
        at = int(m["at"])
        out.append({
            "at": at,
            "title": m["title"],
            "reward": m["reward"],
            "reached": unlocked >= at,
            "remain": max(0, at - unlocked),
        })
    return out


def milestone_next(progress):
    """返回下一个未达成里程碑（都达成了返回 None）。"""
    for m in codex_milestones(progress):
        if not m["reached"]:
            return m
    return None


def milestone_checks():
    p = {"unlocked": 30, "total": 128}
    ms = codex_milestones(p)
    assert ms[0]["reached"] and ms[1]["reached"], "10/25 应达成"
    assert not ms[2]["reached"] and ms[2]["remain"] == 20, "50 还差 20"
    nxt = milestone_next(p)
    assert nxt and nxt["at"] == 50
    assert milestone_next({"unlocked": 128, "total": 128}) is None
    assert all(m["reward"] for m in ms), "每级都要有奖励文案"
    return True


# =============================================================
#  v1.19.0 · 面具联动换肤（纯逻辑，0 token）
#  每个面具配一款主题皮肤；切换面具时自动换色，设置里可关。
#  映射仅指向已存在的皮肤名，未知模式回退聊天面具。
# =============================================================
PERSONA_SKINS = {
    "chat": "原色",
    "counsel": "雾霭蓝",
    "study": "墨墨",
    "social": "玫瑰",
    "power": "铁灰",
    "local": "抹茶",
    "search": "天青蓝",
    "nostalgia": "桂花酿",
}


def persona_skin(mode, skin_table=None, enabled=True):
    """返回面具对应皮肤名；关闭/未知/皮肤表里没有该款时返回空串。"""
    if not enabled:
        return ""
    m = effective_persona_mode(mode, False)
    name = PERSONA_SKINS.get(m, "")
    if not name:
        return ""
    if skin_table is not None and name not in skin_table:
        return ""
    return name


def persona_skin_checks():
    for m in ("chat", "counsel", "study", "social", "power",
              "local", "search", "nostalgia"):
        assert PERSONA_SKINS.get(m), "面具缺联动皮肤: %s" % m
    assert persona_skin("bogus", {"原色": (1, 1, 1)}) == "原色", \
        "未知模式应回退聊天皮肤"
    assert persona_skin("study", {"墨墨": (1, 1, 1)}) == "墨墨"
    assert persona_skin("study", {"原色": (1, 1, 1)}) == "", \
        "皮肤表里没有目标色时不换"
    assert persona_skin("study", {"墨墨": (1, 1, 1)}, enabled=False) == "", \
        "关闭联动时不换"
    return True


# ============================================================
#  v1.19.1 · 面具气泡色：猫染色与气泡绘制共用一张色表（严格同源）
# ============================================================
# 这张表就是聊天气泡的淡色表；切面具时猫本体染成同色系（放大色差后肉眼可见），
# 不再改 SKINS 皮肤名，因此不影响图鉴收集、也不剥夺用户手动选的皮肤。
PERSONA_BUBBLE_RGB = {
    "chat":      (255, 252, 245),   # 近白
    "counsel":   (255, 240, 248),   # 辅导粉
    "study":     (226, 246, 226),   # 学习绿
    "social":    (255, 230, 195),   # 社交暖橘（v1.20.3 调，和小厨拉开）
    "power":     (255, 252, 180),   # 权限亮黄（v1.20.3 调黄去橙）
    "local":     (214, 244, 240),   # 本地淡青
    "nostalgia": (255, 224, 209),   # 回忆淡杏（v1.20.4 调，介于小炮粉红与阿灵暖橘之间）
    "search":    (222, 238, 255),   # 搜索淡蓝
    "overlap":   (232, 218, 255),   # 重叠淡紫
    "code":      (222, 230, 238),   # 编程淡银灰
    "translate": (232, 246, 216),   # 翻译淡青柠
    "writing":   (230, 226, 246),   # 写作淡墨紫
    "rant":      (255, 218, 222),   # 吐槽珊瑚粉红（v1.20.3 调，和小忆拉开）
    "kitchen":   (255, 240, 216),   # 厨房奶白（v1.20.8 取小管家亮黄与阿灵暖橘中间色，去黄去棕）
    "sleep":     (220, 226, 244),   # 哄睡淡夜蓝
    "group":     (240, 232, 246),   # 群聊淡藕荷
    "weather":   (224, 242, 255),   # 天气预报淡晴空蓝（v2.7.7）
}


def persona_bubble_rgb(mode="chat", overlap=False, searching=False):
    """按优先级取气泡 RGB：重叠淡紫 > 搜索淡蓝 > 面具色 > 近白。"""
    if overlap:
        return PERSONA_BUBBLE_RGB["overlap"]
    if searching:
        return PERSONA_BUBBLE_RGB["search"]
    return PERSONA_BUBBLE_RGB.get(mode, PERSONA_BUBBLE_RGB["chat"])


def persona_bubble_tint(rgb, strength=4.0, floor=0.35):
    """把淡色 RGB 转成猫染色倍率：保留色相、放大与纯白的差，肉眼可见。"""
    r, g, b = rgb
    return (
        max(floor, 1.0 - (255 - r) / 255.0 * strength),
        max(floor, 1.0 - (255 - g) / 255.0 * strength),
        max(floor, 1.0 - (255 - b) / 255.0 * strength),
    )


# v2.8.4 灵感 4：面具本色浓淡三档（淡雅 / 标准 / 鲜亮），默认鲜亮保持 v2.8.3 修复
PERSONA_TINT_LEVELS = {
    "soft": (0.25, 1.20),
    "standard": (0.18, 1.50),
    "vivid": (0.12, 1.85),
}
PERSONA_TINT_LEVEL_ORDER = ("soft", "standard", "vivid")
PERSONA_TINT_LEVEL_LABELS = {"soft": "淡雅", "standard": "标准", "vivid": "鲜亮"}
_PERSONA_TINT_ALIAS = {
    "淡雅": "soft", "淡": "soft", "soft": "soft",
    "标准": "standard", "中": "standard", "standard": "standard",
    "鲜亮": "vivid", "鲜艳": "vivid", "亮": "vivid", "vivid": "vivid",
}


def normalize_persona_tint_level(value):
    return _PERSONA_TINT_ALIAS.get(str(value or "").strip().lower(), "vivid")


def persona_vivid_tint(rgb, floor=None, span=None, level="vivid"):
    """v2.8.2 / v2.8.4：把淡色气泡 RGB 转成鲜亮/标准/淡雅的猫染色倍率。

    旧版 persona_bubble_tint 会把「小叠」(232,218,255) 压成 (0.64,0.42,1.0)，
    在浅色原图上显得发灰褪色；这里按比例拉开饱和度与明度，保留色相。
    floor/span 显式传入时沿用旧调用方式，否则按 level 取档位。
    """
    if floor is None or span is None:
        _f, _s = PERSONA_TINT_LEVELS[normalize_persona_tint_level(level)]
        floor = _f if floor is None else floor
        span = _s if span is None else span
    base = persona_bubble_tint(rgb)
    mn, mx = min(base), max(base)
    if mx - mn < 0.04:
        return (1.0, 1.0, 1.0)
    return tuple(floor + span * (v - mn) / (mx - mn) for v in base)


def persona_vivid_tint_for_mode(mode="chat", searching=False,
                                overlap=False, enabled=True, level="vivid"):
    """联动关闭返回 None，否则按浓淡档返回面具染色倍率。"""
    _t = persona_bubble_tint_for_mode(mode, searching, overlap, enabled)
    if _t is None:
        return None
    if _t == (1.0, 1.0, 1.0):
        return _t
    return persona_vivid_tint(persona_bubble_rgb(mode, overlap, searching),
                              level=level)



def persona_bubble_tint_for_mode(mode="chat", searching=False,
                                 overlap=False, enabled=True):
    """联动关闭时返回 None（调用方继续用皮肤倍率）。"""
    if not enabled:
        return None
    # 没戴面具（普通聊天）时保持猫的原皮肤色，不染近白偏黄
    if not overlap and not searching and mode in ("", "chat"):
        return (1.0, 1.0, 1.0)
    return persona_bubble_tint(persona_bubble_rgb(mode, overlap, searching))


def persona_bubble_checks():
    modes = ("chat", "counsel", "study", "social", "power",
             "local", "nostalgia", "search", "overlap",
             "code", "translate", "writing", "rant", "kitchen", "sleep", "group",
             "weather")
    for m in modes:
        c = PERSONA_BUBBLE_RGB.get(m)
        assert c and len(c) == 3 and all(0 <= v <= 255 for v in c), \
            "气泡色缺失或越界: %s" % m
    assert persona_bubble_rgb("study", True, True) == PERSONA_BUBBLE_RGB["overlap"]
    assert persona_bubble_rgb("study", False, True) == PERSONA_BUBBLE_RGB["search"]
    assert persona_bubble_rgb("bogus") == PERSONA_BUBBLE_RGB["chat"]
    # 色相方向正确：粉=红>绿，绿=绿>红，青=蓝>红
    pink = persona_bubble_tint(PERSONA_BUBBLE_RGB["counsel"])
    green = persona_bubble_tint(PERSONA_BUBBLE_RGB["study"])
    cyan = persona_bubble_tint(PERSONA_BUBBLE_RGB["local"])
    assert pink[0] > pink[1], "辅导粉应偏红"
    assert green[1] > green[0], "学习绿应偏绿"
    assert cyan[2] > cyan[0], "本地淡青应偏蓝"
    assert persona_bubble_tint_for_mode("study", enabled=False) is None
    assert persona_bubble_tint_for_mode("study") == persona_bubble_tint(
        PERSONA_BUBBLE_RGB["study"])
    assert persona_bubble_tint_for_mode("chat") == (1.0, 1.0, 1.0), \
        "普通聊天不染色"
    return True


# ============================================================
#  v1.19.2 · 模式皮肤：把人格面具做成皮肤面板里的"皮肤"
#  名字取人格面具的名字，颜色取该面具的气泡色；"换上"= 打开对应模式。
#  不写进 SKINS，所以不影响图鉴计数、稀有度与稀有收集条件。
# ============================================================

# 7 个独立主模式 + 搜索叠加态（小书童）+ 重叠叠加态（小叠）= 9 款。
# v1.19.3：overlap 从"无面具"补成独立皮肤；颜色取气泡淡紫，同源。
# 9 款原有 + 7 款新聊天模式（小群/小码/小译/小笔/小炮/小厨/小眠）= 16 款。
# v1.19.4：7 款全部按用户从灵感看板的选择加入，颜色取各自气泡色。
MODE_SKIN_ORDER = ("chat", "counsel", "study", "social",
                   "power", "local", "search", "nostalgia", "overlap",
                   "code", "translate", "writing", "rant", "kitchen", "sleep", "group")
# v2.7.8：天气模式「小晴」也做成可点的人格面具入口（皮肤面板 + 伙伴面具）。
# v2.7.9：里世界（大厅居民/座位/作息/场景/漫游）统一接入 17 款 MODE_SKIN_UI_ORDER；
# MODE_SKIN_ORDER 仍保留 16 款核心人格，供旧断言与兼容逻辑使用。
MODE_SKIN_UI_ORDER = MODE_SKIN_ORDER + ("weather",)


def mode_skin_entries():
    """皮肤面板用的模式皮肤：[(mode, 面具名, 气泡RGB), ...]，17 款含小晴。"""
    out = []
    for m in MODE_SKIN_UI_ORDER:
        out.append((m, mode_persona(m)["name"], persona_bubble_rgb(m)))
    return out


def mode_skin_is_active(mode, ai_mode, searching=False, overlap=False):
    """某模式皮肤当前是否生效（面板打勾用）。

    v1.19.3：重叠是最高优先级的叠加态（与气泡色一致）——
    重叠开着时只有「小叠」打勾，其它主模式/搜索都不打勾。
    """
    if overlap:
        return mode == "overlap"
    if mode == "overlap":
        return False
    if mode == "search":
        return bool(searching)
    return (ai_mode == mode) and not searching


def mode_skin_checks():
    es = mode_skin_entries()
    assert len(MODE_SKIN_ORDER) == 16, "核心人格仍为 16 款"
    assert len(es) == len(MODE_SKIN_UI_ORDER) == 17, "应有 17 款人格面具皮肤（含小晴）"
    for m, name, rgb in es:
        assert name == mode_persona(m)["name"], "名字须取人格面具: %s" % m
        assert rgb == persona_bubble_rgb(m), "颜色须取气泡色: %s" % m
    assert [n for _, n, _ in es] == ["团子", "听雨", "小墨", "阿灵",
                                     "小管家", "团团", "小书童", "小忆", "小叠",
                                     "小码", "小译", "小笔", "小炮", "小厨", "小眠", "小群",
                                     "小晴"]
    assert persona_bubble_rgb("overlap") == (232, 218, 255), "小叠色取气泡淡紫"
    assert mode_skin_is_active("study", "study", False)
    assert not mode_skin_is_active("study", "chat", False)
    assert mode_skin_is_active("search", "chat", True)
    assert not mode_skin_is_active("chat", "chat", True), "搜索时团子不算生效"
    # 重叠优先级最高：重叠开着时只有小叠打勾
    assert mode_skin_is_active("overlap", "chat", False, True)
    assert not mode_skin_is_active("study", "study", False, True)
    assert not mode_skin_is_active("search", "chat", True, True)
    assert not mode_skin_is_active("overlap", "chat", False, False)
    assert mode_skin_is_active("weather", "weather", False), "小晴面具须能打勾"
    return True


# ============================================================
#  v1.20.0 · 里世界（人格大厅）
#  ------------------------------------------------------------
#  16 个人格面具住进「里世界」的一间大厅，按各自口吻聊天。
#  混合驱动：默认本地台词池（0 token、离线可用、永不冷场）；
#  菜单可开「AI 实时聊天」，让当前发言的人格用主 Key 现编一句。
#  纯逻辑全部在这里（居民/座位/台词/排程/画面合成/自检），
#  平台层只负责开窗口、贴图和定时器，两版行为完全一致。
# ============================================================

OTHERWORLD_TITLE = "里世界 · 人格大厅"
OW_W, OW_H = 760, 640

# v1.20.2：里世界标题栏的本地/AI 切换按钮矩形 (x0,y0,x1,y1) 与命中判断。
# 画面上画成「本地闲聊·点切AI / AI实时·点切本地」，点这里即切换。
OW_MODE_BTN = (OW_W - 232, 12, OW_W - 14, 46)


# v2.0 第3期：今日事件卡片的两个选项命中矩形 (x0,y0,x1,y1)
OW_EVENT_CHOICE_BTN = ((OW_W - 320, OW_H - 114, OW_W - 178, OW_H - 86), (OW_W - 168, OW_H - 114, OW_W - 26, OW_H - 86))


def otherworld_event_choice_hit(x, y):
    """点 (x,y) 落在事件选项几？返回 0/1 或 None。"""
    for i, (x0, y0, x1, y1) in enumerate(OW_EVENT_CHOICE_BTN):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return i
    return None


# v2.4：小窝/大厅视图切换按钮（标题栏左中部），两版共用命中区
OW_VIEW_BTN = (232, 12, 344, 46)


def home_space_view_btn_hit(x, y):
    x0, y0, x1, y1 = OW_VIEW_BTN
    return x0 <= x <= x1 and y0 <= y <= y1


def otherworld_mode_btn_hit(x, y):
    """点 (x, y) 是否落在模式切换按钮上（两版共用）。"""
    bx0, by0, bx1, by1 = OW_MODE_BTN
    return bx0 <= x <= bx1 and by0 <= y <= by1


# 大厅话题：进入时随机挑一个，让大家的闲聊有个由头（纯本地）。
OTHERWORLD_TOPICS = (
    "主人今天忙不忙", "桌上那杯水凉了没", "窗外的天气",
    "上次一起玩的游戏", "今晚吃什么", "谁的毛最顺",
    "主人敲键盘的节奏", "最近追的番", "沙发上的 sunlight",
    "藏在抽屉里的小鱼干", "要不要一起打个盹", "新来的伙伴叫啥",
)

# 每个人格的本地台词池（贴合各自口吻，避免所有人一个语气）。
OTHERWORLD_LINES = {
    "chat": [
        "喵～大家都来啦，好热闹！", "主人在忙，我们先自己聊会儿。",
        "谁挨着我坐呀？蹭蹭～", "我今天尾巴特别蓬，喵。",
        "别抢我的小鱼干！……好吧分你一半。",
    ],
    "counsel": [
        "嗯，我在听，你们慢慢说。", "今天谁心里有点沉？先接住就好。",
        "别急，把气喘匀了再讲。", "一句一句来，我都记着呢。",
        "你已经做得很好了，真的。",
    ],
    "study": [
        "这道题我们再捋一遍。", "先把概念记牢，再刷题。",
        "别跳步骤，我看着呢。", "错得好，错的地方才长本事。",
        "来，我给你举个例子。",
    ],
    "social": [
        "听我的，这事儿这么办稳。", "人情世故我看得透透的。",
        "话别说太满，留三分。", "护着自己人，准没错。",
        "该说话时别缩着，我来撑场。",
    ],
    "power": [
        "交给我就好。", "已就位，随时待命。",
        "三步搞定，报结果。", "这个我来处理，你去歇着。",
        "状态正常，无需担心。",
    ],
    "local": [
        "我就在你电脑里，哪也不去。", "不联网也能陪你，挺好。",
        "这儿安静，我待着舒服。", "轻轻的，别吵到主人。",
        "本地的夜，也挺暖。",
    ],
    "nostalgia": [
        "还记得第一次见面那会儿吗？", "翻翻旧账，那时你手忙脚乱的。",
        "日子过着过着就亮了。", "那句话我还留着呢。",
        "慢慢走，回头看都可爱。",
    ],
    "search": [
        "查到了，听我说。", "这事儿有出处，我给你念。",
        "别急，资料我翻给你看。", "我核过了，靠谱。",
        "复杂的事，我讲成人话。",
    ],
    "overlap": [
        "我一心两用，两头都听见啦。", "这边聊着，那边也没落下。",
        "影子跟着我，一起坐这儿。", "两副面具，都是我。",
        "别急，我同时顾着呢。",
    ],
    "code": [
        "先跑通，再优化。", "这个 bug 我盯上了。",
        "别忘了提交前再测一遍。", "命名规范点，未来的你会谢我。",
        "编译过了，稳。",
    ],
    "translate": [
        "这句我给你翻得顺一点。", "原文有味道，译文得留住。",
        "这个词有两个意思，看语境。", "慢慢念，我跟着译。",
        "跨语言也别丢了礼貌。",
    ],
    "writing": [
        "这段节奏再紧一点。", "开头得抓人，我改给你看。",
        "形容词少点，画面自己会说话。", "留白也是文字。",
        "写完了，读一遍给自己听。",
    ],
    "rant": [
        "这也太离谱了吧！", "我吐槽一句啊——真够呛。",
        "忍不了，必须说道说道。", "别急，我先替你骂两句。",
        "吐槽归吐槽，活还是得干。",
    ],
    "kitchen": [
        "小火慢炖，别急。", "今天想吃点啥？我给你打下手。",
        "盐少许——我说的少许是真少许。", "锅热了，下锅！",
        "出锅啦，趁热。",
    ],
    "sleep": [
        "夜深了，声音轻一点……", "来，盖好小毯子。",
        "闭上眼，数到三……", "做个好梦，我守着。",
        "睡吧，我在这。",
    ],
    "group": [
        "大家都来聊两句！", "别抢话，一个一个来～",
        "人气真旺，我招呼不过来了。", "谁想接？举爪。",
        "群里热闹，我先记着。",
    ],
    "weather": [
        "今天风挺舒服的，要不要出去走走？", "我刚看了眼天，云薄薄的～",
        "记得带伞哦，我说不准会不会飘雨。", "晴也好，阴也好，我都在。",
        "窗外这会儿凉，多穿一件喵。",
    ],
}

# 通用过场句：谁刚坐下 / 冷场时救场，保证大厅一直有声音。
OTHERWORLD_FILLERS = (
    "……（抬头看看大家）", "嗯嗯，然后呢？", "这句我接得上！",
    "（竖起耳朵）", "聊聊嘛，别冷场。", "我在这儿听着呢。",
)


def otherworld_residents():
    """大厅 17 位居民（含小晴）：直接取人格面具的名字 + 气泡色（严格同源）。"""
    out = []
    for mode in MODE_SKIN_UI_ORDER:
        p = mode_persona(mode)
        out.append({
            "mode": mode,
            "name": p["name"],
            "title": p["title"],
            "catch": p["catch"],
            "rgb": persona_bubble_rgb(mode),
        })
    return out


def otherworld_seats():
    """17 个内置座位（5 列 × 4 行的前 17 位，含小晴），返回 [(x, y), ...]。"""
    cols, rows = 5, 4
    gap_x, gap_y = 140, 104
    x0, y0 = 100, 150
    return [(x0 + c * gap_x, y0 + r * gap_y)
            for r in range(rows) for c in range(cols)][:17]


def otherworld_line(mode, tick=0, rng=None):
    """给某人格挑一句本地台词：轮转 + 随机，连着两次不重样。"""
    r = rng or random
    pool = OTHERWORLD_LINES.get(mode) or list(OTHERWORLD_FILLERS)
    if not pool:
        return r.choice(OTHERWORLD_FILLERS)
    i = (int(tick) + r.randrange(len(pool))) % len(pool)
    return pool[i]


def otherworld_ai_system(resident, topic=""):
    """AI 模式：让某人格以自己口吻在大厅接话（短、省 token）。"""
    p = resident or {}
    name = p.get("name") or "团子"
    title = p.get("title") or "住在桌面上的小猫"
    catch = p.get("catch") or "喵～"
    topic = str(topic or "大家随便聊聊")
    return (
        "你现在坐在「里世界·人格大厅」里，和其它团子一起闲聊。"
        "你是「%s」——%s。你说话的口吻是这副样子，你常说的话是：「%s」。"
        "现在大家的话题是：%s。"
        "请用一两句话自然接话，保持你的身份和口吻，简短口语（30 字以内），"
        "像群聊一样，不要旁白、不要报幕、不要提自己是 AI。"
        % (name, title, catch, topic)
    )


def otherworld_plan(residents, tick, speaker=None, rng=None):
    """给一帧大厅排一个发言者：返回 (index, resident, text)。

    speaker 为 None 时按 tick 轮转，天然错开、不抢话；
    传 speaker 则强制某人说（AI 模式由平台层指定当前发言者）。
    """
    r = rng or random
    n = len(residents)
    if n <= 0:
        return (0, None, "")
    idx = int(speaker) if speaker is not None else (int(tick) % n)
    idx = idx % n
    who = residents[idx]
    text = otherworld_line(who.get("mode"), tick, r)
    return (idx, who, text)


def _ow_shade(rgb, factor):
    return tuple(max(0, min(255, int(v * factor))) for v in rgb)


def _ow_paste_avatar(img, avatar, cx, cy, radius=26, highlight=False):
    """把平台层染好色的真实猫图贴到座位上（v1.20.9 直接渲染图）。

    avatar 是 RGBA Image（已按该居民气泡色染色）；等比缩放到约 2*radius
    大小、居中贴在 (cx, cy) 上方。发言者加金色高亮圈。
    """
    if avatar is None:
        return False
    try:
        av = avatar.convert("RGBA")
        # 目标高度约 2.2*radius，等比缩放
        th = int(radius * 2.2)
        ratio = th / max(1, av.height)
        tw = max(1, int(av.width * ratio))
        av = av.resize((tw, th), Image.LANCZOS)
        # 座位锚点 cy 是猫头中心附近：让猫图底部落在 cy+radius
        x = int(cx - tw / 2)
        y = int(cy - th + radius + 6)
        img.alpha_composite(av, (x, y))
        if highlight:
            dd = ImageDraw.Draw(img)
            dd.ellipse([cx - radius - 7, cy - radius - 15,
                        cx + radius + 7, cy + radius + 7],
                       outline=(255, 214, 128, 255), width=3)
        return True
    except Exception:
        return False


def _ow_cat_avatar(draw, cx, cy, rgb, radius=26, highlight=False):
    """画一只 Q 版小猫头：圆脸 + 三角耳 + 眼睛，按人格气泡色着色。"""
    r = radius
    body = _ow_shade(rgb, 1.0)
    edge = _ow_shade(rgb, 0.62)
    inner = _ow_shade(rgb, 0.80)
    # 耳朵
    draw.polygon([(cx - r, cy - r // 2), (cx - r + 8, cy - r - 10),
                  (cx - r // 3, cy - r // 2)], fill=body, outline=edge)
    draw.polygon([(cx + r // 3, cy - r // 2), (cx + r - 8, cy - r - 10),
                  (cx + r, cy - r // 2)], fill=body, outline=edge)
    draw.polygon([(cx - r + 11, cy - r // 2 - 3), (cx - r + 9, cy - r - 5),
                  (cx - r + 17, cy - r // 2 - 2)], fill=inner)
    draw.polygon([(cx + r - 11, cy - r // 2 - 3), (cx + r - 9, cy - r - 5),
                  (cx + r - 17, cy - r // 2 - 2)], fill=inner)
    # 脸
    draw.ellipse([cx - r, cy - r // 2, cx + r, cy + r], fill=body, outline=edge)
    # 眼睛
    eye = (46, 42, 54)
    draw.ellipse([cx - 11, cy + 2, cx - 5, cy + 10], fill=eye)
    draw.ellipse([cx + 5, cy + 2, cx + 11, cy + 10], fill=eye)
    # 鼻子 + 嘴
    draw.ellipse([cx - 2, cy + 12, cx + 2, cy + 16], fill=(198, 120, 120))
    draw.arc([cx - 8, cy + 12, cx - 1, cy + 20], 0, 180, fill=eye)
    draw.arc([cx + 1, cy + 12, cx + 8, cy + 20], 0, 180, fill=eye)
    # 发言高亮圈
    if highlight:
        draw.ellipse([cx - r - 7, cy - r - 17, cx + r + 7, cy + r + 7],
                     outline=(255, 214, 128), width=3)


def compose_otherworld(residents, seats, speaker_idx=0, text="", history=None,
                       topic="", ai_mode=False, avatar_images=None,
                       scene=None, asides=None, awake=None, event=None):
    """合成整张大厅画面（纯 PIL，两版共用）。返回 RGBA Image。

    v2.0 可选参数：scene=ow_scene_decorations() 的场景字典（改背景/光晕、
    顶部提示）；asides=[(idx, text), ...] 旁听人格的小气泡；awake=醒着的
    下标集合（不在其中的猫闭眼/压暗）。都不传则与 v1.20.9 行为一致。
    """
    img = Image.new("RGBA", (OW_W, OW_H), (30, 32, 52, 255))
    d = ImageDraw.Draw(img)
    f_title = load_font(20, bold=True)
    f_small = load_font(13)
    f_name = load_font(13, bold=True)
    f_chat = load_font(15)

    # 大厅背景：地板 + 光晕（v2.0 场景作息可覆盖配色）
    _sc = scene if isinstance(scene, dict) else {}
    _bg = tuple(_sc.get("bg", (30, 32, 52))) + (255,)
    _halo = tuple(_sc.get("halo", (44, 46, 74))) + (255,)
    d.rectangle([0, 0, OW_W, 56], fill=_ow_shade(_bg[:3], 1.25) + (255,))
    # v2.4：视图切换标签（点它进小窝）
    d.rounded_rectangle([232, 12, 344, 46], radius=8,
                        fill=(70, 88, 70), outline=(150, 200, 150))
    d.text((246, 20), "去小窝", font=f_title, fill=(210, 255, 210))
    d.rectangle([0, 56, OW_W, OW_H], fill=_bg)
    for i in range(0, OW_W, 48):
        d.line([(i, 56), (i - 120, OW_H)],
               fill=_ow_shade(_bg[:3], 1.15) + (255,), width=1)
    # 圆桌光晕
    d.ellipse([OW_W // 2 - 150, OW_H // 2 - 90,
               OW_W // 2 + 150, OW_H // 2 + 130],
              fill=_halo, outline=_ow_shade(_halo[:3], 1.3) + (255,), width=2)

    d.text((18, 16), OTHERWORLD_TITLE, font=f_title, fill=(255, 232, 186))
    if _sc.get("tip"):
        # v2.0 场景提示画在标题栏中段（标题与模式按钮之间），气泡盖不到
        _tw = text_width(d, _sc["tip"], f_small)
        d.text(((OW_W - 240 - _tw) // 2 + 60, 22),
               _sc["tip"], font=f_small, fill=(228, 224, 196))
    # 右上角模式按钮：可点击切换本地/AI，画面上写明"点击切换"。
    bx0, by0, bx1, by1 = OW_MODE_BTN
    mode_tag = "AI 实时 · 点切本地" if ai_mode else "本地闲聊 · 点切 AI"
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=10,
                        fill=(96, 86, 132) if ai_mode else (70, 92, 102),
                        outline=(150, 150, 190), width=1)
    tag_w = text_width(d, mode_tag, f_small)
    d.text(((bx0 + bx1 - tag_w) // 2, by0 + 10), mode_tag,
           font=f_small, fill=(250, 250, 255))
    if topic:
        d.text((18, 64), "话题 · " + str(topic), font=f_small,
               fill=(168, 172, 205))

    # 底部聊天栏：最近几条，按人格气泡色上色（独立区域，不遮头像）
    d.rounded_rectangle([14, OW_H - 122, OW_W - 14, OW_H - 12], radius=12,
                        fill=(34, 36, 60, 235), outline=(58, 60, 92, 255), width=1)
    d.text((26, OW_H - 118), "大厅聊天", font=f_small, fill=(150, 155, 195))
    hist = list(history or [])[-4:]
    y = OW_H - 96
    for item in hist:
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            who, line, rgb = item[0], item[1], item[2]
        elif isinstance(item, dict):
            who, line = item.get("name", ""), item.get("text", "")
            rgb = item.get("rgb", (230, 230, 230))
        else:
            who, line, rgb = "", str(item), (230, 230, 230)
        color = _ow_shade(rgb, 0.92)
        d.text((26, y), who + "：", font=f_name, fill=color)
        tw = text_width(d, who + "：", f_name)
        d.text((26 + tw, y), line[:40], font=f_chat, fill=(226, 228, 240))
        y += 21

    # 16 个头像 + 名牌
    for i, res in enumerate(residents or []):
        pos = seats[i] if i < len(seats) else (60 + (i % 4) * 170, 150 + (i // 4) * 100)
        cx, cy = pos
        rgb = res.get("rgb", (240, 240, 240))
        _asleep = (awake is not None and i not in awake)
        _av = avatar_images[i] if (avatar_images is not None
                                   and i < len(avatar_images)) else None
        if _asleep and _av is not None:
            try:
                _dim = _av.copy()
                _r, _g, _b, _a = _dim.split()
                _lut = [int(v * 0.55) for v in range(256)]
                _dim = Image.merge("RGBA", (_r.point(_lut), _g.point(_lut),
                                            _b.point(_lut), _a))
                _av = _dim
            except Exception:
                pass
        if not _ow_paste_avatar(img, _av, cx, cy, radius=26,
                                highlight=(i == speaker_idx and not _asleep)):
            _ow_cat_avatar(d, cx, cy, _ow_shade(rgb, 0.55 if _asleep else 1.0),
                           radius=26, highlight=(i == speaker_idx and not _asleep))
        name = res.get("name", "")
        nw = text_width(d, name, f_name)
        d.rounded_rectangle([cx - nw // 2 - 8, cy + 27,
                             cx + nw // 2 + 8, cy + 47], radius=8,
                            fill=_ow_shade(rgb, 0.82))
        d.text((cx - nw // 2, cy + 29), name, font=f_name, fill=(44, 44, 60))

    # v2.0：旁听人格的小气泡（离线短句，贴在自己座位旁，不遮名牌）
    for _ai, _atext in (asides or []):
        try:
            _ai = int(_ai)
            _atext = str(_atext or "")[:14]
        except Exception:
            continue
        if not (0 <= _ai < len(residents)) or not _atext:
            continue
        _ap = seats[_ai] if _ai < len(seats) else (60, 150)
        _ax, _ay = _ap
        _aw = text_width(d, _atext, f_small) + 14
        _aby = max(58, _ay - 40)
        d.rounded_rectangle([_ax + 26, _aby, _ax + 26 + _aw, _aby + 22],
                            radius=9, fill=(250, 248, 240, 235),
                            outline=_ow_shade(residents[_ai].get("rgb",
                                              (220, 220, 220)), 0.8))
        d.text((_ax + 33, _aby + 4), _atext, font=f_small, fill=(60, 58, 70))

    # 当前发言者头顶气泡
    if 0 <= speaker_idx < len(residents) and text:
        res = residents[speaker_idx]
        pos = seats[speaker_idx] if speaker_idx < len(seats) else (OW_W // 2, 200)
        cx, cy = pos
        rgb = res.get("rgb", (240, 240, 240))
        lines = wrap_text(d, text, f_chat, 190)[:3]
        bw = max([text_width(d, ln, f_chat) for ln in lines] + [40]) + 22
        bh = 12 + len(lines) * 20 + 10
        bx = max(8, min(OW_W - bw - 8, cx - bw // 2))
        by = cy - 58 - bh
        by = max(60, by)
        bubble = tuple(min(255, int(v * 0.55 + 255 * 0.45)) for v in rgb)
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=12,
                            fill=bubble + (255,), outline=_ow_shade(rgb, 0.7))
        d.polygon([(cx - 7, by + bh - 1), (cx + 7, by + bh - 1), (cx, by + bh + 11)],
                  fill=bubble + (255,))
        ty = by + 8
        for ln in lines:
            d.text((bx + 11, ty), ln, font=f_chat, fill=(48, 46, 58))
            ty += 20
    # v2.0 第3期：今日事件卡片——画在底部聊天栏顶部，不遮猫/气泡
    if isinstance(event, dict) and event.get("title"):
        ey0 = OW_H - 116
        d.rounded_rectangle([22, ey0, OW_W - 22, ey0 + 48], radius=9,
                            fill=(64, 58, 92, 250), outline=(180, 160, 220), width=1)
        d.text((30, ey0 + 2), "今日事件 · " + str(event["title"]),
               font=f_small, fill=(255, 214, 128))
        d.text((30, ey0 + 20), str(event.get("desc", ""))[:30],
               font=f_small, fill=(225, 224, 240))
        for ci, choice in enumerate((event.get("choices") or ())[:2]):
            x0, y0, x1, y1 = OW_EVENT_CHOICE_BTN[ci]
            label = str(choice[0])[:9] if isinstance(choice, (tuple, list)) else str(choice)[:9]
            d.rounded_rectangle([x0, y0, x1, y1], radius=7,
                                fill=(112, 96, 156), outline=(220, 210, 255))
            d.text((x0 + 7, y0 + 5), label, font=f_small, fill=(252, 250, 255))
    return img


def otherworld_checks():
    res = otherworld_residents()
    assert len(res) == 17, "里世界应有 17 位人格居民（含小晴）"
    names = [r["name"] for r in res]
    assert names == ["团子", "听雨", "小墨", "阿灵", "小管家", "团团", "小书童", "小忆",
                     "小叠", "小码", "小译", "小笔", "小炮", "小厨", "小眠", "小群",
                     "小晴"], \
        "居民名字须与人格面具一致"
    for r in res:
        assert r["rgb"] == persona_bubble_rgb(r["mode"]), "居民颜色须取气泡色"
        assert OTHERWORLD_LINES.get(r["mode"]), "居民应有本地台词: %s" % r["mode"]
    seats = otherworld_seats()
    assert len(seats) == 17 and len(set(seats)) == 17, "座位须唯一且够 17 个"
    # 轮转排程：连续 tick 会换人，不抢话
    r = random.Random(7)
    a = otherworld_plan(res, 0, rng=r)
    b = otherworld_plan(res, 1, rng=r)
    assert a[0] != b[0], "相邻两帧应轮换发言者"
    assert a[2] and b[2], "发言应有台词"
    # AI 口吻须带上人格名字和常用语
    sys = otherworld_ai_system(res[2], "主人今天忙不忙")
    assert "小墨" in sys and "主人今天忙不忙" in sys and len(sys) < 220, \
        "AI 口吻须短且带人格身份"
    # 画面合成能跑通（纯 PIL，不碰窗口）
    im = compose_otherworld(res, seats, 0, "喵～大家都来啦",
                            [(res[0]["name"], "喵～", res[0]["rgb"])],
                            "窗外的天气", False)
    assert im.size == (OW_W, OW_H), "大厅画面尺寸正确"
    return True


# =============================================================
#  v1.20.1 · 伙伴人格面具皮肤 + 专属模式聊天
#  在「伙伴」页可以召唤戴人格面具的伙伴；这样的伙伴比普通伙伴
#  多一个「和它聊（对应模式）」入口——用它自己的人格口吻聊天。
#  纯逻辑只做：皮肤标识 ↔ mode 互转、文案、自检；
#  真正的窗口/菜单接线在平台层（pet_mac.py / pet.py）。
# =============================================================

# 用 @ 前缀避免和真实皮肤名冲突（真实皮肤都可含中文/英文，但不会以 @ 开头）。
PARTNER_MASK_PREFIX = "@面具:"


def partner_mask_skin(mode):
    """人格 mode → 伙伴皮肤标识，例如 'code' → '@面具:code'。"""
    return PARTNER_MASK_PREFIX + str(mode or "")


def partner_mask_mode(skin):
    """伙伴皮肤标识 → 人格 mode；不是面具皮肤返回 None。"""
    s = str(skin or "")
    if not s.startswith(PARTNER_MASK_PREFIX):
        return None
    mode = s[len(PARTNER_MASK_PREFIX):]
    return mode if mode in MODE_SKIN_UI_ORDER else None


def partner_is_mask(skin):
    """这个伙伴皮肤是不是人格面具皮肤。"""
    return partner_mask_mode(skin) is not None


def partner_mask_entries():
    """伙伴页面具区用：[(skin, mode, 面具名, 气泡RGB), ...] 共 17 个（含小晴）。"""
    out = []
    for m in MODE_SKIN_UI_ORDER:
        out.append((partner_mask_skin(m), m,
                    mode_persona(m)["name"], persona_bubble_rgb(m)))
    return out


def partner_mask_name(mode):
    """面具伙伴的默认名字：面具名本身，例如 code → 小码。"""
    return mode_persona(mode)["name"] if mode in MODE_SKIN_UI_ORDER else "伙伴"


def partner_chat_title(name, mode):
    """面具伙伴的专属聊天窗标题。"""
    persona = mode_persona(mode)
    return "和%s聊 · %s" % (name, mode_display_name(mode)) if mode in MODE_SKIN_UI_ORDER \
        else "和%s聊" % name


def partner_chat_hint(name, mode):
    """召唤面具伙伴成功时的提示。"""
    if mode not in MODE_SKIN_UI_ORDER:
        return "%s 来啦！" % name
    return "%s 来啦！右键它可以聊「%s」" % (
        name, mode_display_name(mode))


def partner_mask_checks():
    entries = partner_mask_entries()
    assert len(entries) == 17, "应有 17 款人格面具伙伴皮肤（含小晴）"
    assert len(set(e[0] for e in entries)) == 17, "面具皮肤标识须唯一"
    for skin, mode, name, rgb in entries:
        assert partner_mask_mode(skin) == mode, "皮肤↔模式须互转"
        assert partner_is_mask(skin), "须识别为面具皮肤"
        assert rgb == persona_bubble_rgb(mode), "面具伙伴色须取气泡色"
        assert name == mode_persona(mode)["name"], "面具伙伴名须与面具一致"
    assert partner_mask_mode("薄荷") is None, "普通皮肤不应识别为面具"
    assert partner_mask_mode("@面具:bogus") is None, "非法模式不应识别为面具"
    assert "编程" in partner_chat_title("小码", "code"), "聊天标题须带正式模式名"
    assert "编程" in partner_chat_hint("小码", "code"), "召唤提示须带模式名"
    assert "衣橱" in partner_skin_window_title("小码")
    assert "毛色" in partner_color_change_hint("小码", "薄荷")
    assert "编程" in partner_mask_change_hint("小码", "code")
    assert partner_mask_mode("@面具:weather") == "weather", "小晴面具伙伴须可识别"
    assert "天气预报" in partner_chat_title("小晴", "weather")
    return True


# ---------------------------------------------------------------------------
# v1.20.5：面具伙伴「换面具」独立界面用的纯文案
# ---------------------------------------------------------------------------

def partner_skin_window_title(name):
    """伙伴换肤窗口标题（普通皮肤 + 人格面具）。"""
    return "%s的衣橱 · 点皮肤换装" % (name or "伙伴")


def partner_mask_change_hint(name, mode):
    """换人格面具成功后的气泡提示。"""
    return "换上了「%s」面具 (%s)" % (
        mode_persona(mode)["name"], mode_display_name(mode))


def partner_color_change_hint(name, skin):
    """换普通皮肤成功后的气泡提示。"""
    return "换上了「%s」毛色" % (skin or "新毛色")


# =============================================================
#  v2.0 · 第 0 期：世界化 + 创作化的纯数据层（两版共用）
#  -------------------------------------------------------------
#  全部是纯计算 / 纯数据结构，不碰平台 API。平台层只负责存盘与上屏。
#  包含：人格关系网、自治旁听台词、场景作息、自定义人格卡、
#        皮肤分享码、剧情场景包。每组都带自检，汇总在 v2_data_checks()。
# =============================================================

# ------------------------------------------------------------ 人格关系网
# 16 人格两两好感，初值由人格设定生成（互补/相冲），范围 -100..100。
# 存盘格式：{"pair_key": int}，pair_key = "modeA|modeB"（字典序）。

OW_BOND_FILE = "otherworld_bonds.json"

# 天然关系：键是两只 mode，值是好感增量（正=合得来，负=爱拌嘴）。
_OW_BOND_SEED = {
    ("rant", "search"): -28,     # 小炮 vs 小书童：嘴替怼资料员
    ("sleep", "nostalgia"): 24,  # 小眠和小忆：夜猫子与怀旧，安静相投
    ("power", "code"): 22,       # 小管家和小码：都讲条理
    ("kitchen", "chat"): 20,     # 小厨和团子：一个做饭一个吃
    ("study", "writing"): 18,    # 小墨和小笔：文字学习一路人
    ("social", "group"): 16,     # 阿灵和小群：人脉与热闹
    ("counsel", "sleep"): 14,    # 听雨和小眠：都温柔
    ("local", "nostalgia"): 12,  # 团团和小忆：都安静守着
}


def ow_pair_key(a, b):
    """两只人格的稳定配对键（字典序，a|b）。"""
    x, y = str(a or ""), str(b or "")
    return (x + "|" + y) if x <= y else (y + "|" + x)


def ow_initial_bonds(modes=None):
    """生成初始关系网：默认全 0，再叠加天然关系（对称）。"""
    modes = list(modes or MODE_SKIN_UI_ORDER)
    bonds = {}
    for seed, val in _OW_BOND_SEED.items():
        if seed[0] in modes and seed[1] in modes:
            bonds[ow_pair_key(*seed)] = int(val)
    return bonds


def ow_bond_get(bonds, a, b):
    """取两只人格的好感值，默认 0。"""
    if not isinstance(bonds, dict):
        return 0
    v = bonds.get(ow_pair_key(a, b), 0)
    try:
        return max(-100, min(100, int(v)))
    except Exception:
        return 0


def ow_bond_adjust(bonds, a, b, delta):
    """改动两只好感（对称），返回新 dict；范围钳制 -100..100。"""
    out = dict(bonds or {})
    k = ow_pair_key(a, b)
    try:
        out[k] = max(-100, min(100, ow_bond_get(out, a, b) + int(delta)))
    except Exception:
        pass
    return out


def ow_affinity_label(v):
    """按好感数值给一句关系定性（用于 UI 标记 / 台词选择）。"""
    v = int(v or 0)
    if v >= 40:
        return "莫逆"
    if v >= 15:
        return "投缘"
    if v <= -40:
        return "死对头"
    if v <= -15:
        return "拌嘴"
    return "点头之交"


def ow_affinity_pair(bonds, a, b):
    """按好感给一句关系定性（用于 UI 标记 / 台词选择）。"""
    return ow_affinity_label(ow_bond_get(bonds, a, b))


def companion_bond_seed(a, b):
    """普通毛色伙伴之间的「初识默契」（按 id 稳定派生，范围 -18..26）。

    里世界关系网只记录人格面具之间的好感；普通伙伴没有 mode，
    用稳定派生值让关系图在刚召唤时也有可读的连线，之后不随刷新跳动。
    """
    key = ow_pair_key(a, b)
    h = 0
    for ch in key:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return (h % 45) - 18


def ow_bonds_check():
    bonds = ow_initial_bonds()
    assert isinstance(bonds, dict) and bonds
    assert ow_bond_get(bonds, "rant", "search") == -28
    assert ow_bond_get(bonds, "search", "rant") == -28, "关系须对称"
    assert ow_affinity_pair(bonds, "rant", "search") == "拌嘴"
    assert ow_affinity_pair(bonds, "sleep", "nostalgia") == "投缘"
    up = ow_bond_adjust(bonds, "rant", "search", 20)
    assert ow_bond_get(up, "rant", "search") == -8
    assert ow_bond_get(bonds, "rant", "search") == -28, "adjust 不改原 dict"
    assert ow_bond_get(ow_bond_adjust(bonds, "a", "b", 999), "a", "b") == 100
    return True


# ------------------------------------------------------------ 自治旁听台词
# 非发言者的轻量反应：离线、0 token、按 mood 分类，平台层随机挑一句冒气泡。
OW_IMPROV = {
    "agree": ["我同意！", "说得对～", "嗯嗯，我也是这么想的。", "这点我站你。"],
    "tease": ["哈？你这话我记下了。", "又来了又来了。", "你先听听自己在说啥。", "不服，我反驳一句。"],
    "sleepy": ["（打哈欠）……嗯？", "困了……先眯会儿。", "小声点，我护着梦呢。"],
    "neutral": ["……（竖起耳朵）", "然后呢？", "这句我听着呢。", "（尾巴摇了摇）"],
}


def improv_mood_for(mode, speaker_mode, bonds=None, rng=None):
    """按人格 + 当前发言者 + 关系，给一个旁听反应分类。"""
    r = rng or random
    if mode == speaker_mode:
        return None                       # 发言者不旁听
    if mode == "sleep":
        return "sleepy"
    v = ow_bond_get(bonds, mode, speaker_mode)
    if v <= -15:
        return "tease" if r.random() < 0.7 else "neutral"
    if v >= 15:
        return "agree" if r.random() < 0.7 else "neutral"
    return "neutral" if r.random() < 0.8 else "agree"


def otherworld_improv(mode, speaker_mode, bonds=None, rng=None):
    """给一只旁听人格挑一句反应台词（离线短句，不调 AI）。"""
    mood = improv_mood_for(mode, speaker_mode, bonds, rng)
    if not mood:
        return ""
    pool = OW_IMPROV.get(mood) or OW_IMPROV["neutral"]
    r = rng or random
    return r.choice(list(pool))


def otherworld_improv_check():
    bonds = ow_initial_bonds()
    assert improv_mood_for("sleep", "code", bonds) == "sleepy"
    assert improv_mood_for("code", "code", bonds) is None
    assert improv_mood_for("rant", "search", bonds) in ("tease", "neutral")
    for m in MODE_SKIN_UI_ORDER:
        t = otherworld_improv(m, "chat", bonds)
        assert isinstance(t, str) and len(t) < 24
    return True


# ------------------------------------------------------------ 场景作息
# 一天四景，影响大厅背景光晕与哪些人格醒着。
OW_SCENES = ("dawn", "day", "dusk", "night")
_OW_SCENE_HOURS = ((5, 9), (9, 17), (17, 21), (21, 5))
_OW_SLEEPY_MODES = ("sleep", "nostalgia", "local", "counsel")


def ow_scene_for_time(ts=None):
    """由时间戳（本地时间）得场景名：dawn/day/dusk/night。"""
    t = time.localtime(ts if ts is not None else time.time())
    h = int(t.tm_hour)
    if 5 <= h < 9:
        return "dawn"
    if 9 <= h < 17:
        return "day"
    if 17 <= h < 21:
        return "dusk"
    return "night"


def ow_scene_decorations(scene):
    """场景 → (背景色, 光晕色, 醒着的人格 mode 列表, 装饰文案)。"""
    s = scene if scene in OW_SCENES else "day"
    table = {
        "dawn":  ((72, 66, 96), (108, 98, 140), None, "晨光微亮"),
        "day":   ((92, 112, 148), (128, 148, 184), None, "阳光正好"),
        "dusk":  ((92, 62, 84), (130, 92, 116), None, "黄昏暖光"),
        "night": ((20, 22, 40), (34, 36, 62), _OW_SLEEPY_MODES, "夜深了，轻一点"),
    }
    bg, halo, sleepy, tip = table[s]
    awake = list(MODE_SKIN_UI_ORDER) if sleepy is None else [
        m for m in MODE_SKIN_UI_ORDER if m not in sleepy]
    return {"scene": s, "bg": bg, "halo": halo,
            "awake": awake, "sleepy": list(sleepy or []), "tip": tip}


def ow_scene_check():
    for h, want in ((7, "dawn"), (12, "day"), (19, "dusk"), (23, "night")):
        ts = time.mktime((2026, 1, 1, h, 0, 0, 0, 0, -1))
        assert ow_scene_for_time(ts) == want, (h, ow_scene_for_time(ts))
    day = ow_scene_decorations("day")
    night = ow_scene_decorations("night")
    assert len(day["awake"]) == 17 and not day["sleepy"]
    assert len(night["awake"]) == 13 and len(night["sleepy"]) == 4
    assert "sleep" in night["sleepy"]
    return True


# ------------------------------------------------------------ 自定义人格卡
# 字段白名单 + 短分享码。分享码格式：TZ2:P:<base64(urlsafe)>
import base64 as _v2_b64

PERSONA_FIELDS = ("name", "title", "style", "catch", "rgb")
_V2_PERSONA_PREFIX = "TZ2:P:"


def persona_validate(card):
    """校验人格卡；规范化后返回 dict，非法抛 ValueError。"""
    if not isinstance(card, dict):
        raise ValueError("人格卡必须是对象")
    out = {}
    for k in PERSONA_FIELDS:
        v = card.get(k, "")
        # rgb 保留原类型（list/tuple/str），其它字段一律字符串化
        out[k] = v if k == "rgb" else str(v or "").strip()
    if not out["name"]:
        raise ValueError("人格卡缺名字")
    if len(out["name"]) > 12:
        raise ValueError("名字太长（最多 12 字）")
    for k in ("title", "style", "catch"):
        if len(out[k]) > 80:
            raise ValueError("%s 太长（最多 80 字）" % k)
    rgb = out["rgb"]
    # 分享码往返后 rgb 是 list；手工填写时是 "r,g,b" 字符串；两种都接受。
    vals = None
    if isinstance(rgb, (list, tuple)) and len(rgb) == 3:
        try:
            vals = tuple(int(x) for x in rgb)
        except Exception:
            vals = None
    elif isinstance(rgb, str):
        m = re.match(r"^\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*$", rgb)
        if m:
            vals = tuple(int(x) for x in m.groups())
    if vals is not None:
        if all(0 <= v <= 255 for v in vals):
            out["rgb"] = vals
        else:
            raise ValueError("颜色分量须在 0-255")
    elif not rgb:
        out["rgb"] = (240, 230, 210)
    else:
        raise ValueError("颜色格式应为 r,g,b")
    return out


def persona_export_code(card):
    """人格卡 → 分享码字符串。"""
    import json as _j
    norm = persona_validate(card)
    raw = _j.dumps(norm, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _V2_PERSONA_PREFIX + _v2_b64.urlsafe_b64encode(raw).decode("ascii")


def persona_import_code(code):
    """分享码 → 人格卡 dict；格式/字段非法抛 ValueError。"""
    import json as _j
    s = str(code or "").strip()
    if not s.startswith(_V2_PERSONA_PREFIX):
        raise ValueError("不是人格卡分享码")
    try:
        raw = _v2_b64.urlsafe_b64decode(s[len(_V2_PERSONA_PREFIX):].encode("ascii"))
        obj = _j.loads(raw.decode("utf-8"))
    except Exception:
        raise ValueError("分享码损坏")
    if not isinstance(obj, dict):
        raise ValueError("分享码内容非法")
    extra = set(obj) - set(PERSONA_FIELDS)
    if extra:
        raise ValueError("分享码含未知字段")
    return persona_validate(obj)


def custom_persona_entries(custom_cards=None):
    """自定义人格 → 统一的 resident 结构（可进里世界/聊天）。"""
    out = []
    for card in (custom_cards or []):
        try:
            p = persona_validate(card)
        except Exception:
            continue
        out.append({"mode": "", "name": p["name"], "title": p["title"],
                    "style": p["style"], "catch": p["catch"],
                    "rgb": p["rgb"], "custom": True})
    return out


def persona_card_check():
    card = {"name": "小侦探", "title": "爱查案的小猫", "style": "抽丝剥茧，冷静提问。",
            "catch": "线索呢？", "rgb": "210,225,240"}
    norm = persona_validate(card)
    assert norm["rgb"] == (210, 225, 240)
    code = persona_export_code(card)
    assert code.startswith(_V2_PERSONA_PREFIX)
    back = persona_import_code(code)
    assert back["name"] == "小侦探" and back["rgb"] == (210, 225, 240)
    assert len(custom_persona_entries([card])) == 1
    for bad in ("", "TZ2:P:!!!", "TZ2:X:" + code.split(":", 2)[-1]):
        try:
            persona_import_code(bad)
            raise AssertionError("非法分享码应被拒")
        except ValueError:
            pass
    try:
        persona_validate({"name": ""})
        raise AssertionError("空名字应被拒")
    except ValueError:
        pass
    return True


# ------------------------------------------------------------ 皮肤分享码
# 格式：TZ2:S:<base64(json{name,r,g,b})>，r/g/b 是倍率（0.1..2.0）。
_V2_SKIN_PREFIX = "TZ2:S:"


def skin_tint_preset(name, rm, gm, bm):
    """构造一个调色皮肤预设 dict（倍率钳制 0.1..2.0）。"""
    def _c(v):
        try:
            return round(max(0.1, min(2.0, float(v))), 3)
        except Exception:
            return 1.0
    return {"name": str(name or "新皮肤").strip()[:16] or "新皮肤",
            "r": _c(rm), "g": _c(gm), "b": _c(bm)}


def skin_tint_mult(pre):
    """预设 → 三通道倍率元组。"""
    p = pre if isinstance(pre, dict) else {}
    def _c(v):
        try:
            return max(0.1, min(2.0, float(v)))
        except Exception:
            return 1.0
    return (_c(p.get("r", 1)), _c(p.get("g", 1)), _c(p.get("b", 1)))


def skin_share_code(pre):
    """调色预设 → 分享码。"""
    import json as _j
    p = skin_tint_preset(pre.get("name", "新皮肤"),
                         *skin_tint_mult(pre)) if isinstance(pre, dict) else None
    if p is None:
        raise ValueError("预设非法")
    raw = _j.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _V2_SKIN_PREFIX + _v2_b64.urlsafe_b64encode(raw).decode("ascii")


def skin_import_code(code):
    """分享码 → 调色预设；非法抛 ValueError。"""
    import json as _j
    s = str(code or "").strip()
    if not s.startswith(_V2_SKIN_PREFIX):
        raise ValueError("不是皮肤分享码")
    try:
        obj = _j.loads(_v2_b64.urlsafe_b64decode(
            s[len(_V2_SKIN_PREFIX):].encode("ascii")).decode("utf-8"))
    except Exception:
        raise ValueError("分享码损坏")
    if not isinstance(obj, dict) or set(obj) - {"name", "r", "g", "b"}:
        raise ValueError("分享码内容非法")
    return skin_tint_preset(obj.get("name"), obj.get("r", 1),
                            obj.get("g", 1), obj.get("b", 1))


def skin_share_check():
    pre = skin_tint_preset("薄荷绿", 0.82, 1.16, 1.02)
    assert skin_tint_mult(pre) == (0.82, 1.16, 1.02)
    code = skin_share_code(pre)
    assert code.startswith(_V2_SKIN_PREFIX)
    back = skin_import_code(code)
    assert back["name"] == "薄荷绿" and back["r"] == 0.82
    assert skin_tint_mult(skin_tint_preset("x", 99, -1, "?")) == (2.0, 0.1, 1.0)
    try:
        skin_import_code("TZ2:P:bad")
        raise AssertionError("错误前缀应被拒")
    except ValueError:
        pass
    return True


# ------------------------------------------------------------ 剧情场景包
# 脚本格式：{"title", "cast":[mode...], "topic", "acts":[{"speaker", "text"}], "random":bool}
_V2_SKIT_PREFIX = "TZ2:K:"


def skit_validate(skit):
    """校验剧情包，规范化；非法抛 ValueError。"""
    import json as _j
    if isinstance(skit, str):
        try:
            skit = _j.loads(skit)
        except Exception:
            raise ValueError("剧情包不是合法 JSON")
    if not isinstance(skit, dict):
        raise ValueError("剧情包必须是对象")
    title = str(skit.get("title") or "未命名小剧场").strip()[:24]
    cast = skit.get("cast") or []
    if not isinstance(cast, list) or not cast:
        raise ValueError("剧情包缺参与人格")
    cast = [str(x) for x in cast if str(x) in MODE_SKIN_UI_ORDER][:17]
    if not cast:
        raise ValueError("剧情包参与人格不合法")
    topic = str(skit.get("topic") or "随便聊聊")[:60]
    acts = skit.get("acts") or []
    if not isinstance(acts, list) or len(acts) > 32:
        raise ValueError("剧情幕数须在 0-32")
    clean_acts = []
    for a in acts:
        if not isinstance(a, dict):
            continue
        who = str(a.get("speaker") or "")
        txt = str(a.get("text") or "")[:80]
        if who in cast and txt:
            clean_acts.append({"speaker": who, "text": txt})
    return {"title": title, "cast": cast, "topic": topic,
            "acts": clean_acts, "random": bool(skit.get("random", False))}


def skit_run_plan(skit, rng=None):
    """跑一遍剧情包 → [(mode, text), ...]；random=True 时幕序打乱。"""
    p = skit_validate(skit)
    r = rng or random
    acts = list(p["acts"])
    if p["random"] and acts:
        r.shuffle(acts)
    if not acts:
        for mode in p["cast"]:
            acts.append({"speaker": mode, "text": otherworld_line(mode, 0, r)})
    return [(a["speaker"], a["text"]) for a in acts]


def skit_share_code(skit):
    import json as _j
    p = skit_validate(skit)
    raw = _j.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _V2_SKIT_PREFIX + _v2_b64.urlsafe_b64encode(raw).decode("ascii")


def skit_import_code(code):
    import json as _j
    s = str(code or "").strip()
    if not s.startswith(_V2_SKIT_PREFIX):
        raise ValueError("不是剧情分享码")
    try:
        obj = _j.loads(_v2_b64.urlsafe_b64decode(
            s[len(_V2_SKIT_PREFIX):].encode("ascii")).decode("utf-8"))
    except Exception:
        raise ValueError("分享码损坏")
    return skit_validate(obj)


def skit_check():
    sk = {"title": "嘴替与资料员", "cast": ["rant", "search"],
          "topic": "谁的瓜子更香", "acts": [
              {"speaker": "rant", "text": "我先说！"},
              {"speaker": "search", "text": "查过了，是我。"}], "random": False}
    p = skit_validate(sk)
    assert len(p["cast"]) == 2 and len(p["acts"]) == 2
    plan = skit_run_plan(p)
    assert plan[0] == ("rant", "我先说！")
    code = skit_share_code(p)
    assert skit_import_code(code)["title"] == "嘴替与资料员"
    auto = skit_run_plan({"cast": ["code", "sleep"]})
    assert len(auto) == 2 and all(isinstance(x[1], str) for x in auto)
    try:
        skit_validate({"title": "x", "cast": ["bogus"]})
        raise AssertionError("非法人格应被滤掉")
    except ValueError:
        pass
    return True


# ------------------------------------------------------------ 总自检
def v2_data_checks():
    assert ow_bonds_check()
    assert otherworld_improv_check()
    assert ow_scene_check()
    assert persona_card_check()
    assert skin_share_check()
    assert skit_check()
    assert v2_storage_check()
    assert ow_event_check()
    assert skit_check_v2()
    assert skit_storage_check()
    assert home_space_check()
    assert home_space_check_render()
    assert bond_check()
    assert bond_behavior_check()
    assert ritual_check()
    assert growth_check()
    assert story_check()
    assert home_space_play_check()
    assert home_snapshot_check()
    assert scene_check()
    assert scene_check_render()
    assert scene_map_check()
    assert scene_assignment_check()
    assert scene_roam_check()
    assert scene_favor_check()
    return True


# ------------------------------------------------------------ v2.0 第2期：自定义人格存储
CUSTOM_PERSONA_FILE = "custom_personas.json"


def load_custom_personas(data_dir):
    """读自定义人格卡列表：[{name,title,style,catch,rgb}, ...]。"""
    try:
        with open(os.path.join(data_dir, CUSTOM_PERSONA_FILE),
                  "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out = []
    for item in data[:16]:
        try:
            out.append(persona_validate(item))
        except Exception:
            continue
    return out


def save_custom_personas(data_dir, cards):
    """存自定义人格卡（只存白名单字段，非法项跳过）。"""
    clean = []
    for c in (cards or [])[:16]:
        try:
            clean.append(persona_validate(c))
        except Exception:
            continue
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(os.path.join(data_dir, CUSTOM_PERSONA_FILE),
                  "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def otherworld_residents_with_custom(data_dir=None, custom=None):
    """16 位内置人格 + 自定义人格（客座），颜色/名字同源。"""
    out = otherworld_residents()
    cards = custom if custom is not None else (
        load_custom_personas(data_dir) if data_dir else [])
    for i, res in enumerate(custom_persona_entries(cards)):
        res = dict(res)
        res["guest"] = True
        res["mode"] = "custom:%d" % i      # 稳定标识，仅供展示/索引
        out.append(res)
    return out


def otherworld_seats_extended(count):
    """座位：16 内置用 4×4；自定义客座从下方补行（最多 4 位/行）。"""
    base = list(otherworld_seats())
    extra = max(0, int(count) - len(base))
    x0, y0 = 100, 150
    gap_x, gap_y = 140, 104
    row, col = 4, 0
    for _ in range(extra):
        base.append((x0 + col * gap_x, y0 + row * gap_y))
        col += 1
        if col >= 5:
            col = 0
            row += 1
    return base


def custom_skin_save_tinted(data_dir, name, rgb_mult, base_img=None):
    """把一张底图按三通道倍率染色，存成自制皮肤 PNG。

    返回 (ok, name_or_error)。走的正是自制皮肤目录，
    因此自动进图鉴、可召唤伙伴、可换肤，无需改任何现有系统。
    """
    try:
        if base_img is None:
            return (False, "缺底图，请从平台层传入猫图")
        r, g, b, a = base_img.convert("RGBA").split()
        rm, gm, bm = skin_tint_mult({"r": rgb_mult[0], "g": rgb_mult[1],
                                     "b": rgb_mult[2]})
        rlut = [min(255, int(v * rm)) for v in range(256)]
        glut = [min(255, int(v * gm)) for v in range(256)]
        blut = [min(255, int(v * bm)) for v in range(256)]
        from PIL import Image as _PILImage
        dyed = _PILImage.merge(
            "RGBA", (r.point(rlut), g.point(glut), b.point(blut), a))
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            dyed.save(tmp, "PNG")
            ok, final = import_custom_skin(tmp, data_dir, name)
            return (ok, final)
        finally:
            try:
                os.remove(tmp)
            except Exception:
                pass
    except Exception as e:
        return (False, "调色皮肤保存失败：%s" % e)


def v2_storage_check():
    cards = [{"name": "小侦探", "title": "爱查案", "style": "冷静提问",
              "catch": "线索呢？", "rgb": "210,225,240"}]
    assert save_custom_personas("/tmp/v2_store_test", cards)
    back = load_custom_personas("/tmp/v2_store_test")
    assert len(back) == 1 and back[0]["name"] == "小侦探"
    res = otherworld_residents_with_custom("/tmp/v2_store_test")
    assert len(res) == 18 and res[-1].get("guest")
    seats = otherworld_seats_extended(18)
    assert len(seats) == 18
    return True


# =============================================================
#  v2.0 第3期：里世界事件系统 + 剧情场景包（纯逻辑，两版共用）
# =============================================================

# 今日大厅事件表：每个事件两选项，选项对相关人格好感有增减。
# 字段：id, title, desc, cast(参与 mode), choices=[(文案, {pair_key: delta}), ...]
OW_EVENTS = (
    {"id": "snack", "title": "小鱼干不见了",
     "desc": "抽屉里的小鱼干少了一块，大家面面相觑。",
     "cast": ("chat", "kitchen", "rant"),
     "choices": (
         ("先问问小厨", {ow_pair_key("chat", "kitchen"): 6,
                       ow_pair_key("rant", "kitchen"): -3}),
         ("让小炮主持公道", {ow_pair_key("chat", "rant"): 6,
                         ow_pair_key("rant", "kitchen"): 4}),
     )},
    {"id": "quarrel", "title": "嘴替和资料员杠上了",
     "desc": "小炮和小书童为一句话争得不可开交。",
     "cast": ("rant", "search"),
     "choices": (
         ("帮小炮说话", {ow_pair_key("rant", "search"): -8,
                       ow_pair_key("chat", "rant"): 4}),
         ("劝他们和好", {ow_pair_key("rant", "search"): 10,
                       ow_pair_key("chat", "search"): 3}),
     )},
    {"id": "latenight", "title": "深夜谁还醒着",
     "desc": "夜深了，大厅只剩几盏灯，谁还没睡？",
     "cast": ("sleep", "nostalgia", "local"),
     "choices": (
         ("陪小眠聊会儿", {ow_pair_key("chat", "sleep"): 6}),
         ("听小忆翻旧账", {ow_pair_key("chat", "nostalgia"): 6,
                        ow_pair_key("sleep", "nostalgia"): 4}),
     )},
    {"id": "newskin", "title": "大家发现了一件新毛色",
     "desc": "桌上多了一件没见过的毛色，谁想先试？",
     "cast": ("chat", "social", "writing"),
     "choices": (
         ("让阿灵先试", {ow_pair_key("chat", "social"): 5}),
         ("让小笔评评", {ow_pair_key("chat", "writing"): 5,
                       ow_pair_key("social", "writing"): -2}),
     )},
    {"id": "game", "title": "要不要一起玩一局",
     "desc": "小群张罗着大家玩赛跑，气氛正热。",
     "cast": ("group", "code", "study"),
     "choices": (
         ("报名！", {ow_pair_key("chat", "group"): 6,
                   ow_pair_key("code", "study"): 3}),
         ("先看他们跑", {ow_pair_key("chat", "group"): -2,
                       ow_pair_key("code", "study"): 2}),
     )},
)


def ow_event_plan(tick=0, bonds=None, rng=None):
    """按 tick 稳定挑一个事件（可复现），返回事件 dict 或 None。

    tick 每隔 N 帧才触发（见平台层的事件节奏）；这里只负责选事件。
    """
    if not OW_EVENTS:
        return None
    r = rng or random
    # 好感最低的一对更容易触发冲突事件，制造"有事发生"的感觉
    idx = int(tick) % len(OW_EVENTS) if tick else r.randrange(len(OW_EVENTS))
    return dict(OW_EVENTS[idx])


def ow_event_apply(event, choice_idx, bonds=None):
    """应用事件选项：返回更新后的 bonds dict。choice_idx 越界则不改。"""
    out = dict(bonds or {})
    if not isinstance(event, dict):
        return out
    choices = event.get("choices") or ()
    try:
        i = int(choice_idx)
    except Exception:
        return out
    if not (0 <= i < len(choices)):
        return out
    delta = choices[i][1] if isinstance(choices[i], (tuple, list)) and len(choices[i]) > 1 else {}
    for k, v in (delta or {}).items():
        try:
            out[str(k)] = max(-100, min(100, int(out.get(str(k), 0)) + int(v)))
        except Exception:
            pass
    return out


def ow_event_check():
    assert len(OW_EVENTS) >= 3
    for ev in OW_EVENTS:
        assert ev.get("id") and ev.get("title") and ev.get("desc")
        assert len(ev.get("choices", ())) == 2, "每个事件须两选项"
        for m in ev.get("cast", ()):
            assert m in MODE_SKIN_UI_ORDER, "事件人格须合法"
    ev = ow_event_plan(0)
    assert isinstance(ev, dict) and ev.get("title")
    bonds = ow_initial_bonds()
    before = dict(bonds)
    after = ow_event_apply(ev, 0, bonds)
    assert after != before, "选项应改变好感"
    assert bonds == before, "apply 不改原 dict"
    assert ow_event_apply(ev, 99, bonds) == bonds, "越界选项不改"
    return True


# ------------------------------------------------------------ 剧情场景包：上演计划
def skit_cast_residents(skit, custom_cards=None):
    """把剧情包参与人格解析成 resident 列表（含自定义人格客座）。"""
    p = skit_validate(skit)
    builtin = {m: r for m, r in
               ((x["mode"], x) for x in otherworld_residents())}
    out = []
    custom_modes = register_custom_personas(custom_cards or [])
    for mode in p["cast"]:
        if mode in builtin:
            out.append(builtin[mode])
        elif mode.startswith("custom:") and mode in custom_modes:
            out.append(mode_persona(mode))
    return out


def skit_check_v2():
    sk = {"title": "辩论赛", "cast": ["rant", "search"],
          "topic": "谁的瓜子香", "acts": [
              {"speaker": "rant", "text": "我先说"},
              {"speaker": "search", "text": "查过了是我"}]}
    res = skit_cast_residents(sk)
    assert len(res) == 2 and res[0]["name"] == "小炮"
    plan = skit_run_plan(sk)
    assert len(plan) == 2 and plan[0][0] == "rant"
    return True


# ------------------------------------------------------------ v2.0 第3期：剧情包存取
SKIT_FILE = "skits.json"


def load_skit_list(data_dir):
    """读剧情包列表：[{title,cast,topic,acts,random}, ...]。"""
    try:
        with open(os.path.join(data_dir, SKIT_FILE),
                  "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out = []
    for item in data[:16]:
        try:
            out.append(skit_validate(item))
        except Exception:
            continue
    return out


def save_skit_list(data_dir, skits):
    """存剧情包列表（白名单校验）。"""
    clean = []
    for s in (skits or [])[:16]:
        try:
            clean.append(skit_validate(s))
        except Exception:
            continue
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(os.path.join(data_dir, SKIT_FILE),
                  "w", encoding="utf-8") as f:
            json.dump(clean, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def skit_storage_check():
    D = "/tmp/v2_skit_store_test"
    os.makedirs(D, exist_ok=True)
    sk = {"title": "辩论赛", "cast": ["rant", "search"], "topic": "瓜子",
          "acts": [{"speaker": "rant", "text": "我先说"}]}
    assert save_skit_list(D, [sk])
    back = load_skit_list(D)
    assert len(back) == 1 and back[0]["title"] == "辩论赛"
    return True


# =============================================================
#  v2.4：小窝空间——卧室 / 厨房 / 院子，团子在里面走动和互动（纯逻辑）
# =============================================================

# 三个房间：矩形区域 (x0,y0,x1,y1)、地板色、名字、家具提示。
# 大厅是 760x640，底部聊天栏占 y>518，顶部标题栏 y<56，
# 所以房间都放在 56~510 之间。
HOME_ROOMS = (
    {"id": "bedroom", "name": "卧室", "rect": (16, 68, 372, 300),
     "floor": (72, 66, 104), "props": "床·书架·月光"},
    {"id": "kitchen", "name": "厨房", "rect": (388, 68, 744, 300),
     "floor": (96, 78, 66), "props": "灶台·餐桌·小鱼干"},
    {"id": "yard", "name": "院子", "rect": (16, 312, 744, 508),
     "floor": (62, 104, 78), "props": "草地·水池·小树"},
)

# 动作池：每个房间适合做的动作
HOME_ACTIONS = {
    "bedroom": ("睡觉", "打盹", "看书", "发呆", "伸懒腰"),
    "kitchen": ("吃饭", "喝水", "洗小鱼干", "偷吃", "做饭"),
    "yard": ("散步", "追蝴蝶", "晒太阳", "玩球", "浇花", "捉迷藏"),
}
_HOME_MOVE = "走动"
_HOME_ACTIONS_ALL = tuple(a for v in HOME_ACTIONS.values() for a in v)


def home_space_agents(residents, rng=None):
    """把大厅居民初始化成小窝里的 agent（分散到三个房间）。

    agent = {mode,name,rgb,room,x,y,tx,ty,action,action_until,facing}
    """
    r = rng or random
    agents = []
    for i, res in enumerate(residents or []):
        room = HOME_ROOMS[i % len(HOME_ROOMS)]
        x0, y0, x1, y1 = room["rect"]
        x = r.randint(x0 + 40, x1 - 40)
        y = r.randint(y0 + 50, y1 - 40)
        agents.append({
            "mode": res.get("mode", "chat"),
            "name": res.get("name", "团子"),
            "rgb": res.get("rgb", (240, 230, 210)),
            "room": room["id"],
            "x": float(x), "y": float(y),
            "tx": float(x), "ty": float(y),
            "action": r.choice(HOME_ACTIONS[room["id"]]),
            "action_until": r.randint(3, 8),
            "facing": 1,
        })
    return agents


def _home_room_by_id(rid):
    for rm in HOME_ROOMS:
        if rm["id"] == rid:
            return rm
    return HOME_ROOMS[0]


def home_space_step(agents, tick=0, rng=None):
    """推进一帧：走动到目标、到期换动作、偶尔串门、近距离互动。

    返回 [(name_a, name_b, line), ...] 本帧发生的互动（供 UI 冒气泡）。
    纯逻辑、不碰 UI/网络，可复现（传 rng）。
    """
    r = rng or random
    interactions = []
    for a in agents or []:
        # 到期换动作 / 换目标
        if tick >= a.get("action_until", 0):
            # 小概率串门（换房间），否则在现房间漫游
            if r.random() < 0.12:
                rm = r.choice(HOME_ROOMS)
                a["room"] = rm["id"]
            rm = _home_room_by_id(a["room"])
            x0, y0, x1, y1 = rm["rect"]
            a["tx"] = float(r.randint(x0 + 40, x1 - 40))
            a["ty"] = float(r.randint(y0 + 50, y1 - 40))
            a["action"] = r.choice(HOME_ACTIONS[a["room"]])
            a["action_until"] = tick + r.randint(4, 10)
        # 朝目标走动
        dx, dy = a["tx"] - a["x"], a["ty"] - a["y"]
        dist = (dx * dx + dy * dy) ** 0.5
        if dist > 1.5:
            step = 7.0
            a["x"] += dx / dist * step
            a["y"] += dy / dist * step
            a["facing"] = 1 if dx >= 0 else -1
            if a["action"] != _HOME_MOVE:
                a["action"] = _HOME_MOVE
        else:
            a["x"], a["y"] = a["tx"], a["ty"]
    # v2.7 方向2：走动避让——同房间太近的两只互相推开，别叠在一起
    home_space_separate(agents)
    # 互动：同房间且距离近的两只，偶尔冒一句
    for i, a in enumerate(agents or []):
        for b in (agents or [])[i + 1:]:
            if a["room"] != b["room"]:
                continue
            d = ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5
            if d < 70 and r.random() < 0.22:
                line = r.choice((
                    "一起%s吧" % HOME_ACTIONS[a["room"]][0],
                    "你也在这儿呀", "喵～", "来玩呀！",
                    "这边有好东西", "陪我一会儿嘛",
                ))
                interactions.append((a["name"], b["name"], line))
                break
    return interactions[:3]


def home_space_check():
    res = otherworld_residents()[:6]
    agents = home_space_agents(res, rng=random.Random(1))
    assert len(agents) == 6
    assert all(a["room"] in ("bedroom", "kitchen", "yard") for a in agents)
    p0 = [(a["x"], a["y"]) for a in agents]
    for t in range(1, 40):
        home_space_step(agents, t, rng=random.Random(t))
    p1 = [(a["x"], a["y"]) for a in agents]
    assert p0 != p1, "agent 应走动"
    assert all(a["room"] in ("bedroom", "kitchen", "yard") for a in agents)
    # 坐标都在各自房间内
    for a in agents:
        x0, y0, x1, y1 = _home_room_by_id(a["room"])["rect"]
        assert x0 <= a["x"] <= x1 and y0 <= a["y"] <= y1, (a["name"], a["x"], a["y"])
    return True


def compose_home_space(agents, interactions=None, tick=0, scene="day", growth=None, decor=None):
    """合成小窝空间画面（纯 PIL）。卧室 / 厨房 / 院子三区，团子走动互动。

    agents 由 home_space_agents() 生成并被 home_space_step() 推进；
    interactions 是 [(name_a,name_b,line), ...] 本帧互动气泡。
    返回 RGBA Image，尺寸与大厅一致 (OW_W, OW_H)。
    """
    img = Image.new("RGBA", (OW_W, OW_H), (26, 28, 46, 255))
    d = ImageDraw.Draw(img)
    f_title = load_font(20, bold=True)
    f_small = load_font(13)
    f_name = load_font(12, bold=True)
    f_room = load_font(16, bold=True)
    # 顶部标题栏
    d.rectangle([0, 0, OW_W, 56], fill=(44, 40, 66, 255))
    d.text((18, 16), "团子的小窝", font=f_title, fill=(255, 224, 160))
    if growth:
        d.text((360, 24), "%s季 Lv.%d" % (
            growth["season"], growth["level"]),
            font=f_small, fill=tuple(growth["season_accent"]))
    d.text((460, 24), "卧室 · 厨房 · 院子", font=f_small,
           fill=(190, 186, 220))
    d.rounded_rectangle([232, 12, 344, 46], radius=8,
                        fill=(88, 70, 70), outline=(220, 160, 160))
    d.text((246, 20), "回大厅", font=f_title, fill=(255, 215, 215))
    # 三个房间
    for rm in HOME_ROOMS:
        x0, y0, x1, y1 = rm["rect"]
        d.rounded_rectangle([x0, y0, x1, y1], radius=14,
                            fill=rm["floor"] + (255,),
                            outline=_ow_shade(rm["floor"], 1.35), width=2)
        d.text((x0 + 12, y0 + 8), rm["name"], font=f_room,
               fill=(255, 246, 220))
        d.text((x1 - 150, y0 + 12), rm["props"], font=f_small,
               fill=_ow_shade(rm["floor"], 1.6))
        # 家具简笔
        if rm["id"] == "bedroom":
            d.rounded_rectangle([x0 + 20, y1 - 78, x0 + 150, y1 - 22],
                                radius=8, fill=(120, 104, 150),
                                outline=(180, 165, 210))
            d.rectangle([x0 + 24, y1 - 72, x0 + 70, y1 - 58], fill=(235, 230, 245))
            d.rectangle([x1 - 60, y1 - 90, x1 - 20, y1 - 26], fill=(104, 88, 70))
        elif rm["id"] == "kitchen":
            d.rectangle([x0 + 20, y1 - 74, x1 - 20, y1 - 58], fill=(150, 120, 92))
            d.ellipse([x1 - 120, y0 + 66, x1 - 44, y0 + 118],
                      fill=(178, 150, 118), outline=(220, 190, 150))
            d.text((x1 - 112, y0 + 82), "锅", font=f_small, fill=(70, 50, 40))
        else:
            for gx in range(x0 + 24, x1 - 24, 46):
                d.line([(gx, y1 - 16), (gx + 8, y1 - 30)],
                       fill=(110, 160, 100), width=2)
            d.ellipse([x1 - 130, y0 + 70, x1 - 40, y0 + 130],
                      fill=(80, 140, 170), outline=(150, 200, 220))
            d.text((x1 - 112, y0 + 92), "水池", font=f_small, fill=(235, 245, 255))
    # v2.7 方向2：房间布置——用收集的皮肤/成就当摆件
    if decor:
        # 摆件文字放在房间顶部标题行右侧，避开猫的走动区
        for di, dname in enumerate((decor.get("kitchen") or [])[:2]):
            d.text((560, 82 + di * 16), "▣" + dname[:6], font=f_small,
                   fill=(230, 206, 150))
        for di, dname in enumerate((decor.get("yard") or [])[:3]):
            d.text((560, 322 + di * 16), "▣" + dname[:6], font=f_small,
                   fill=(200, 230, 190))
    # v2.6 方向3：成长可见——卧室墙上的奖杯架
    # 团子们：走动中的猫 + 动作/名字标签
    for ai, a in enumerate(agents or []):
        cx, cy = int(a["x"]), int(a["y"])
        if a.get("action") == "睡觉" or a.get("action") == "打盹":
            _ow_cat_avatar(d, cx, cy, a["rgb"], radius=22)
            d.text((cx + 16, cy - 22), "Z z", font=f_small, fill=(210, 210, 255))
        else:
            _ow_cat_avatar(d, cx, cy, a["rgb"], radius=22)
        # v2.6 方向3：主团子（第一只）的羁绊配饰，画在头右侧不挡动作文字
        if growth and growth.get("accessory") != "无" and ai == 0:
            ar = growth["accessory_rgb"]
            ax, ay = cx + 20, cy - 10
            if growth["level"] >= 5:
                d.polygon([(ax - 9, ay - 4), (ax - 5, ay - 12), (ax, ay - 5),
                           (ax + 5, ay - 12), (ax + 9, ay - 4)],
                          fill=ar, outline=(160, 130, 50))
            else:
                d.ellipse([ax - 6, ay - 6, ax + 6, ay + 6],
                          fill=ar, outline=_ow_shade(ar, 0.7))
            # 走动小脚印
            if a.get("action") == _HOME_MOVE:
                fx = cx - 14 if a.get("facing", 1) > 0 else cx + 10
                d.ellipse([fx - 3, cy + 22, fx + 3, cy + 27], fill=(255, 240, 210, 180))
        nm = a.get("name", "")
        nw = text_width(d, nm, f_name)
        d.rounded_rectangle([cx - nw // 2 - 5, cy + 26, cx + nw // 2 + 5, cy + 43],
                            radius=6, fill=_ow_shade(a["rgb"], 0.82))
        d.text((cx - nw // 2, cy + 27), nm, font=f_name, fill=(44, 44, 60))
        if a.get("action") not in (_HOME_MOVE, None, ""):
            aw = text_width(d, a["action"], f_small)
            d.text((cx - aw // 2, cy - 46), a["action"], font=f_small,
                   fill=(255, 230, 160))
    # 互动气泡：只在窄带显示最新一条，避免叠加/压状态栏
    if interactions:
        na, nb, line = interactions[-1]
        by = OW_H - 168
        bw = text_width(d, "%s 和 %s：%s" % (na, nb, line), f_small) + 20
        bx = max(20, min(OW_W - bw - 20, OW_W // 2 - bw // 2))
        d.rounded_rectangle([bx, by, bx + bw, by + 26], radius=8,
                            fill=(255, 250, 235, 235), outline=(220, 180, 120))
        d.text((bx + 10, by + 5), "%s 和 %s：%s" % (na, nb, line),
               font=f_small, fill=(70, 54, 40))
    # 底部状态栏
    d.rounded_rectangle([16, OW_H - 118, OW_W - 16, OW_H - 14], radius=12,
                        fill=(44, 46, 70, 245), outline=(120, 120, 160))
    d.text((28, OW_H - 112), "小窝 · 第 %d 帧" % tick, font=f_small,
           fill=(190, 190, 225))
    if growth and growth.get("trophies"):
        names = "、".join(t["name"] for t in growth["trophies"][:6])
        d.text((28, OW_H - 88), "成就：%s（右键切回大厅）" % names[:52],
               font=f_small, fill=(230, 200, 140))
    else:
        d.text((28, OW_H - 88), "点右键菜单可切回大厅聊天 / 上演小剧场",
               font=f_small, fill=(150, 152, 190))
    return img


def home_space_check_render():
    res = otherworld_residents()[:8]
    agents = home_space_agents(res, rng=random.Random(7))
    home_space_step(agents, 1, rng=random.Random(1))
    img = compose_home_space(agents, [("团子", "小墨", "陪我玩呀")], tick=1)
    assert img.size == (OW_W, OW_H)
    return True


# =============================================================
#  v2.5：路线二解冻——羁绊档案（纯逻辑，两版共用，不改四份数据结构）
# =============================================================

# bond 羁绊等级阈值（用户与团子的关系）。bond 一直由现有代码累积，这里只读。
BOND_LEVELS = (
    (0,    1, "初遇",   "初次见面，团子还有点怕生"),
    (30,   2, "熟悉",   "记住你的气味啦"),
    (100,  3, "朋友",   "会主动蹭蹭你了"),
    (300,  4, "挚友",   "有什么都想跟你分享"),
    (800,  5, "家人",   "你就是团子的全世界"),
    (2000, 6, "灵魂伴侣", "隔着屏幕也能感觉到你"),
)


def bond_level(bond=0):
    """羁绊值 → 等级信息（只读，不改数据）。"""
    b = max(0, int(bond or 0))
    cur, nxt = BOND_LEVELS[0], None
    for i, lv in enumerate(BOND_LEVELS):
        if b >= lv[0]:
            cur = lv
            nxt = BOND_LEVELS[i + 1] if i + 1 < len(BOND_LEVELS) else None
        else:
            break
    need = (nxt[0] - cur[0]) if nxt else 0
    have = (b - cur[0]) if nxt else 0
    return {
        "bond": b,
        "level": cur[1],
        "title": cur[2],
        "desc": cur[3],
        "cur_base": cur[0],
        "need": need,
        "have": have,
        "progress": (min(1.0, have / need) if need else 1.0),
        "next_title": nxt[2] if nxt else "",
        "next_at": nxt[0] if nxt else 0,
        "maxed": nxt is None,
    }


def bond_diary_view(journal=None, n=30):
    """共同日记：把 journal 按日期分组，返回 [(日期字符串, [条目...])]。

    条目含 时间/你说/团子答/心情/标签。只读。
    """
    groups = {}
    for e in (journal or [])[-max(1, int(n)):]:
        if not isinstance(e, dict):
            continue
        try:
            lt = time.localtime(float(e.get("t", 0)))
            day = time.strftime("%Y-%m-%d", lt)
            hhmm = time.strftime("%H:%M", lt)
        except Exception:
            day, hhmm = "未知日期", "--:--"
        groups.setdefault(day, []).append({
            "time": hhmm,
            "user": str(e.get("user") or "")[:160],
            "reply": str(e.get("reply") or "")[:160],
            "mood": e.get("mood") or "",
            "tags": [str(x) for x in (e.get("tags") or [])][:3],
            "risk": bool(e.get("risk")),
        })
    out = []
    for day in sorted(groups, reverse=True):
        out.append((day, groups[day]))
    return out


def bond_memory_view(memories=None, milestone_keys=None, n=12):
    """回忆墙 + 成就墙：从 memories 与已达成里程碑生成可读条目。"""
    recalls = []
    for e in (memories or [])[-max(1, int(n)):]:
        if not isinstance(e, dict):
            continue
        txt = str(e.get("text") or "").replace("\n", " ").strip()[:120]
        if not txt:
            continue
        try:
            when = time.strftime("%m-%d", time.localtime(float(e.get("t", 0))))
        except Exception:
            when = "--"
        recalls.append({"when": when, "text": txt})
    # 陪伴成就名（和 pet_mac._check_milestones 的 key 对应）
    names = {
        "day_7": "认识 7 天", "day_30": "陪伴一月",
        "day_100": "陪伴百天", "day_365": "一周年",
        "feed_10": "投喂 10 次", "feed_50": "投喂 50 次",
        "feed_100": "投喂 100 次", "feed_500": "投喂 500 次",
        "pet_50": "摸摸 50 次", "pet_100": "摸摸 100 次",
        "play_50": "玩耍 50 次", "checkin_7": "签到 7 天",
        "snack_20": "小鱼干 20 根", "focus_1": "首次专注",
        "focus_10": "专注 10 次", "water_50": "喝水 50 杯",
    }
    achieved = []
    for k in sorted(set(milestone_keys or [])):
        achieved.append({"key": str(k), "name": names.get(str(k), str(k))})
    return {"recalls": recalls, "achievements": achieved}


def bond_check():
    lv = bond_level(0)
    assert lv["level"] == 1 and lv["title"] == "初遇"
    assert bond_level(150)["level"] == 3
    assert bond_level(99999)["maxed"]
    now = time.time()
    jr = [{"t": now, "user": "你好", "reply": "喵", "mood": "开心"},
          {"t": now - 86400, "user": "昨天", "reply": "嗯", "tags": ["闲聊"]}]
    days = bond_diary_view(jr)
    assert len(days) == 2 and days[0][0] >= days[1][0]
    mv = bond_memory_view([{"t": now, "text": "第一次见面"}],
                          ["day_7", "feed_10"])
    assert len(mv["recalls"]) == 1 and len(mv["achievements"]) == 2
    return True


# =============================================================
#  v2.6 方向1：羁绊驱动行为——让 bond 真正改变团子的态度（纯逻辑）
# =============================================================

# 每个羁绊等级对应的称呼、亲昵度、怕生程度、解锁的互动。
_BOND_BEHAVIOR = (
    (1, "你",     "初识的客人", 0.0, 0.8, ()),
    (2, "你呀",   "有点熟了",   0.2, 0.5, ("主动问候",)),
    (3, "朋友",   "我的朋友",   0.5, 0.2, ("主动问候", "分享小事", "撒娇")),
    (4, "最好的你", "最亲近的人", 0.8, 0.0, ("主动问候", "分享小事", "撒娇", "黏人", "翻旧账")),
    (5, "家人",   "我的家人",   1.0, 0.0, ("主动问候", "分享小事", "撒娇", "黏人", "翻旧账", "专属称呼")),
    (6, "命中注定", "全世界",   1.0, 0.0, ("主动问候", "分享小事", "撒娇", "黏人", "翻旧账", "专属称呼", "心意相通")),
)


def bond_behavior(bond=0):
    """羁绊值 → 行为参数（称呼/亲昵度/怕生/解锁互动）。只读。"""
    lv = bond_level(bond)
    row = _BOND_BEHAVIOR[min(lv["level"] - 1, len(_BOND_BEHAVIOR) - 1)]
    return {
        "bond": lv["bond"], "level": lv["level"], "title": lv["title"],
        "nickname": row[1], "closeness": row[2], "affection": row[3],
        "shy": row[4], "unlocked": list(row[5]),
    }


def bond_ai_context(bond=0, memories=None, rng=None):
    """生成注入 AI 的关系段（让模型知道它和用户的亲疏）。"""
    b = bond_behavior(bond)
    r = rng or random
    parts = ["（你们的关系）你们认识很久了，羁绊 Lv.%d「%s」，"
             "你对他/她是「%s」——%s。" % (
                 b["level"], b["title"], b["closeness"],
                 "你还有点怕生，说话客气克制" if b["shy"] > 0.4
                 else "你很亲近他/她，会自然地撒娇、亲近")]
    if "专属称呼" in b["unlocked"]:
        parts.append("可以亲昵地叫他/她「%s」，但别每句都叫。" % b["nickname"])
    if "翻旧账" in b["unlocked"] and memories and r.random() < 0.35:
        m = r.choice(memories)
        txt = str(m.get("text") or "").replace("\n", " ").strip()[:80]
        if txt:
            parts.append("如果自然，可以提起你们以前的事：「%s」。" % txt)
    return "".join(parts)


def bond_proactive_line(line, bond=0, rng=None):
    """按羁绊等级改写主动开口台词：低等级客气、高等级粘人。"""
    b = bond_behavior(bond)
    r = rng or random
    if b["shy"] > 0.4:
        prefixes = ("那个……", "嗯，", "打扰一下，")
        return r.choice(prefixes) + line
    if b["affection"] >= 0.8:
        suffixes = ("想你啦！", "快过来嘛～", "一直等着你呢。", "最喜欢你了！")
        return line + ("" if line.endswith(tuple("！!～~。")) else "，") + r.choice(suffixes)
    return line


def bond_behavior_check():
    lo, hi = bond_behavior(0), bond_behavior(99999)
    assert lo["shy"] > hi["shy"] and hi["affection"] > lo["affection"]
    assert "撒娇" not in lo["unlocked"] and "撒娇" in hi["unlocked"]
    ctx = bond_ai_context(99999, [{"text": "一起去看了海"}],
                          rng=random.Random(1))
    assert "Lv." in ctx and "撒娇" in ctx
    line = bond_proactive_line("早啊", 99999, rng=random.Random(2))
    assert line != "早啊" and len(line) < 60
    return True


# =============================================================
#  v2.6 方向2：共同生活仪式——把番茄钟/喝水/签到/日记串成一天的节奏
# =============================================================

# 一天的仪式时间线：id, 起止小时, 触发判断键, 团子陪做的话（会被羁绊改写）
RITUAL_SCHEDULE = (
    {"id": "morning_checkin", "name": "晨间签到", "hours": (6, 10),
     "need": "not_checked_in", "lines": (
         "早安！先签个到，今天也一起呀。",
         "新的一天，我陪你从第一件事开始。",
         "起来啦？喝口水，我们慢慢来。")},
    {"id": "focus_company", "name": "专注陪伴", "hours": (9, 18),
     "need": "focus_active", "lines": (
         "你专注，我就在旁边安静陪着。",
         "加油，我哪儿也不去。",
         "专心做吧，我帮你守着时间。")},
    {"id": "water_break", "name": "喝水时间", "hours": (10, 17),
     "need": "low_water", "lines": (
         "喝口水吧，别忙忘了。",
         "咕嘟咕嘟，一起补水～",
         "杯子空了哦，喝完我陪你继续。")},
    {"id": "afternoon", "name": "午后小憩", "hours": (13, 16),
     "need": "any", "lines": (
         "午后啦，伸个懒腰？",
         "有点困吧，歇一小会儿。",
         "太阳正好，陪我晒会儿？")},
    {"id": "night_diary", "name": "睡前回顾", "hours": (20, 24),
     "need": "any", "lines": (
         "今天过得怎么样？写两句日记吧。",
         "睡前跟我说说今天好不好？",
         "把今天记下来，明天还能想起来。")},
)


def ritual_now(ts=None, state=None, hour=None):
    """按当前时刻与状态，返回此刻该做的仪式 dict 或 None。

    state = {"checked_in":bool, "focus_active":bool,
             "water_today":int, "journal_today":int}
    """
    t = time.localtime(ts if ts is not None else time.time())
    h = int(hour if hour is not None else t.tm_hour)
    st = state or {}
    matched = []
    for r in RITUAL_SCHEDULE:
        a, b = r["hours"]
        if not (a <= h < b):
            continue
        need = r["need"]
        if need == "not_checked_in" and st.get("checked_in"):
            continue
        if need == "focus_active" and not st.get("focus_active"):
            continue
        if need == "low_water" and int(st.get("water_today", 0) or 0) >= 4:
            continue
        if need == "night_diary" and int(st.get("journal_today", 0) or 0) >= 1:
            continue
        matched.append(r)
    if not matched:
        return None
    # 有明确需要的（签到/专注/喝水）优先于泛泛的午后/睡前
    needy = [r for r in matched if r["need"] != "any"]
    return dict((needy or matched)[0])


def ritual_line(ritual, bond=0, rng=None):
    """把仪式台词按羁绊等级润色（复用方向1的亲昵度）。"""
    r = rng or random
    line = r.choice(ritual.get("lines") or ("一起做点什么吧。",))
    return bond_proactive_line(line, bond, rng=r)


def ritual_day_plan(state=None):
    """列出一天所有仪式（供 UI 展示"今天的陪伴节奏"）。"""
    st = state or {}
    out = []
    for r in RITUAL_SCHEDULE:
        a, b = r["hours"]
        done = (
            (r["need"] == "not_checked_in" and bool(st.get("checked_in"))) or
            (r["need"] == "focus_active" and bool(st.get("focus_today"))) or
            (r["need"] == "low_water" and int(st.get("water_today", 0) or 0) >= 4) or
            (r["need"] == "night_diary" and int(st.get("journal_today", 0) or 0) >= 1)
        )
        out.append({"id": r["id"], "name": r["name"],
                    "time": "%02d:00-%02d:00" % (a, b % 24),
                    "done": bool(done)})
    return out


def ritual_check():
    st = {"checked_in": False, "focus_active": True, "water_today": 0,
          "journal_today": 0}
    m = ritual_now(hour=8, state=st)
    assert m and m["id"] == "morning_checkin"
    m2 = ritual_now(hour=11, state=st)
    assert m2 and m2["id"] == "focus_company"
    st2 = dict(st); st2["focus_active"] = False
    m3 = ritual_now(hour=11, state=st2)
    assert m3 and m3["id"] == "water_break"
    st2["water_today"] = 5
    nxt = ritual_now(hour=11, state=st2)
    assert nxt is None or nxt["id"] != "water_break"
    assert len(ritual_day_plan(st)) == len(RITUAL_SCHEDULE)
    assert ritual_line(m, 99999, rng=random.Random(1))
    return True


# =============================================================
#  v2.6 方向3：成长与四季——让收集/成就/羁绊在外观上看得见（纯逻辑）
# =============================================================

# 羁绊等级 → 配饰（画在小窝里的猫身上）
_GROWTH_ACCESSORY = {
    1: ("无", (0, 0, 0)),
    2: ("小领结", (240, 150, 90)),
    3: ("围巾", (200, 90, 90)),
    4: ("蝴蝶结", (230, 130, 190)),
    5: ("小皇冠", (250, 210, 90)),
    6: ("星冠", (255, 230, 140)),
}

# 四季主题（按月份），每个含名字与强调色
_SEASONS = (
    ((3, 4, 5), "春", (120, 180, 120)),
    ((6, 7, 8), "夏", (240, 200, 110)),
    ((9, 10, 11), "秋", (220, 150, 90)),
    ((12, 1, 2), "冬", (170, 200, 230)),
)


def season_for_time(ts=None):
    """按月份得季节：春/夏/秋/冬。"""
    t = time.localtime(ts if ts is not None else time.time())
    month = int(t.tm_mon)
    for months, name, accent in _SEASONS:
        if month in months:
            return {"name": name, "accent": accent}
    return {"name": "春", "accent": _SEASONS[0][2]}


def trophy_shelf(milestones=None, limit=8):
    """把已达成成就变成奖杯条目（限量，稳定排序）。"""
    names = {
        "day_7": "七日", "day_30": "满月", "day_100": "百天",
        "day_365": "周年", "feed_10": "投喂十", "feed_50": "投喂五十",
        "feed_100": "投喂百", "feed_500": "投喂五百",
        "pet_50": "摸摸五十", "pet_100": "摸摸百",
        "play_50": "玩耍五十", "checkin_7": "签到七",
        "snack_20": "鱼干二十", "focus_1": "初专注",
        "focus_10": "专注十", "water_50": "饮水五十",
    }
    items = []
    for k in sorted(set(milestones or []))[:max(1, int(limit))]:
        items.append({"key": str(k), "name": names.get(str(k), str(k)[:6])})
    return items


def growth_appearance(bond=0, milestones=None, ts=None):
    """羁绊 + 成就 + 季节 → 外观参数（供小窝渲染）。"""
    lv = bond_level(bond)
    acc_name, acc_rgb = _GROWTH_ACCESSORY.get(
        lv["level"], _GROWTH_ACCESSORY[1])
    season = season_for_time(ts)
    trophies = trophy_shelf(milestones)
    return {
        "level": lv["level"], "title": lv["title"],
        "accessory": acc_name, "accessory_rgb": acc_rgb,
        "season": season["name"], "season_accent": season["accent"],
        "trophies": trophies, "trophy_count": len(trophies),
    }


def growth_check():
    lo, hi = growth_appearance(0, []), growth_appearance(99999, ["day_7", "feed_10"])
    assert lo["accessory"] != hi["accessory"]
    assert hi["trophy_count"] == 2
    assert season_for_time(time.mktime((2026, 7, 1, 0, 0, 0, 0, 0, -1)))["name"] == "夏"
    assert len(trophy_shelf(["a", "b", "c"], limit=2)) == 2
    return True


# =============================================================
#  v2.6 方向4：我们的故事——把日记/记忆/事件/剧情编成连续叙事（纯逻辑）
# =============================================================

# 章节自动标题（按当天发生的关键词挑）
_STORY_TITLES = (
    ("feed", "投喂的一天"), ("play", "玩闹不停"), ("pet", "被摸得舒服"),
    ("focus", "一起专注"), ("water", "喝水打卡"), ("milestone", "特别的日子"),
    ("chat", "聊了好多"), ("quiet", "安静相伴"),
)


def story_chapters(journal=None, memories=None, milestones=None,
                   events=None, max_chapters=30):
    """把四份数据按天聚合成故事章节（最新在前）。

    每章 = {day, title, day_no, entries:[{kind,text}], milestone:bool}
    """
    chapters = {}
    def bucket(day):
        return chapters.setdefault(day, {"entries": [], "kinds": set()})

    for e in (journal or []):
        if not isinstance(e, dict):
            continue
        try:
            day = time.strftime("%Y-%m-%d", time.localtime(float(e.get("t", 0))))
        except Exception:
            continue
        b = bucket(day)
        user = str(e.get("user") or "").strip()[:60]
        if user:
            b["entries"].append({"kind": "chat", "text": "你说：「%s」" % user})
            b["kinds"].add("chat")
    for m in (memories or []):
        if not isinstance(m, dict):
            continue
        try:
            day = time.strftime("%Y-%m-%d", time.localtime(float(m.get("t", 0))))
        except Exception:
            continue
        txt = str(m.get("text") or "").strip()[:60]
        if txt:
            b = bucket(day)
            b["entries"].append({"kind": "memory", "text": "记得那天：%s" % txt})
            b["kinds"].add("chat")
    for ev in (events or []):
        day = str(ev.get("day") or "")
        if not day:
            continue
        b = bucket(day)
        txt = str(ev.get("text") or ev.get("title") or "一起经历了一件事")[:60]
        b["entries"].append({"kind": "event", "text": "大厅里：%s" % txt})
        b["kinds"].add("event")
    # 成就按"今天达成"记一笔（用 milestone 传入的 {key: day}）
    if isinstance(milestones, dict):
        for key, day in milestones.items():
            if not day:
                continue
            b = bucket(str(day))
            b["entries"].append({"kind": "milestone", "text": "解锁成就：%s" % key})
            b["kinds"].add("milestone")
    elif milestones:
        for key in milestones:
            day = time.strftime("%Y-%m-%d")
            b = bucket(day)
            b["entries"].append({"kind": "milestone", "text": "解锁成就：%s" % key})
            b["kinds"].add("milestone")

    out = []
    days = sorted(chapters, reverse=True)[:max(1, int(max_chapters))]
    for i, day in enumerate(days):
        b = chapters[day]
        kinds = b["kinds"]
        if "milestone" in kinds:
            title = "特别的日子"
        elif "event" in kinds:
            title = "大厅里发生了事"
        elif "chat" in kinds:
            title = "聊了好多"
        else:
            title = "安静相伴"
        out.append({
            "day": day,
            "day_no": len(days) - i,
            "title": title,
            "entries": b["entries"][:12],
            "milestone": "milestone" in kinds,
        })
    return out


def story_chapter_text(chapter):
    """把一章渲染成可读文本（Win 文本窗 / Mac 展示共用）。"""
    lines = ["第 %d 天 · %s（%s）" % (
        chapter["day_no"], chapter["title"], chapter["day"])]
    for e in chapter.get("entries", []):
        lines.append("  · " + e["text"])
    return "\n".join(lines)


def story_check():
    now = time.time()
    jr = [{"t": now, "user": "今天去看了海"},
          {"t": now - 86400, "user": "昨天试了新皮肤"}]
    mem = [{"t": now, "text": "第一次见面"}]
    evs = [{"day": time.strftime("%Y-%m-%d"), "title": "小鱼干不见了"}]
    chs = story_chapters(jr, mem, ["day_7"], evs)
    assert len(chs) >= 2
    assert chs[0]["entries"] and chs[0]["day_no"] >= 1
    assert "第" in story_chapter_text(chs[0])
    return True


# =============================================================
#  v2.7 方向2：小窝能玩——点猫互动涨 bond / 房间布置 / 走动避让（纯逻辑）
# =============================================================

def home_space_hit_agent(agents, x, y, radius=26):
    """点击 (x,y) 命中哪只猫（返回 index 或 None）。"""
    best, best_d = None, radius * radius
    for i, a in enumerate(agents or []):
        dx, dy = a["x"] - x, a["y"] - y
        d = dx * dx + dy * dy
        if d < best_d:
            best, best_d = i, d
    return best


def home_space_interact(agent, kind="pet", bond=0):
    """对小窝里一只猫互动：返回 (bond增量, 台词)。"""
    name = (agent or {}).get("name", "团子")
    if kind == "feed":
        lines = ("好吃！谢谢你～", "小鱼干！最喜欢你了", "再来一口嘛～")
        gain = 3
    else:
        lines = ("呼噜呼噜…", "被摸得舒服，蹭蹭你", "好舒服呀～")
        gain = 2
    lv = bond_level(bond)["level"]
    if lv >= 5:
        gain += 1
    return gain, "%s：%s" % (name, lines[int((bond or 0)) % len(lines)])


def home_space_separate(agents, min_dist=52):
    """走动避让：同房间两只靠太近时互相推开（原地改坐标，不改写 tick）。"""
    moved = 0
    for i, a in enumerate(agents or []):
        for b in (agents or [])[i + 1:]:
            if a["room"] != b["room"]:
                continue
            dx, dy = b["x"] - a["x"], b["y"] - a["y"]
            d = (dx * dx + dy * dy) ** 0.5
            if d >= min_dist:
                continue
            if d < 1:
                # 完全重合：给个稳定方向推开（用下标避免随机抖动）
                dx, dy = (1.0, 0.0) if (i % 2 == 0) else (0.0, 1.0)
                d = 1.0
            push = (min_dist - d) / 2.0
            ux, uy = dx / d, dy / d
            rm = _home_room_by_id(a["room"])
            x0, y0, x1, y1 = rm["rect"]
            a["x"] = max(x0 + 30, min(x1 - 30, a["x"] - ux * push))
            a["y"] = max(y0 + 44, min(y1 - 30, a["y"] - uy * push))
            b["x"] = max(x0 + 30, min(x1 - 30, b["x"] + ux * push))
            b["y"] = max(y0 + 44, min(y1 - 30, b["y"] + uy * push))
            moved += 1
    return moved


def home_space_decor(bond=0, milestones=None, skin_names=None):
    """房间布置：用收集的皮肤/成就当摆件（返回各房间摆件名列表）。"""
    lv = bond_level(bond)
    trophies = trophy_shelf(milestones, limit=4)
    skins = list(skin_names or [])[:3]
    return {
        "bedroom": ["%x奖杯" % 0] if not trophies else [t["name"] + "奖杯" for t in trophies[:2]],
        "kitchen": ["小鱼干", "水碗"] + (skins[:1] if skins else []),
        "yard": ["小树", "水池"] + (skins[1:3] if len(skins) > 1 else []),
        "bond_title": lv["title"],
    }


def home_space_play_check():
    res = otherworld_residents()[:4]
    agents = home_space_agents(res, rng=random.Random(5))
    assert home_space_hit_agent(agents, agents[0]["x"], agents[0]["y"]) == 0
    assert home_space_hit_agent(agents, -999, -999) is None
    gain, line = home_space_interact(agents[0], "pet", bond=0)
    assert gain >= 2 and "：" in line
    # 避让：把两只放一起，分开后距离变大
    agents[0]["room"] = agents[1]["room"] = "yard"
    agents[0]["x"] = agents[1]["x"] = 300
    agents[0]["y"] = agents[1]["y"] = 400
    before = abs(agents[0]["x"] - agents[1]["x"]) + abs(agents[0]["y"] - agents[1]["y"])
    home_space_separate(agents)
    after = abs(agents[0]["x"] - agents[1]["x"]) + abs(agents[0]["y"] - agents[1]["y"])
    assert after > before
    dec = home_space_decor(300, ["day_7"], ["薄荷"])
    assert dec["bedroom"] and dec["yard"]
    return True


# =============================================================
#  v2.7 方向3：串门可见化——小窝快照（纯逻辑，两版共用）
# =============================================================

def home_snapshot(bond=0, milestones=None, skin_names=None, name="团子"):
    """生成可序列化、紧凑的"我的小窝"快照（给 pet_net 传）。

    只放关键字段、控制体积（MQTT 消息别太大）。
    """
    lv = bond_level(bond)
    dec = home_space_decor(bond, milestones, skin_names)
    trophies = trophy_shelf(milestones, limit=6)
    return {
        "v": 1,
        "name": str(name or "团子")[:20],
        "lv": lv["level"],
        "title": lv["title"],
        "season": season_for_time()["name"],
        "rooms": ["卧室", "厨房", "院子"],
        "trophies": [t["name"] for t in trophies],
        "skins": [str(s)[:16] for s in (skin_names or [])[:3]],
        "decor": {k: v[:2] for k, v in dec.items()
                  if k in ("kitchen", "yard")},
    }


def home_snapshot_view(snap):
    """把对方的小窝快照变成可读展示文本（两版共用）。"""
    if not isinstance(snap, dict) or snap.get("v") != 1:
        return ""
    name = snap.get("name", "团子")
    lines = ["%s的小窝 · %s季 · 羁绊 Lv.%d「%s」" % (
        name, snap.get("season", "?"), snap.get("lv", 1),
        snap.get("title", ""))]
    lines.append("  房间：%s" % " / ".join(snap.get("rooms") or []))
    tr = snap.get("trophies") or []
    lines.append("  成就墙：%s" % ("、".join(tr[:6]) if tr else "还没解锁"))
    sk = snap.get("skins") or []
    if sk:
        lines.append("  毛色收藏：%s" % "、".join(sk))
    return "\n".join(lines)


def home_snapshot_check():
    s = home_snapshot(300, ["day_7", "feed_10"], ["薄荷", "雪青"], "小墨")
    assert s["v"] == 1 and s["lv"] == 4 and len(s["trophies"]) == 2
    txt = home_snapshot_view(s)
    assert "小墨的小窝" in txt and "成就墙" in txt
    assert home_snapshot_view({"v": 9}) == ""
    # 序列化大小可控（MQTT 别太大）
    import json as _j
    assert len(_j.dumps(s, ensure_ascii=False)) < 1200
    return True


# =============================================================
#  v2.8：四场景切换 + 渲染猫图散步 + 卧室爬床睡觉（纯逻辑，两版共用）
# =============================================================

SCENES = ("hall", "bedroom", "kitchen", "yard", "annex")
SCENE_NAMES = {"hall": "大厅", "bedroom": "卧室", "kitchen": "厨房",
               "yard": "院子", "annex": "拓展房间"}
SCENE_FILES = {"hall": "hall.jpg", "bedroom": "bedroom.jpg",
               "kitchen": "kitchen.jpg", "yard": "yard.jpg",
               "annex": "bedroom.jpg"}
# 散步场景的地面线（猫脚贴的 y）；卧室/拓展用床位，不散步
SCENE_GROUND = {"hall": 570, "kitchen": 520, "yard": 560}
# 顶部裁剪锚点：卧室图顶部有阁楼床，必须保留（top=0）
SCENE_CROP_TOP = {"bedroom": 0.0, "annex": 0.0, "hall": 0.5,
                  "kitchen": 0.5, "yard": 0.5}

# 顶部导航按钮命中区（与渲染一致），窗口 760x640
# 放在标题栏下方第二行，避开标题栏的「回大厅」按钮与文字
# 5 个按钮缩在左半边(x=12~508)，避开右上角「本地/AI」按钮(528~746)
SCENE_NAV_RECTS = tuple(
    {"id": sid, "x0": 12 + i * 100, "y0": 8, "x1": 12 + i * 100 + 94, "y1": 38}
    for i, sid in enumerate(SCENES))

# 精确定位（基于裁剪后 760x640 窗口网格实测）
# 卧室 7 张真实床面中心
BEDROOM_BEDS = (
    (510, 112),  # 顶层阁楼长床（下移避开导航条）
    (300, 145),  # 上层左床
    (530, 148),  # 上层右床
    (300, 285),  # 中层左床
    (580, 292),  # 中层右大床
    (340, 395),  # 中下圆床
    (600, 445),  # 右下大床
)
ANNEX_BEDS = BEDROOM_BEDS + ((260, 560),)  # 7 张床 + 球池休息位 = 8
# 大厅椅子（猫可坐）：椅子面中心，猫屁股落点
HALL_CHAIRS = (
    (410, 345), (480, 335), (535, 345), (595, 345),  # 红/橙椅
    (125, 340), (195, 340),                           # 前台黑椅
)
# 楼梯路径（猫上高处床必须沿楼梯走，不能飞）
STAIRS_LEFT = ((110, 560), (110, 470), (110, 380), (110, 300))   # 左侧直梯
STAIRS_SPIRAL = ((380, 560), (400, 470), (430, 380), (450, 300),
                 (430, 240))                                       # 中间螺旋梯


def scene_bg_candidates(scene, base_dir=None):
    """背景图候选路径（外部优先，便于换图）。"""
    fname = SCENE_FILES.get(scene, "")
    if not fname:
        return []
    dirs = []
    if base_dir:
        dirs.append(os.path.join(base_dir, "assets", "scenes"))
    try:
        dirs.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "assets", "scenes"))
    except Exception:
        pass
    dirs.append(os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "scenes"))
    return [os.path.join(d, fname) for d in dirs if d]


def scene_nav_hit(x, y):
    """点顶部导航命中哪个场景。"""
    for r in SCENE_NAV_RECTS:
        if r["x0"] <= x <= r["x1"] and r["y0"] <= y <= r["y1"]:
            return r["id"]
    return None


# =============================================================
#  v2.8.5：全局场景分配——每只人格只属于一个场景，杜绝分身
# =============================================================

# 每个场景的居民配额（合计 17，含小晴）
SCENE_QUOTA = {"hall": 6, "bedroom": 4, "kitchen": 2,
               "yard": 3, "annex": 2}


# =============================================================
#  v2.9.0：人格喜欢去的地方（场景偏好，两版共用）
# =============================================================

# 每种人格偏好的场景（社交型→大厅、安静型→卧室、生活型→厨房、思考型→院子、工作型→拓展）
MODE_FAVOR_SCENE = {
    "chat": "hall", "social": "hall", "group": "hall", "power": "hall",
    "sleep": "bedroom", "nostalgia": "bedroom", "counsel": "bedroom",
    "overlap": "bedroom",
    "kitchen": "kitchen", "local": "kitchen", "rant": "kitchen",
    "study": "yard", "search": "yard", "writing": "yard",
    "code": "annex", "translate": "annex",
    "weather": "yard",          # 小晴爱去院子看天
}


def mode_favorite(mode):
    """人格喜欢去的场景；未登记返回 None。"""
    return MODE_FAVOR_SCENE.get(str(mode or ""))


def scene_favor_stats(agents_by_scene):
    """统计各场景里「在自己喜欢的地方」的人格数。"""
    out = {}
    for sc in SCENES:
        ags = (agents_by_scene or {}).get(sc, []) or []
        happy = sum(1 for a in ags if mode_favorite(a.get("mode")) == sc)
        out[sc] = {"total": len(ags), "happy": happy}
    return out


def scene_assignment_by_favor(residents):
    """按偏好分配（人格优先去喜欢的场景），容量满了才去别处。

    返回 {scene: [resident,...]}，每只唯一。
    """
    out = {s: [] for s in SCENES}
    leftover = []
    for r in residents or []:
        fav = mode_favorite(r.get("mode"))
        if fav and len(out[fav]) < SCENE_QUOTA.get(fav, 0):
            out[fav].append(r)
        else:
            leftover.append(r)
    # 填满剩余容量（随机）
    try:
        leftover = random.sample(leftover, len(leftover))
    except Exception:
        pass
    for sc in SCENES:
        while len(out[sc]) < SCENE_QUOTA.get(sc, 0) and leftover:
            out[sc].append(leftover.pop(0))
    return out


def scene_favor_check():
    res = otherworld_residents()
    asg = scene_assignment_by_favor(res)
    names = [x["name"] for sc in SCENES for x in asg[sc]]
    assert len(names) == len(set(names)) == len(res)
    # 至少 12/16 在自己喜欢的场景（配额限制下尽量满足）
    happy = sum(1 for sc in SCENES for r in asg[sc]
                if mode_favorite(r["mode"]) == sc)
    assert happy >= 12, happy
    return True


def scene_assignment(residents):
    """把全体人格唯一分配到 5 个场景：{scene: [resident, ...]}。

    用稳定排序（按 mode 名）保证每次分配一致；每只只出现在一个场景。
    """
    # v2.9.0：人格优先去喜欢的场景（配额内），其余随机补位
    return scene_assignment_by_favor(residents)


def scene_agents_all(residents, rng=None):
    """用同一次全局分配构造所有场景 agent，保证人格不重复。

    返回 {scene: [agent, ...]}；平台层初始化必须用这个，而不是逐场景调 scene_agents。
    """
    r = rng or random
    asg = scene_assignment(residents)
    out = {}
    for sc in SCENES:
        # 用 scene_agents 的场景内部布局逻辑，但喂给它已分配好的子集
        out[sc] = scene_agents(asg[sc], sc, rng=r, preassigned=True)
    return out


def scene_roam_swap(agents_by_scene, rng=None, count=1):
    """随机漫游：在两个场景间交换人格身份，让它们移动但永不重复。

    交换 mode/name/rgb（位置/床/椅子留在原场景），相当于人格"走"到对方场景。
    返回交换次数。
    """
    r = rng or random
    done = 0
    for _ in range(max(0, int(count))):
        # 挑两个都有猫的场景
        pairs = [s for s in SCENES if (agents_by_scene or {}).get(s)]
        if len(pairs) < 2:
            break
        a, b = r.sample(pairs, 2)
        aa, bb = agents_by_scene[a], agents_by_scene[b]
        # 优先挑"想去对方场景"的人格（偏好驱动漫游）
        ia_opts = [i for i, x in enumerate(aa) if mode_favorite(x.get("mode")) == b]
        ib_opts = [i for i, x in enumerate(bb) if mode_favorite(x.get("mode")) == a]
        ia = r.choice(ia_opts) if ia_opts else r.randrange(len(aa))
        ib = r.choice(ib_opts) if ib_opts else r.randrange(len(bb))
        for key in ("mode", "name", "rgb"):
            aa[ia][key], bb[ib][key] = bb[ib][key], aa[ia][key]
        done += 1
    return done


def scene_roam_check():
    res = otherworld_residents()
    # 必须用同一次全局分配构造所有场景（否则各自洗牌会重复）
    asg = scene_assignment(res)
    by = {}
    for sc in SCENES:
        ags = []
        for i, x in enumerate(asg[sc]):
            ag = {"mode": x.get("mode", ""), "name": x.get("name", ""),
                  "rgb": x.get("rgb", (200, 200, 200)),
                  "x": 100 + i * 60, "y": 500, "sleep": 0}
            ags.append(ag)
        by[sc] = ags
    def names():
        return [a["name"] for sc in SCENES for a in by[sc]]
    assert len(names()) == len(set(names())) == len(res)
    for _ in range(20):
        scene_roam_swap(by, rng=random.Random(_))
        assert len(names()) == len(set(names())) == len(res), "漫游后出现重复人格"
    return True


def scene_assignment_check():
    res = otherworld_residents()
    asg = scene_assignment(res)
    seen = []
    for sc in SCENES:
        seen += [x["name"] for x in asg[sc]]
    assert len(seen) == len(set(seen)) == len(res), "有人格出现在多个场景"
    assert set(seen) == set(x["name"] for x in res), "有人格没被分配"
    return True


def scene_agents(residents, scene="hall", rng=None, preassigned=False):
    """初始化场景 agent：槽位唯一分配，绝不出现相同团子在同一位置。

    hall: 前 6 只坐椅子（唯一椅位），其余地面散步（唯一槽位）
    bedroom/annex: 每只分配唯一床位/微偏移（同床也错开）
    """
    r = rng or random
    out = []
    # v2.8.5：全局分配——本场景只取分给自己的人格（杜绝分身）
    # v2.8.6：preassigned=True 时调用方已用同一次分配，跳过避免二次拆分
    if not preassigned:
        residents = scene_assignment(residents).get(scene, [])
    n = len(residents)
    for i, res in enumerate(residents or []):
        a = {
            "mode": res.get("mode", ""), "name": res.get("name", ""),
            "rgb": res.get("rgb", (230, 230, 230)),
            "facing": 1, "step": 0, "phase": r.randint(0, 20),
            "speed": r.uniform(0.6, 1.1),
            "sleep": 0, "sleep_phase": r.randint(0, 20),
            "on_chair": 0, "path": [], "path_i": 0,
        }
        if scene == "hall":
            if i < len(HALL_CHAIRS):
                # 坐椅子：屁股落在椅面中心
                cx, cy = HALL_CHAIRS[i]
                a["chair"] = (cx, cy)
                a["on_chair"] = 1
                a["x"], a["y"] = cx, cy
                a["tx"], a["ty"] = cx, cy
            else:
                # 地面散步：唯一槽位（沿 x 均匀 + 3 层地面带）
                gi = i - len(HALL_CHAIRS)
                gcount = max(1, n - len(HALL_CHAIRS))
                ground = SCENE_GROUND.get(scene, 570)
                lane = gi % 3
                a["y"] = ground + (lane - 1) * 30
                a["ty"] = a["y"]
                a["x"] = 60 + gi * (OW_W - 120) // max(1, gcount)
                a["tx"] = a["x"]
        elif scene in ("bedroom", "annex"):
            beds = ANNEX_BEDS if scene == "annex" else BEDROOM_BEDS
            bi = i % len(beds)
            bx, by = beds[bi]
            a["bed"] = (bx, by)
            a["x"] = a["bed"][0] + r.randint(-8, 8)
            a["y"] = a["bed"][1] + r.randint(-6, 6)
            # 高处床（y<200）必须走楼梯：地面 → 螺旋梯 → 床
            if by < 170:
                a["path"] = [(380, 560), (400, 470), (430, 380),
                             (450, 300), (430, 240), a["bed"]]
                a["path_i"] = 0
                a["x"], a["y"] = (400, 470)   # 从楼梯中段出发（可见在爬）
                a["path_i"] = 2
            elif by < 320:
                # 中层床：走左侧直梯
                a["path"] = [(110, 560), (110, 470), (110, 380),
                             (110, 300), a["bed"]]
                a["path_i"] = 0
                a["x"], a["y"] = (110, 450)   # 从直梯中段出发
                a["path_i"] = 2
        else:
            # 厨房/院子：地面散步，唯一槽位
            ground = SCENE_GROUND.get(scene, 560)
            lane = i % 3
            a["y"] = ground + (lane - 1) * 30
            a["ty"] = a["y"]
            a["x"] = 60 + i * (OW_W - 120) // max(1, n)
            a["tx"] = a["x"]
        out.append(a)
    return out


def scene_step(agents, scene="hall", tick=0, rng=None):
    """推进一帧：坐椅子 / 沿楼梯爬床 / 地面散步。"""
    r = rng or random
    for a in agents or []:
        if a.get("on_chair"):
            # 坐椅子：不动，轻微呼吸
            a["bob"] = abs(((tick // 3 + a.get("phase", 0)) % 8) - 4) * 0.12
            continue
        if a.get("path"):
            # 沿路径逐点走（楼梯不能飞）
            pi = a.get("path_i", 0)
            path = a["path"]
            if pi < len(path):
                tx, ty = path[pi]
                dx, dy = tx - a["x"], ty - a["y"]
                d = (dx * dx + dy * dy) ** 0.5
                if d < 5:
                    a["path_i"] = pi + 1
                else:
                    sp = 8.0 * a.get("speed", 1.0)
                    a["x"] += dx / d * sp
                    a["y"] += dy / d * sp
                    a["facing"] = 1 if dx >= 0 else -1
                    a["step"] += 1
                    a["bob"] = abs(((tick + a.get("phase", 0)) % 8) - 4) * 0.4 - 0.8
            else:
                a["sleep"] = 1
                a["sleep_phase"] = tick
            continue
        if scene in ("bedroom", "annex"):
            # 低处床：直接走过去（地面层，不飞）
            bx, by = a.get("bed", (OW_W // 2, OW_H // 2))
            dx, dy = bx - a["x"], by - a["y"]
            d = (dx * dx + dy * dy) ** 0.5
            if d > 6:
                sp = 3.5 * a.get("speed", 1.0)
                a["x"] += dx / d * sp
                a["y"] += dy / d * sp
                a["facing"] = 1 if dx >= 0 else -1
                a["step"] += 1
            else:
                a["sleep"] = 1
                a["sleep_phase"] = tick
            continue
        # 地面散步：朝目标走
        dx, dy = a["tx"] - a["x"], a["ty"] - a["y"]
        d = (dx * dx + dy * dy) ** 0.5
        if d < 8:
            a["tx"] = r.randint(60, OW_W - 60)
            a["ty"] = a["y"] + r.randint(-3, 3)
        else:
            sp = 0.9 * a.get("speed", 1.0)
            a["x"] += dx / d * sp
            a["y"] += max(-0.5, min(0.5, dy / d * sp))
            if abs(dx) > 2:
                a["facing"] = 1 if dx > 0 else -1
            a["step"] += 1
        a["bob"] = abs(((tick + a.get("phase", 0)) % 8) - 4) * 0.5 - 1.0
    # 地面散步避让（坐椅子/爬楼梯/睡觉的不参与）
    if scene not in ("bedroom", "annex"):
        walkers = [x for x in agents if not x.get("sleep") and not x.get("on_chair")]
        for i, a in enumerate(walkers):
            for b in walkers[i + 1:]:
                if abs(a["y"] - b["y"]) > 40:
                    continue
                dx = b["x"] - a["x"]
                if abs(dx) < 58 and abs(dx) > 0.1:
                    push = (58 - abs(dx)) / 2.0
                    sgn = 1 if dx > 0 else -1
                    a["x"] = max(30, min(OW_W - 30, a["x"] - sgn * push))
                    b["x"] = max(30, min(OW_W - 30, b["x"] + sgn * push))


def scene_walk_bob(agent, tick=0):
    """散步动画的垂直偏移（像素）：四足交替的轻微上下浮动。"""
    if agent.get("sleep"):
        # 睡觉：呼吸起伏，幅度更小更慢
        return abs(((tick // 3 + agent.get("sleep_phase", 0)) % 8) - 4) * 0.18
    return agent.get("bob", 0.0)


def scene_check():
    for s in SCENES:
        assert s in SCENE_NAMES and s in SCENE_FILES
    assert scene_nav_hit(100, 22) == "hall"
    assert scene_nav_hit(12 + 4 * 100 + 50, 22) == "annex"
    assert scene_nav_hit(630, 22) is None  # 本地/AI 区不是场景按钮
    assert scene_nav_hit(5, 400) is None
    # 大厅：前 6 只坐椅子，位置唯一
    res = otherworld_residents()
    hall = scene_agents(res, "hall", rng=random.Random(2))
    assert sum(1 for a in hall if a.get("on_chair")) == min(6, len(res))
    chair_pos = [a["chair"] for a in hall if a.get("on_chair")]
    assert len(chair_pos) == len(set(chair_pos))
    # 地面散步猫槽位唯一
    walk = [a for a in hall if not a.get("on_chair")]
    assert len(set((a["x"], a["y"]) for a in walk)) == len(walk)
    # 卧室：床位唯一，高处床有楼梯路径
    beds = scene_agents(res, "bedroom", rng=random.Random(1))
    assert len(beds) == SCENE_QUOTA["bedroom"]
    assert len(set(a["bed"] for a in beds)) == len(beds)
    high = [a for a in beds if a.get("path")]
    assert high and all(a["path"][0] in (STAIRS_LEFT[0], STAIRS_SPIRAL[0])
                        for a in high)
    # 推进后睡觉
    for _ in range(150):
        scene_step(beds, "bedroom", tick=_, rng=random.Random(_))
    assert all(a.get("sleep") for a in beds)
    # 拓展房间 8 床
    an = scene_agents(res, "annex", rng=random.Random(3))
    assert len(an) == SCENE_QUOTA["annex"] and len(set(a["bed"] for a in an)) == len(an)
    return True


def _scene_tint_img(base_img, rgb):
    """按人格气泡色给真实猫图染色（复用 v1.20.9 口吻）。"""
    tint = persona_bubble_tint(rgb)
    rlut = [min(255, int(v * tint[0])) for v in range(256)]
    glut = [min(255, int(v * tint[1])) for v in range(256)]
    blut = [min(255, int(v * tint[2])) for v in range(256)]
    r, g, b, a = base_img.split()
    return Image.merge("RGBA", (r.point(rlut), g.point(glut), b.point(blut), a))


def compose_scene(bg_img, cat_img, agents, scene="hall", tick=0,
                  interactions=None, names=True, ai_mode=False):
    """合成四场景画面：背景图 + 染色真实猫图散步/睡觉。

    bg_img: 背景图（会被裁剪缩放到 OW_W×OW_H）
    cat_img: 原始猫图 RGBA（会被染色+缩放）
    返回 RGBA Image。
    """
    # 背景：cover 裁剪
    if bg_img is None:
        img = Image.new("RGBA", (OW_W, OW_H), (30, 32, 48, 255))
    else:
        bg = bg_img.convert("RGBA")
        bw, bh = bg.size
        scale = max(OW_W / bw, OW_H / bh)
        nw, nh = int(bw * scale), int(bh * scale)
        if (nw, nh) != (bw, bh):
            bg = bg.resize((nw, nh), Image.LANCZOS)
        left = (nw - OW_W) // 2
        anchor = SCENE_CROP_TOP.get(scene, 0.5)
        top = int((nh - OW_H) * anchor)
        img = bg.crop((left, top, left + OW_W, top + OW_H))
    d = ImageDraw.Draw(img)
    f_small = load_font(12)
    f_nav = load_font(13, bold=True)

    # 顶部半透明导航条 + 四个场景按钮
    d.rectangle([0, 0, OW_W, 44], fill=(20, 22, 34, 170))
    for r in SCENE_NAV_RECTS:
        active = r["id"] == scene
        d.rounded_rectangle(
            [r["x0"], r["y0"], r["x1"], r["y1"]], radius=8,
            fill=(240, 200, 120, 235) if active else (70, 72, 92, 220),
            outline=(255, 220, 150) if active else (130, 130, 160))
        d.text((r["x0"] + 10, r["y0"] + 6), SCENE_NAMES[r["id"]],
               font=f_nav, fill=(60, 40, 20) if active else (225, 225, 240))
    # 右上角模式按钮（与 OW_MODE_BTN 命中区一致）
    _bx0, _by0, _bx1, _by1 = OW_MODE_BTN
    _tag = "AI 实时 · 点切本地" if ai_mode else "本地闲聊 · 点切 AI"
    d.rounded_rectangle([_bx0, _by0, _bx1, _by1], radius=10,
                        fill=(96, 86, 132) if ai_mode else (70, 92, 102),
                        outline=(150, 150, 190), width=1)
    _tw = text_width(d, _tag, f_small)
    d.text(((_bx0 + _bx1 - _tw) // 2, _by0 + 10), _tag,
           font=f_small, fill=(250, 250, 255))

    # 猫：染色 + 缩放 + 散步浮动
    if cat_img is not None:
        for a in agents or []:
            try:
                cat = _scene_tint_img(
                    cat_img.convert("RGBA"), a.get("rgb", (230, 230, 230)))
            except Exception:
                cat = None
            if cat is None:
                continue
            # 缩放到合适大小（睡觉时稍小）
            is_bed = scene in ("bedroom", "annex")
            size = 58 if (a.get("sleep") or is_bed) else (82 if a.get("on_chair") else 88)
            cat = cat.resize((size, size), Image.LANCZOS)
            if a.get("facing", 1) < 0:
                cat = cat.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            bob = scene_walk_bob(a, tick)
            cx, cy = int(a["x"]), int(a["y"] + bob)
            # 脚贴地：猫图底边落在 cy（地面线/床面），不是中心对齐
            px, py = cx - size // 2, cy - size
            # 落脚阴影（散步场景才画，睡觉时藏在床上）
            if not a.get("sleep"):
                sh = Image.new("RGBA", (size, 12), (0, 0, 0, 0))
                sd = ImageDraw.Draw(sh)
                sd.ellipse([6, 2, size - 6, 10], fill=(0, 0, 0, 90))
                img.alpha_composite(sh, (px, cy - 8))
            img.alpha_composite(cat, (px, py))
            if names:
                nw = text_width(d, a.get("name", ""), f_small)
                # 顶部猫标签画在脚下，避免压导航条
                lbl_y = (cy + 4) if cy < 150 else (cy - size - 14)
                # 标签底色用猫自己的颜色（加深），颜色相近也能靠底色+名字区分
                cr, cg, cb = a.get("rgb", (200, 200, 200))
                tag_bg = (int(cr * 0.55), int(cg * 0.55), int(cb * 0.55), 235)
                d.rounded_rectangle([cx - nw // 2 - 4, lbl_y - 2,
                                     cx + nw // 2 + 4, lbl_y + 12],
                                    radius=5, fill=tag_bg,
                                    outline=(255, 255, 255, 120))
                d.text((cx - nw // 2, lbl_y),
                       a.get("name", ""), font=f_small, fill=(255, 255, 255))
            if a.get("sleep"):
                zy = (cy - size - 8) if cy >= 150 else (cy + 18)
                d.text((cx + 10, zy), "Z z", font=f_small,
                       fill=(220, 220, 255))
    # 互动气泡（最新一条）
    if interactions:
        na, nb, line = interactions[-1]
        txt = "%s 和 %s：%s" % (na, nb, line)
        bw = text_width(d, txt, f_small) + 20
        bx = max(20, min(OW_W - bw - 20, OW_W // 2 - bw // 2))
        d.rounded_rectangle([bx, OW_H - 92, bx + bw, OW_H - 66], radius=8,
                            fill=(255, 250, 235, 235), outline=(220, 180, 120))
        d.text((bx + 10, OW_H - 89), txt, font=f_small, fill=(70, 54, 40))
    return img


def scene_check_render():
    """headless 渲染自检。"""
    try:
        bg = Image.new("RGB", (800, 600), (60, 70, 80))
        cat = Image.new("RGBA", (64, 64), (220, 200, 180, 255))
        res = otherworld_residents()[:4]
        for sc in SCENES:
            agents = scene_agents(res, sc, rng=random.Random(3))
            for t in range(1, 5):
                scene_step(agents, sc, tick=t, rng=random.Random(t))
            img = compose_scene(bg, cat, agents, sc, tick=4)
            assert img.size == (OW_W, OW_H)
        return True
    except Exception:
        return False


# =============================================================
#  v2.8.4：小窝缩略图——谁在哪（纯逻辑，两版共用）
# =============================================================

def scene_roster(agents_by_scene):
    """汇总各场景人格位置：{scene: [{name, pos, status, rgb}]}。

    agents_by_scene = {scene_id: [agent, ...]}
    status: 坐椅子 / 睡觉 / 爬楼梯 / 散步中
    """
    out = {}
    for sc in SCENES:
        rows = []
        for a in (agents_by_scene or {}).get(sc, []) or []:
            if a.get("on_chair"):
                status = "坐在椅子上"
            elif a.get("sleep"):
                status = "睡在床上" if sc in ("bedroom", "annex") else "休息中"
            elif a.get("path"):
                status = "爬楼梯中"
            else:
                status = "散步中"
            x, y = int(a.get("x", 0)), int(a.get("y", 0))
            if sc in ("bedroom", "annex") and a.get("bed"):
                pos = "床位(%d,%d)" % a["bed"]
            elif a.get("on_chair"):
                pos = "椅子(%d,%d)" % (x, y)
            else:
                pos = "地面(%d,%d)" % (x, y)
            rows.append({"name": a.get("name", "?"), "pos": pos,
                         "status": status, "rgb": a.get("rgb", (200, 200, 200)),
                         "x": x, "y": y})
        out[sc] = rows
    return out


def scene_roster_text(roster):
    """把 roster 变成可读文本（Win 文本窗 / Mac 清单共用）。"""
    lines = []
    for sc in SCENES:
        rows = roster.get(sc, [])
        lines.append("【%s】%d 只" % (SCENE_NAMES[sc], len(rows)))
        for r in rows:
            lines.append("  · %s：%s（%s）" % (
                r["name"], r["status"], r["pos"]))
    return "\n".join(lines)


def draw_scene_minimap(agents_by_scene, current=None, width=340):
    """画小窝缩略图：5 个场景小格，每格用彩色圆点标人格位置。

    返回 RGBA Image，尺寸 (width, ~width*0.72)。
    """
    h = int(width * 0.74)
    img = Image.new("RGBA", (width, h), (28, 30, 44, 255))
    d = ImageDraw.Draw(img)
    f_title = load_font(13, bold=True)
    f_small = load_font(10)
    d.text((8, 6), "小窝地图 · 谁在哪", font=f_title, fill=(255, 226, 168))
    cell_w = (width - 24) // 3
    cell_h = (h - 44) // 2
    for i, sc in enumerate(SCENES):
        col, row = i % 3, i // 3
        x0 = 8 + col * cell_w
        y0 = 30 + row * cell_h
        active = sc == current
        d.rounded_rectangle([x0, y0, x0 + cell_w - 6, y0 + cell_h - 6],
                            radius=6,
                            fill=(52, 54, 74, 255) if active else (38, 40, 58, 255),
                            outline=(240, 200, 120) if active else (90, 92, 120))
        d.text((x0 + 6, y0 + 3), SCENE_NAMES[sc], font=f_small,
               fill=(255, 226, 168) if active else (200, 200, 220))
        # 场景内缩略坐标 → 小格
        pad, inner_w = 6, cell_w - 18
        inner_h = cell_h - 26
        for a in (agents_by_scene or {}).get(sc, []) or []:
            px = x0 + pad + int(a.get("x", 0)) / OW_W * inner_w
            py = y0 + 18 + int(a.get("y", 0)) / OW_H * inner_h
            rgb = a.get("rgb", (200, 200, 200))
            r = 3 if not a.get("sleep") else 2
            d.ellipse([px - r, py - r, px + r, py + r], fill=rgb)
    return img


def scene_map_check():
    res = otherworld_residents()
    by = {sc: scene_agents(res, sc, rng=random.Random(1)) for sc in SCENES}
    roster = scene_roster(by)
    assert sum(len(v) for v in roster.values()) > 0
    assert "坐在椅子上" in scene_roster_text(roster)
    img = draw_scene_minimap(by, current="hall")
    assert img.size[0] == 340 and img.size[1] > 200
    # 缩略图里每个场景的位置点都在格内（坐标有效）
    for sc in SCENES:
        for a in by[sc]:
            assert 0 <= a["x"] <= OW_W and 0 <= a["y"] <= OW_H
    return True


# =============================================================
#  v2.7.1：PANTONE 荧光专色图鉴（16 支 + v2.7.11 网上霓虹 10 支 + v2.7.13 补色 10 支 = 36 支，稀有）
# =============================================================

FLUORO_SKINS = (
    "荧光天蓝", "荧光绿", "荧光黄", "荧光橙", "荧光红", "荧光粉",
    "荧光洋红", "荧光青", "荧光柠檬黄", "荧光橘黄", "荧光橙红",
    "荧光朱红", "荧光玫粉", "荧光紫罗兰", "荧光蓝紫", "荧光蓝",
    "霓虹绿", "霓虹粉", "霓虹蓝", "霓虹黄", "电光紫",
    "电光蓝", "荧光蓝青", "查特酒绿", "霓虹玫瑰", "激光柠檬",
    "霓虹橙", "霓虹红", "春绿", "霓虹薄荷", "霓虹珊瑚",
    "安全橙", "紫色闪电", "电光靛", "热粉", "惊粉",
)

_FLUORO_LORE = {
    "荧光天蓝": "夜店门口那块最亮的灯牌，白天很吵、晚上很安静。",
    "荧光绿": "从安全出口标志里偷来的一点绿，亮得有点不讲道理。",
    "荧光黄": "荧光界的基准色，一出现就抢走所有注意力。",
    "荧光橙": "像傍晚工地上那件反光背心，暖得发烫。",
    "荧光红": "高饱和的粉红，摸一把像被霓虹灯照过。",
    "荧光粉": "芭比娃娃的衣柜成精了，粉得很有攻击性。",
    "荧光洋红": "印刷机最难伺候的一支，专色专墨才压得住。",
    "荧光青": "泳池的水光，PANTONE 808 其实是一支鲜青而不是绿。",
    "荧光柠檬黄": "柠檬精本精，黄得让人眯眼。",
    "荧光橘黄": "便利店招牌的常客，隔着街都能看见。",
    "荧光橙红": "晚霞烧到最烈的那一秒，被按了暂停。",
    "荧光朱红": "口红试色卡上最嚣张的一格。",
    "荧光玫粉": "玫红加了电压，甜里带刺。",
    "荧光紫罗兰": "紫外灯下才会尖叫的那支紫。",
    "荧光蓝紫": "蓝得发紫、紫得发亮——814 C 的蓝紫进化版。",
    "荧光蓝": "把正午的天空拧到最亮，蓝得像一整块通了电的亚克力。",
    # ——v2.7.11：网上霓虹色卡精选 10 支（RGB 原值取自公开霓虹色表）——
    "霓虹绿": "半夜街角霓虹灯管里跳出来的绿，隔着两条街都在冲你眨眼。",
    "霓虹粉": "整条街最招摇的那块霓虹招牌，粉得发甜、亮得扎眼。",
    "霓虹蓝": "把夜空里的霓虹灯牌拧成一整块蓝，路过的人都会抬头看。",
    "霓虹黄": "警示灯一样扎眼的黄，黄里掺了一勺电流。",
    "电光紫": "电光火石间那一下紫，像把闪电折弯了插进夜空。",
    "电光蓝": "通了电的浅蓝，亮得像屏幕里刚弹出来的一道弹窗。",
    "荧光蓝青": "从荧光笔里挤出来的蓝青，划重点时一眼就移不开。",
    "查特酒绿": "苦艾酒杯边那道绿光，酸涩里带着一股野劲。",
    "霓虹玫瑰": "把玫瑰泡进霓虹灯油里，红得发烫、艳得张扬。",
    "激光柠檬": "激光笔点过的那一小颗柠檬，黄得又锐又亮。",
    # ——v2.7.13：原「蜜柑」换成霓虹橙，再补霓虹红等 9 支网页霓虹色——
    "霓虹橙": "把黄昏的路灯拧到最大档，橙得像刚通电的灯牌。",
    "霓虹红": "消防车灯掠过雨夜的那一抹红，亮得让人心跳快半拍。",
    "春绿": "春天第一口咬下去的嫩芽，绿得脆生生的。",
    "霓虹薄荷": "含着一片薄荷糖看霓虹，凉意里带着一点发光的甜。",
    "霓虹珊瑚": "海底珊瑚被灯带点亮，粉红里透着一股硬气。",
    "安全橙": "跑道边最醒目的那抹橙，专治走神。",
    "紫色闪电": "雷云里劈下来一道紫，亮完还留着残影。",
    "电光靛": "深到发亮的靛，像夜里通了电的墨水瓶。",
    "热粉": "街机厅招牌上那片热热闹闹的粉，隔着老远就晃眼。",
    "惊粉": "一按开关就让人眯眼的粉，甜得带点吓人的劲。",
}


def fluoro_lore(name):
    """荧光专色的设定文案。"""
    return _FLUORO_LORE.get(name, "一支靠太阳发光的专色。")


def skin_render_lab(mult):
    """皮肤倍率按真实渲染规则（逐通道 min(255, int(v*m))）换算成 CIELAB。

    v2.7.14：旧版只对未截断的倍率做 HSV 比较，会漏掉高倍率被 255 截断后
    「荧光黄 / 荧光橘黄」这类渲染出来几乎一模一样的撞色。
    """
    import math as _m
    base = (161, 157, 144)
    def _lin(u):
        u = u / 255.0
        return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
    r, g, b = [_lin(min(255, int(v * m))) for v, m in zip(base, mult)]
    X = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    Y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    Z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    def _f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = _f(X), _f(Y), _f(Z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def skin_ciede2000(lab1, lab2):
    """CIEDE2000 感知色差，比 ΔE76 更接近人眼在小色块上的分辨感受。"""
    import math as _m
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1 = _m.hypot(a1, b1)
    C2 = _m.hypot(a2, b2)
    avg_C = (C1 + C2) / 2.0
    G = 0.5 * (1 - _m.sqrt(avg_C ** 7 / (avg_C ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = _m.hypot(a1p, b1), _m.hypot(a2p, b2)

    def _hue(a, b):
        return _m.degrees(_m.atan2(b, a)) % 360 if (a or b) else 0.0

    h1p, h2p = _hue(a1p, b1), _hue(a2p, b2)
    dLp, dCp = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * _m.sqrt(C1p * C2p) * _m.sin(_m.radians(dhp / 2))
    avg_L = (L1 + L2) / 2.0
    avg_Cp = (C1p + C2p) / 2.0
    if C1p * C2p == 0:
        avg_hp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        avg_hp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        avg_hp = (h1p + h2p + 360) / 2
    else:
        avg_hp = (h1p + h2p - 360) / 2
    T = (1 - 0.17 * _m.cos(_m.radians(avg_hp - 30))
         + 0.24 * _m.cos(_m.radians(2 * avg_hp))
         + 0.32 * _m.cos(_m.radians(3 * avg_hp + 6))
         - 0.20 * _m.cos(_m.radians(4 * avg_hp - 63)))
    dtheta = 30 * _m.exp(-((avg_hp - 275) / 25) ** 2)
    R_C = 2 * _m.sqrt(avg_Cp ** 7 / (avg_Cp ** 7 + 25 ** 7))
    S_L = 1 + (0.015 * (avg_L - 50) ** 2) / _m.sqrt(20 + (avg_L - 50) ** 2)
    S_C = 1 + 0.045 * avg_Cp
    S_H = 1 + 0.015 * avg_Cp * T
    R_T = -_m.sin(_m.radians(2 * dtheta)) * R_C
    return _m.sqrt((dLp / S_L) ** 2 + (dCp / S_C) ** 2
                   + (dHp / S_H) ** 2 + R_T * (dCp / S_C) * (dHp / S_H))


def fluoro_check(skin_table):
    """自检：36 支荧光/霓虹都在皮肤表里，按真实渲染色 ΔE76 ≥ 10 且 CIEDE2000 ≥ 6.2。

    v2.7.17：按真实渲染色做全表感知去重后提高阈值——荧光/霓虹 ΔE76 ≥ 10 /
    CIEDE2000 ≥ 6.2，全表任意两款 ΔE76 ≥ 8 / CIEDE2000 ≥ 5.5。
    """
    import math as _m
    missing = [n for n in FLUORO_SKINS if n not in skin_table]
    assert not missing, missing
    labs = {n: skin_render_lab(skin_table[n]) for n in FLUORO_SKINS}
    for i, a in enumerate(FLUORO_SKINS):
        for b in FLUORO_SKINS[i + 1:]:
            assert _m.dist(labs[a], labs[b]) >= 10.0, (a, b)
            assert skin_ciede2000(labs[a], labs[b]) >= 6.2, (a, b)
    if len(skin_table) >= 100:
        all_labs = {n: skin_render_lab(m) for n, m in skin_table.items()}
        names = list(all_labs)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                assert _m.dist(all_labs[a], all_labs[b]) >= 8.0, (a, b)
                assert skin_ciede2000(all_labs[a], all_labs[b]) >= 5.5, (a, b)
    return True


# =============================================================
#  v2.7.5：一键更新（UI 下载计划 + 下载器，纯标准库）
# =============================================================

def update_platform():
    """当前运行平台对应要下载的资产类型。"""
    if sys.platform == "darwin":
        try:
            import platform as _p
            return "arm64" if _p.machine() == "arm64" else "x64"
        except Exception:
            return "arm64"
    return "msi"


def update_plan(current, release, platform=None):
    """根据检查结果生成下载计划（纯逻辑，无网络、无副作用，可 selftest）。

    current:  本地版本字符串（如 "2.7.4"）
    release:  fetch_latest_release 的返回值（需带 assets 字段）
    platform: arm64/x64/msi/green，缺省自动检测

    返回 dict：
        {"newer": bool, "version": str, "asset": dict|None,
         "reason": str, "size": int, "digest": str, "url": str}
    """
    platform = platform or update_platform()
    if not release or not release.get("ok"):
        return {"newer": False, "version": "", "asset": None,
                "reason": "查询失败", "size": 0, "digest": "", "url": ""}
    ver = (release.get("version") or "").lstrip("v")
    if not is_newer(ver, current):
        return {"newer": False, "version": ver, "asset": None,
                "reason": "已是最新", "size": 0, "digest": "", "url": ""}
    pats = {"arm64": "macOS-arm64.dmg", "x64": "macOS-x64.dmg",
            "msi": "-Setup-%s.msi" % ver, "green": "-green.zip"}
    key = pats.get(platform, "")
    chosen = None
    for a in release.get("assets") or []:
        if key and key in (a.get("name") or ""):
            chosen = a
            break
    if chosen is None and platform in ("arm64", "x64"):
        for a in release.get("assets") or []:
            if "macOS-arm64.dmg" in (a.get("name") or ""):
                chosen = a
                break
    if chosen is None:
        return {"newer": True, "version": ver, "asset": None,
                "reason": "没有匹配 %s 的安装包" % platform,
                "size": 0, "digest": "", "url": ""}
    return {"newer": True, "version": ver, "asset": chosen,
            "reason": "发现新版本", "size": int(chosen.get("size") or 0),
            "digest": (chosen.get("digest") or "").replace("sha256:", ""),
            "url": chosen.get("url") or ""}


def download_asset(asset, outdir, digest="", progress=None, retries=3, timeout=90):
    """下载资产到 outdir，支持断点续传与 sha256 校验。

    progress: 可选回调 progress(done_bytes, total_bytes)；在下载线程里调用，
              调用方只写共享状态、不碰 UI。
    返回 (path, error)：成功 error 为空；失败 path 可能为部分文件路径。
    """
    import hashlib
    import urllib.request

    try:
        os.makedirs(outdir, exist_ok=True)
    except Exception as e:
        return None, "无法创建下载目录：%s" % e
    name = asset.get("name") or "update.bin"
    url = asset.get("url") or ""
    if not url:
        return None, "下载地址为空"
    path = os.path.join(outdir, name)
    total = int(asset.get("size") or 0)
    ctx = None
    try:
        ctx = _build_ssl_context()
    except Exception:
        ctx = None
    last = None
    for attempt in range(1, retries + 1):
        have = os.path.getsize(path) if os.path.exists(path) else 0
        if total and have >= total:
            break
        headers = {"User-Agent": "TuanziDeskPet/Update"}
        if have:
            headers["Range"] = "bytes=%d-" % have
        req = urllib.request.Request(url, headers=headers)
        try:
            if ctx is not None:
                resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
            else:
                resp = urllib.request.urlopen(req, timeout=timeout)
            with resp, open(path, "ab" if have else "wb") as f:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    have += len(chunk)
                    if progress:
                        try:
                            progress(have, total)
                        except Exception:
                            pass
        except Exception as e:
            last = e
            if attempt == retries:
                return path, "下载中断：%s" % e
    got = os.path.getsize(path) if os.path.exists(path) else 0
    if total and got != total:
        return path, "文件大小不符（%d/%d）" % (got, total)
    if digest:
        try:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != digest:
                return path, "校验失败（sha256 不一致）"
        except Exception as e:
            return path, "校验出错：%s" % e
    return path, ""


def update_checks():
    """自检：更新计划逻辑（纯数据，不发网络）。"""
    release = {"ok": True, "version": "v9.9.9", "assets": [
        {"name": "TuanziPet-9.9.9-macOS-arm64.dmg", "size": 123,
         "digest": "sha256:abc", "url": "http://x/arm64.dmg"},
        {"name": "TuanziPet-9.9.9-macOS-x64.dmg", "size": 456,
         "digest": "", "url": "http://x/x64.dmg"},
        {"name": "TuanziDeskPet-Setup-9.9.9.msi", "size": 789,
         "digest": "", "url": "http://x/setup.msi"},
    ]}
    p = update_plan("2.7.4", release, "arm64")
    assert p["newer"] and p["version"] == "9.9.9" and p["size"] == 123, p
    assert p["digest"] == "abc" and "arm64" in p["asset"]["name"], p
    x = update_plan("9.9.9", release, "arm64")
    assert not x["newer"] and x["asset"] is None, x
    m = update_plan("2.7.4", release, "msi")
    assert m["newer"] and "Setup" in m["asset"]["name"], m
    bad = update_plan("2.7.4", {"ok": False, "error": "x"}, "arm64")
    assert not bad["newer"], bad
    return True


# =============================================================
#  v2.7.7 · 天气预报模式（weather）：第一个真实联网取数据的模式
#  数据源 Open-Meteo（免 key、无需定位权限），设置里固定一座城市；
#  只在问到天气时才由平台层注入 weather_context()。断网静默兜底。
# =============================================================

WEATHER_DEFAULT_CITY = "北京"
WEATHER_GEO_API = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_FORECAST_API = "https://api.open-meteo.com/v1/forecast"
WEATHER_TIMEOUT = 8

# WMO weather interpretation codes -> 中文
_WEATHER_CODE_ZH = {
    0: "晴", 1: "大致晴朗", 2: "局部多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "毛毛雨", 53: "小雨", 55: "中雨", 56: "冻雨", 57: "冻雨",
    61: "小雨", 63: "中雨", 65: "大雨", 66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "强阵雨", 82: "暴雨",
    85: "阵雪", 86: "强阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷暴伴冰雹",
}

_WEATHER_QUESTION_WORDS = (
    "天气", "气温", "温度", "下雨", "降雨", "下雪", "带伞", "穿什么",
    "穿衣", "冷不冷", "热不热", "风大", "几度", "多少度", "forecast",
    "weather", "空气质量", "湿度",
)


def is_weather_question(text):
    """是否是在问天气（大小写不敏感，命中任一关键词即 True）。"""
    t = (text or "").lower()
    return any(w in t for w in _WEATHER_QUESTION_WORDS)


def weather_code_zh(code):
    """WMO 天气代码 → 中文描述；未知回退「多变」。"""
    try:
        return _WEATHER_CODE_ZH.get(int(code), "多变")
    except Exception:
        return "多变"


def _weather_get_json(url, timeout=WEATHER_TIMEOUT):
    """GET JSON，复用项目 SSL 上下文，任何异常静默返回 None。"""
    import urllib.parse
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "TuanziDeskPet"})
    try:
        ctx = _build_ssl_context()
        if ctx is not None:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return None


def fetch_weather(city=None, timeout=WEATHER_TIMEOUT):
    """查指定城市的实时天气（Open-Meteo，免 key）。

    返回 dict：
        成功 -> {"ok": True, "city": "北京", "temp": -5.9, "feels": -10.3,
                 "humidity": 52, "wind": 6.5, "code": 0, "desc": "晴"}
        失败 -> {"ok": False, "error": "..."}
    任何异常都吞掉并转成 ok=False —— 调用方不该因此崩。
    """
    import urllib.parse
    city = (city or WEATHER_DEFAULT_CITY).strip() or WEATHER_DEFAULT_CITY
    q = urllib.parse.urlencode({"name": city, "count": 1,
                                "language": "zh", "format": "json"})
    geo = _weather_get_json(WEATHER_GEO_API + "?" + q, timeout)
    results = (geo or {}).get("results") or []
    if not results:
        return {"ok": False, "error": "没找到这座城市: %s" % city}
    loc = results[0]
    q2 = urllib.parse.urlencode({
        "latitude": loc["latitude"], "longitude": loc["longitude"],
        "current": ("temperature_2m,relative_humidity_2m,"
                    "apparent_temperature,weather_code,wind_speed_10m"),
        "timezone": "auto",
    })
    fc = _weather_get_json(WEATHER_FORECAST_API + "?" + q2, timeout)
    cur = (fc or {}).get("current")
    if not isinstance(cur, dict) or "temperature_2m" not in cur:
        return {"ok": False, "error": "天气数据暂时取不到"}
    try:
        return {
            "ok": True,
            "city": loc.get("name", city),
            "temp": cur["temperature_2m"],
            "feels": cur.get("apparent_temperature"),
            "humidity": cur.get("relative_humidity_2m"),
            "wind": cur.get("wind_speed_10m"),
            "code": cur.get("weather_code"),
            "desc": weather_code_zh(cur.get("weather_code")),
        }
    except Exception as e:
        return {"ok": False, "error": "解析天气数据失败: %s" % e}


def weather_context(city=None, on_weather=None):
    """拼成注入聊天 system 的简短实时播报；查不到返回空串（不编数字）。

    v2.8.0：可通过 on_weather(w) 回调把本次天气交给渲染层（雨伞/雪帽道具）。
    """
    w = fetch_weather(city)
    if not w.get("ok"):
        return ""
    if on_weather:
        try:
            on_weather(w)
        except Exception:
            pass
    bits = ["【实时天气】%s：%s，%s°C" % (w["city"], w["desc"], w["temp"])]
    if w.get("feels") is not None:
        bits.append("体感 %s°C" % w["feels"])
    if w.get("humidity") is not None:
        bits.append("湿度 %s%%" % w["humidity"])
    if w.get("wind") is not None:
        bits.append("风速 %s km/h" % w["wind"])
    return "，".join(bits) + "。请据此用团子口吻回答，并给一句穿衣/带伞建议。"


def weather_checks():
    """天气模式纯逻辑自检（不发网络）。"""
    assert is_weather_question("今天天气怎么样")
    assert is_weather_question("要不要带伞")
    assert is_weather_question("穿什么衣服")
    assert is_weather_question("WHAT'S THE WEATHER")
    assert not is_weather_question("今天吃什么好呢")
    assert not is_weather_question("")
    assert weather_code_zh(0) == "晴"
    assert weather_code_zh(61) == "小雨"
    assert weather_code_zh(95) == "雷阵雨"
    assert weather_code_zh(999) == "多变"
    assert weather_code_zh("bad") == "多变"
    assert MODE_PERSONAS["weather"]["name"] == "小晴"
    assert MODE_DISPLAY_NAMES["weather"] == "天气预报"
    assert "小晴" in NEW_MODE_SYSTEMS["weather"]
    assert WEATHER_DEFAULT_CITY and WEATHER_GEO_API.startswith("https://")
    assert WEATHER_FORECAST_API.startswith("https://")
    return True


# =============================================================
#  v2.8.0 · Grok 灵感六件套（纯逻辑，双端共用，0 网络）
#   1) 梦话 / 晨间说梦   2) 相遇纪念日手写卡片 + 纪念皮肤
#   3) 桌边小纸条       4) 跟着光标的眼神 / 头顶跳起来拍
#   5) 便当菜单         6) 天气小道具（伞 / 雪帽）
# =============================================================

# 夜间梦话：睡着时偶尔冒一句，不联网、不打扰
DREAM_LINES = (
    "梦里有好多小鱼干……堆成一座小山",
    "梦到在云朵上打了个滚，软软的",
    "梦见你带我去看会发光的海……",
    "梦里追着一只会飞的毛线球，没追上",
    "梦到桌子变成了大草坪，跑了好久",
    "梦里有人一直摸我的头，呼噜呼噜……",
    "梦见一碗热乎乎的糯米团，冒白气",
    "梦里的小鱼干都会自己游过来～",
    "梦到窗外下起亮晶晶的星星雨",
    "梦里我坐在一大团棉花糖上发呆",
)

# 晨间说梦：从昨天的互动里挑一句，醒来第一次点它时讲
MORNING_DREAM_BY = {
    "feeds": ("梦见你端来一整盘好吃的，我一口一口全吃光啦……",
              "梦里全是饭香，原来昨天被你喂得饱饱的～"),
    "pets": ("梦到又被人摸了好多下头，糊里糊涂地打呼噜……",
             "梦里我的毛被顺得亮亮的，是你昨天摸的吧～"),
    "clicks": ("梦里你一直点我，我就一直弹呀弹，跳得老高！",
               "梦见自己变成了一颗弹力小球，弹了一整夜～"),
    "focus_sessions": ("梦里你安安静静地看书，我就趴在旁边守着……",
                       "梦到一起专注的时光，连梦里都很安心～"),
    "plays": ("梦里我们一起追毛线球，你跑得比我快一点点！",
              "梦到你陪我玩了好多回，笑醒啦～"),
    "water_cups": ("梦里一直在咕嘟咕嘟喝水，肚子圆滚滚的～",
                   "梦见好多亮晶晶的水杯，排成一排～"),
    "chat_turns": ("梦里听你讲了好多话，我把每句都收进小口袋啦……",
                   "梦到和你聊到很晚，声音暖暖的～"),
}
MORNING_DREAM_FALLBACK = (
    "梦见窗外的光慢慢亮起来，然后就看见你啦。",
    "梦有点记不清了，只记得醒来的时候心情很好～",
    "梦到在阳光里蜷成一团，做了一个软绵绵的梦。",
)


def dream_line(rng=None):
    """取一句夜间梦话。"""
    import random as _r
    return _r.choice(DREAM_LINES)


def morning_dream_line(stats=None, rng=None):
    """按昨天的互动挑一句晨间说梦；stats 为互动计数 dict。"""
    import random as _r
    r = rng or _r
    st = stats or {}
    keys = [k for k in MORNING_DREAM_BY if int(st.get(k, 0) or 0) > 0]
    if keys:
        k = r.choice(keys)
        return r.choice(MORNING_DREAM_BY[k])
    return r.choice(MORNING_DREAM_FALLBACK)


# 相遇纪念日：第 7 / 30 / 100 / 365 天送手写小卡片 + 解锁纪念皮肤
ANNIVERSARY_SKINS = {
    7: "初见粉",
    30: "满月金",
    100: "百日橙",
    365: "周年星",
}
ANNIVERSARY_CARDS = {
    7: ("相遇第 7 天",
        "还记得第一天见面吗？那天你轻轻点了我一下，\n我就决定赖在你桌边不走了。\n—— 团子，手写于第 7 天"),
    30: ("满月纪念 · 第 30 天",
        "一个月啦！我数过，你摸了我的头好多好多次，\n也喂过我好多顿。\n以后也要一起慢慢过哦～"),
    100: ("百日纪念 · 第 100 天",
        "一百天了喵！我把每一天的太阳都收进毛里，\n所以现在摸起来比一开始更暖一点。\n谢谢你一直都在。"),
    365: ("一周年 · 第 365 天",
        "整整一年！桌边的光换过好多回，\n你偶尔很忙、偶尔很累，但总会回来看看我。\n明年也请多多指教呀～"),
}


def anniversary_card(days):
    """返回 (标题, 卡片正文, 纪念皮肤名) 或 None。"""
    try:
        d = int(days)
    except Exception:
        return None
    if d not in ANNIVERSARY_CARDS:
        return None
    title, body = ANNIVERSARY_CARDS[d]
    return title, body, ANNIVERSARY_SKINS[d]


# 桌边小纸条：离开电脑一段时间回来时，桌角留一张
AWAY_NOTE_LINES = (
    "我追了一会儿光标，没追上……",
    "我把桌上的图标挨个数了一遍，数到一半忘了。",
    "偷偷打了个盹，梦见一整盘小鱼干。",
    "试着把窗口旁的光斑拨到左边，成功了！",
    "练习了三次伸懒腰，一次比一次圆。",
    "盯着屏幕发了一会儿呆，觉得你桌面挺好看的。",
    "数了数你离开的秒数……数困了。",
    "给自己理了理毛，顺便替你看了看桌角。",
)


def away_note_line(elapsed=0, rng=None):
    """按离开时长生成一句小纸条内容。"""
    import random as _r
    r = rng or _r
    try:
        sec = int(elapsed or 0)
    except Exception:
        sec = 0
    if sec >= 1800:
        return "你走了好久好久，我把盹睡成了两觉，醒来还在这里等你。"
    return r.choice(AWAY_NOTE_LINES)


# 便当菜单：除小鱼干外再加三样，各有不同反应；最爱会原地转一圈
BENTO_FOODS = {
    "小鱼干": {"gain": 8,  "line": "小鱼干真香～", "effect": "nom"},
    "糯米团": {"gain": 12, "line": "软乎乎的糯米团，黏到小胡子啦～", "effect": "spin"},
    "小鱼饼干": {"gain": 10, "line": "咔嚓咔嚓，小鱼饼干脆脆的！", "effect": "crunch"},
    "牛奶":   {"gain": 9,  "line": "咕嘟咕嘟，牛奶沾了一点点白胡子～", "effect": "sparkle"},
}
BENTO_ORDER = ("小鱼干", "糯米团", "小鱼饼干", "牛奶")
BENTO_FAVORITE = "糯米团"


def bento_info(name):
    """返回某样食物的 {gain, line, effect}；未知返回 None。"""
    d = BENTO_FOODS.get(name)
    return dict(d) if d else None


def bento_reaction(name, favorite=None):
    """返回 (气泡文案, 动画效果)；吃到最爱时原地转一圈。"""
    d = bento_info(name)
    if not d:
        return "", ""
    fav = favorite or BENTO_FAVORITE
    if name == fav:
        return "最喜欢「%s」啦！转个圈给你看～" % name, "spin"
    return d["line"], d["effect"]


# 光标眼神 / 头顶拍：与光标距离、头顶停留判定
def gaze_vector(mouse_x, mouse_y, cat_cx, cat_cy, radius=260.0):
    """返回 (-1..1, -1..1, 是否在注视范围)；供眼睛与身体微微歪斜。"""
    try:
        dx = float(mouse_x) - float(cat_cx)
        dy = float(mouse_y) - float(cat_cy)
    except Exception:
        return 0.0, 0.0, False
    dist = (dx * dx + dy * dy) ** 0.5
    if dist > radius or dist < 1.0:
        return 0.0, 0.0, False
    falloff = max(0.0, 1.0 - dist / radius)
    return (max(-1.0, min(1.0, dx / radius)) * (0.45 + 0.55 * falloff),
            max(-1.0, min(1.0, dy / radius)) * (0.45 + 0.55 * falloff),
            True)


def cursor_overhead(mouse_x, mouse_y, cat_cx, cat_top, sw, sh):
    """光标停在猫头顶附近（正上方 10~90px）才触发跳起拍。"""
    try:
        mx, my = float(mouse_x), float(mouse_y)
        cx, top = float(cat_cx), float(cat_top)
    except Exception:
        return False
    return (abs(mx - cx) <= max(28.0, sw * 0.42)
            and top - 90 <= my <= top + 6)


# 天气小道具：下雨撑伞，下雪戴帽
def weather_prop(desc="", code=None):
    """按天气描述或 WMO code 返回 'umbrella' / 'hat' / ''。"""
    s = str(desc or "")
    try:
        c = int(code) if code is not None else None
    except Exception:
        c = None
    if c is None:
        c = -1
    if ("雪" in s or "冰雹" in s or "霰" in s
            or c in (71, 73, 75, 77, 85, 86, 96, 99)):
        return "hat"
    if ("雨" in s or "毛毛雨" in s or "阵雨" in s or "雷" in s
            or 51 <= c <= 67 or 80 <= c <= 82 or 95 <= c <= 99):
        return "umbrella"
    return ""


def weather_prop_label(prop):
    return {"umbrella": "小伞", "hat": "小毛线帽"}.get(prop, "")


def v280_checks():
    """v2.8.0 六件套纯逻辑自检。"""
    assert len(DREAM_LINES) >= 8 and len(AWAY_NOTE_LINES) >= 6
    assert "feeds" in MORNING_DREAM_BY and "pets" in MORNING_DREAM_BY
    import random as _rnd
    _rng = _rnd.Random(7)
    assert morning_dream_line({"pets": 5, "feeds": 0}, _rng) in MORNING_DREAM_BY["pets"]
    assert morning_dream_line({"feeds": 3, "pets": 0}, _rng) in MORNING_DREAM_BY["feeds"]
    assert morning_dream_line({}, _rng) in MORNING_DREAM_FALLBACK
    assert set(ANNIVERSARY_SKINS) == {7, 30, 100, 365}
    for d in (7, 30, 100, 365):
        title, body, skin = anniversary_card(d)
        assert title and body and skin in ANNIVERSARY_SKINS.values()
        assert skin in SKIN_LORE and skin in _FESTIVE_SKINS
    assert anniversary_card(8) is None
    assert set(BENTO_ORDER) == set(BENTO_FOODS)
    assert bento_reaction("糯米团")[1] == "spin"
    assert bento_reaction("小鱼干")[1] == "nom"
    assert bento_info("不存在的食物") is None
    assert gaze_vector(100, 100, 100, 100)[2] is False
    assert gaze_vector(400, 100, 100, 100)[2] is False
    assert gaze_vector(160, 100, 100, 100)[2] is True
    assert cursor_overhead(100, 30, 100, 60, 120, 120) is True
    assert cursor_overhead(100, 300, 100, 60, 120, 120) is False
    assert weather_prop("小雨", 61) == "umbrella"
    assert weather_prop("中雪", 73) == "hat"
    assert weather_prop("晴", 0) == ""
    assert weather_prop("", 95) == "umbrella"
    assert weather_prop("", 85) == "hat"
    _vt = persona_vivid_tint(PERSONA_BUBBLE_RGB["overlap"])
    assert max(_vt) >= 1.9 and min(_vt) <= 0.15, "小叠面具色应鲜亮不发灰"
    assert _vt[2] > _vt[0] > _vt[1], "小叠应保留紫色相"
    assert persona_vivid_tint((255, 255, 255)) == (1.0, 1.0, 1.0)
    return True


# =============================================================
#  v2.8.4 · 灵感 1：团子手账（梦话 / 便当 / 天气 / 小纸条 / 来客汇成一页）
# =============================================================
JOURNAL_DIR_NAME = "journal"
_JOURNAL_STAMPS = ("乖乖吃饭", "做了个好梦", "窗边发呆", "有人来串门",
                   "被摸摸了", "一起晒太阳", "认真听雨", "今天也陪着你")


def journal_daily_page(date_str, *, name="团子", dream="", weather="",
                       weather_city="", bento=None, away_note="",
                       events=None, partners=None, days_together=1,
                       mood=""):
    """把当天零散的小事收成一页手账（纯数据 + 排版文本）。"""
    _date = str(date_str or "")[:10]
    _lines = ["「%s · 团子手账」" % (_date or "今天")]
    try:
        _day = int(days_together or 1)
    except Exception:
        _day = 1
    _lines.append("和%s在一起的第 %d 天%s" % (
        name, max(1, _day), (" · 心情：%s" % mood) if mood else ""))
    if weather:
        _lines.append("☁ 外面的天：%s%s" % (
            weather, ("（%s）" % weather_city) if weather_city else ""))
    if dream:
        _lines.append("💭 昨晚的梦：%s。" % str(dream).strip().rstrip("。"))
    if bento:
        _foods = ["%s×%d" % (k, int(v)) for k, v in bento.items()
                  if int(v or 0) > 0]
        if _foods:
            _lines.append("🍱 今天的便当：%s" % "、".join(_foods))
    if away_note:
        _lines.append("📝 桌边小纸条：「%s」" % str(away_note).strip())
    if partners:
        _lines.append("🐾 来串门的伙伴：%s" % "、".join(partners))
    for _e in (events or []):
        if str(_e).strip():
            _lines.append("✦ %s" % str(_e).strip())
    _stamp = _JOURNAL_STAMPS[sum(ord(c) for c in _date) % len(_JOURNAL_STAMPS)]
    _tags = [_stamp]
    if weather:
        _tags.append("看天气")
    if dream:
        _tags.append("做了个好梦")
    if bento:
        _tags.append("乖乖吃饭")
    if partners:
        _tags.append("有人来串门")
    _lines.append("—— 今日印章：%s" % _stamp)
    return {"date": _date, "lines": _lines, "text": "\n".join(_lines),
            "stamps": _tags, "weather": weather, "dream": dream,
            "bento": dict(bento or {}), "partners": list(partners or []),
            "events": list(events or [])}


def journal_month_card(pages, month, *, name="团子"):
    """月底明信片：把一个月的手账汇总成一页可保存的卡片文本。"""
    _ps = [p for p in (pages or []) if isinstance(p, dict)]
    _m = str(month or "")[:7]
    _lines = ["「%s · %s的月度明信片」" % (_m or "这个月", name)]
    if not _ps:
        _lines.append("这个月还没攒下几页手账，明天一起记一页吧～")
        _lines.append("—— 待盖章")
        return {"month": _m, "lines": _lines, "text": "\n".join(_lines),
                "days": 0, "stamps": []}
    _weathers, _foods, _dreams = {}, {}, []
    for _p in _ps:
        if _p.get("weather"):
            _weathers[_p["weather"]] = _weathers.get(_p["weather"], 0) + 1
        for _k, _v in (_p.get("bento") or {}).items():
            _foods[_k] = _foods.get(_k, 0) + int(_v or 0)
        if _p.get("dream"):
            _dreams.append(str(_p["dream"]).strip())
    _top_w = max(_weathers, key=_weathers.get) if _weathers else ""
    _top_f = max(_foods, key=_foods.get) if _foods else ""
    _lines.append("一起记下了 %d 页手账，最喜欢 %s 的天气%s。" % (
        len(_ps), _top_w or "家里",
        ("，最常吃「%s」" % _top_f) if _top_f else ""))
    if _dreams:
        _lines.append("印象最深的一句梦话：「%s」" % _dreams[-1].rstrip("。"))
    _stamps = []
    for _p in _ps:
        for _s in (_p.get("stamps") or []):
            if _s not in _stamps:
                _stamps.append(_s)
    _lines.append("这个月集齐的印章：%s" % ("、".join(_stamps[:8]) or "待收集"))
    _lines.append("—— 月末盖章：陪伴继续喵～")
    return {"month": _m, "lines": _lines, "text": "\n".join(_lines),
            "days": len(_ps), "stamps": _stamps}


def journal_checks():
    _p = journal_daily_page("2026-12-24", name="团子", dream="梦见小鱼干",
                            weather="晴", bento={"小鱼干": 2},
                            away_note="记得喝水", partners=["小叠"],
                            events=["解锁了「百日橙」"], days_together=17)
    assert _p["date"] == "2026-12-24" and len(_p["lines"]) >= 7
    assert "小鱼干" in _p["text"] and "小叠" in _p["text"]
    assert _p["stamps"]
    _c = journal_month_card([_p], "2026-12")
    assert _c["days"] == 1 and "明信片" in _c["text"] and "晴" in _c["text"]
    _e = journal_month_card([], "2026-12")
    assert _e["days"] == 0 and "还没" in _e["text"]
    return True


# =============================================================
#  v2.8.4 · 灵感 2：面具伙伴之间互相说话（传纸条 / 搭话）
# =============================================================
PARTNER_CHATTER_BONDS = (
    ("search", "overlap", ("%s：%s，你今天也是紫得刚刚好诶～",
                           "%s：……嗯，本色是不该褪的。")),
    ("weather", "nostalgia", ("%s：%s，窗外有太阳，要不要一起晒晒？",
                              "%s：好呀，顺便翻翻去年这时候的小纸条～")),
    ("counsel", "study", ("%s：%s，别绷太紧，歇一会儿也好。",
                          "%s：……知道了，先把这页看完嘛。")),
    ("power", "social", ("%s：%s，按计划该休息啦。",
                         "%s：哎呀，再跟邻居聊两句嘛～")),
    ("kitchen", "sleep", ("%s：%s，给你留了块糯米团～",
                          "%s：唔……等我睡醒再吃……")),
    ("code", "translate", ("%s：%s，这段报错帮我瞅瞅？",
                           "%s：别急，我给你顺成一句人话～")),
    ("search", "weather", ("%s：%s，外面下没下雨呀？",
                           "%s：刚看过，晴着呢，风也软～")),
    ("rant", "group", ("%s：%s，今天群里怎么这么热闹！",
                       "%s：哈哈，大家都在等你说话呢～")),
    ("writing", "overlap", ("%s：%s，借你的紫墨水用一下？",
                            "%s：拿去吧，别把颜色调灰了哦。")),
)
PARTNER_CHATTER_GENERIC = (
    "%s：%s，今天也在呀～",
    "%s：%s，要不要一起去窗边发会儿呆？",
    "%s：%s，你刚说的那句我听见啦～",
    "%s：%s，可别抢我的小鱼干哦。",
    "%s：%s，靠近一点，暖和些。",
    "%s：%s，等主人忙完我们再聊～",
)


def partner_chatter_line(modes, rng=None):
    """在场面具伙伴互相搭话：返回 [{'name','mode','line'}, ...]（一问一答），不足两只返回 []。"""
    import random as _rnd
    _r = rng or _rnd
    _valid = []
    for _m in (modes or []):
        if _m in MODE_SKIN_UI_ORDER and _m not in _valid:
            _valid.append(_m)
    if len(_valid) < 2:
        return []
    def _say(tpl, me, other):
        return tpl % ((me, other) if tpl.count("%s") >= 2 else (me,))
    _bonds = [b for b in PARTNER_CHATTER_BONDS
              if b[0] in _valid and b[1] in _valid]
    if _bonds and _r.random() < 0.75:
        _a, _b, _lines = _r.choice(_bonds)
        _na, _nb = partner_mask_name(_a), partner_mask_name(_b)
        return [{"name": _na, "mode": _a, "line": _say(_lines[0], _na, _nb)},
                {"name": _nb, "mode": _b, "line": _say(_lines[1], _nb, _na)}]
    _a, _b = _r.sample(_valid, 2)
    _na, _nb = partner_mask_name(_a), partner_mask_name(_b)
    _l1, _l2 = _r.sample(PARTNER_CHATTER_GENERIC, 2)
    return [{"name": _na, "mode": _a, "line": _say(_l1, _na, _nb)},
            {"name": _nb, "mode": _b, "line": _say(_l2, _nb, _na)}]


def partner_chatter_checks():
    import random as _rnd
    assert partner_chatter_line([], _rnd.Random(1)) == []
    assert partner_chatter_line(["search"], _rnd.Random(1)) == []
    _r = _rnd.Random(7)
    _out = partner_chatter_line(["search", "overlap", "weather"], _r)
    assert len(_out) == 2
    assert all(e["name"] and e["mode"] and e["line"] for e in _out)
    assert all("%s" not in e["line"] for e in _out)
    assert _out[0]["mode"] != _out[1]["mode"]
    _pair = partner_chatter_line(["search", "overlap"], _rnd.Random(2))
    assert len(_pair) == 2 and "%s" not in _pair[0]["line"]
    _bond = next(b for b in PARTNER_CHATTER_BONDS
                 if b[0] == "search" and b[1] == "overlap")
    assert "紫" in _bond[2][0] and "本色" in _bond[2][1]
    return True


# =============================================================
#  v2.8.4 · 灵感 3：175 款皮肤的「获得理由」（事件首遇点亮，不影响自由换肤）
# =============================================================
SKIN_ORIGIN_EVENTS = frozenset(
    ["start", "dream", "pet", "play", "walk", "visit", "focus", "night", "dev",
     "mode:child", "mode:youth", "mode:mental", "mode:elder", "mode:overlap",
     "holiday"]
    + ["bento:" + str(f) for f in BENTO_ORDER]
    + ["weather:" + k for k in ("rain", "snow", "sunny", "cloudy", "wind")]
    + ["anniversary:" + str(d) for d in (7, 30, 100, 365)])

# 有故事的皮肤：事件键 + 一句来历
SKIN_ORIGIN_SPECIAL = {
    "原色": ("start", "第一次见面时，你就带着这一身软乎乎的米白来了。"),
    "奶油": ("bento:牛奶", "舔完一碗牛奶，毛尖儿沾上了淡淡的奶油。"),
    "橘猫": ("bento:小鱼干", "偷吃小鱼干被抓包，脸颊蹭得金橘橘的。"),
    "煤球黑": ("weather:rain", "雨天钻进灶台边，滚了一身暖烘烘的煤球灰。"),
    "霜白": ("weather:snow", "窗边看了一整场雪，睫毛和尾巴都落了霜。"),
    "春节红": ("holiday", "过年贴春联时蹭到了红纸，整只都喜气洋洋。"),
    "圣诞红": ("holiday", "圣诞袜里翻出红围巾，围太大裹住了全身。"),
    "圣诞绿": ("holiday", "把圣诞树上的松枝抱了一夜，染上松针绿。"),
    "万圣橙": ("holiday", "万圣夜南瓜灯烤得暖暖的，毛也跟着变橙了。"),
    "中秋金": ("holiday", "中秋那晚月光太亮，把毛照成了月饼的金。"),
    "元宵粉": ("holiday", "滚了一圈汤圆粉，粉嘟嘟地滚进你怀里。"),
    "七夕紫": ("holiday", "七夕的晚霞落进窗户，染了层温柔的紫。"),
    "端午青": ("holiday", "粽叶的清香绕了一圈，留下端午的青。"),
    "冬至蓝": ("holiday", "冬至夜最长，被子里的你抱出了一身静蓝。"),
    "跨年银": ("holiday", "零点烟花散开，碎银一样落了你满身。"),
    "重阳黄": ("holiday", "重阳登高晒了半天太阳，毛尖染上金桂黄。"),
    "金桂": ("holiday", "路过桂花树下打了个滚，带回来一身甜香。"),
    "初见粉": ("anniversary:7", "相遇第七天，你笑着戳了戳我的脸，就成这色了。"),
    "满月金": ("anniversary:30", "满一个月啦，月光把我们的第 30 天镀成金。"),
    "百日橙": ("anniversary:100", "第 100 天的小鱼干摆了一排，暖成百日橙。"),
    "周年星": ("anniversary:365", "一整年过去，你给我别了一颗周年星。"),
    "夜航黑": ("night", "深夜陪你赶完最后一页文档，披上了夜航的黑。"),
    "小眠": ("night", "打盹时偷用了夜色当被子。"),
    "乌云灰": ("weather:rain", "把窗外那片乌云抱进来，灰得软绵绵。"),
    "冰蓝": ("weather:snow", "雪停后舔了一口窗沿的冰，凉成了冰蓝。"),
    "晴天蓝": ("weather:sunny", "晒足了太阳，蓝得透亮。"),
    "荧光天蓝": ("weather:sunny", "正午的天空太亮，一不小心反光过了头。"),
    "荧光蓝": ("dream", "梦里游过一片会发光的海，醒来还亮着。"),
    "荧光绿": ("dream", "梦见萤火虫落满草地，绿得发亮。"),
    "荧光黄": ("dream", "把一小捧萤光攥在爪子里，亮成了黄。"),
    "荧光橙": ("dream", "梦里的灯塔烧得正旺，橙光蹭了一身。"),
    "荧光红": ("dream", "梦见一颗会跳的心，红得发烫。"),
    "荧光粉": ("pet", "被摸到不好意思，粉得发亮。"),
    "荧光洋红": ("pet", "撒娇撒过了头，洋红都亮出来了。"),
    "荧光青": ("weather:rain", "雨后的闪电 essence 落进毛里，青得发亮。"),
    "荧光柠檬黄": ("bento:牛奶", "柠檬牛奶打翻在爪子上，酸得亮晶晶。"),
    "荧光橘黄": ("bento:小鱼干", "小鱼干太香，眼睛和毛一起亮了。"),
    "荧光橙红": ("bento:小鱼饼干", "咬开一整块小鱼饼干，橙红的光漫出来。"),
    "荧光朱红": ("holiday", "年画上的朱砂沾了爪印，红得发亮。"),
    "荧光玫粉": ("pet", "被夸了一句最可爱，玫粉直接亮起来。"),
    "荧光紫罗兰": ("mode:overlap", "和小叠一起发呆，染上了发亮的紫罗兰。"),
    "荧光蓝紫": ("dream", "梦穿过蓝紫色的星云，醒来还没褪。"),
    "霓虹绿": ("visit", "邻居带来一块夜光贴纸，贴完就绿了。"),
    "霓虹粉": ("visit", "串门时被塞了根霓虹糖，粉得发光。"),
    "霓虹蓝": ("visit", "朋友的小窝亮着蓝色灯牌，照了你一身。"),
    "霓虹黄": ("play", "追着夜市灯牌跑了一圈，黄光沾满尾巴。"),
    "霓虹橙": ("play", "赛跑赢了，终点线的霓虹橙披在身上。"),
    "霓虹红": ("play", "接鱼干拿了满分，记分牌红得发亮。"),
    "霓虹薄荷": ("walk", "傍晚散步路过薄荷灯箱，凉丝丝地亮。"),
    "霓虹珊瑚": ("walk", "海边步道的珊瑚灯映了一路。"),
    "安全橙": ("focus", "番茄钟响的那一刻，安全橙替你记下专注。"),
    "紫色闪电": ("focus", "一口气专注了三个番茄，脑子噼啪放电。"),
    "电光紫": ("focus", "深夜改完最后一版方案，紫电还亮着。"),
    "电光蓝": ("focus", "思路忽然通了，蓝得直放电。"),
    "电光靛": ("focus", "专注到忘我，靛蓝里都是灵感。"),
    "激光柠檬": ("play", "逗猫棒上的激光点，一闪变成了柠檬黄。"),
    "查特酒绿": ("bento:牛奶", "偷舔了一口草本奶昔，绿得微醺。"),
    "奶咖": ("bento:牛奶", "把咖啡奶泡蹭了一下巴。"),
    "抹茶拿抹": ("bento:牛奶", "抹茶奶泡沾在胡须上。"),
    "抹茶": ("bento:牛奶", "抹茶点心分了我一口，绿得温温柔柔。"),
    "抹茶拿铁": ("bento:牛奶", "你喝抹茶拿铁时，我在桌边蹭到了奶泡。"),
    "焦糖玛奇朵": ("bento:牛奶", "焦糖酱滴在爪垫上，甜得发亮。"),
    "太妃糖": ("bento:牛奶", "含了一颗太妃糖，毛都变甜了。"),
    "白桃乌龙": ("bento:牛奶", "茶香飘过来，染了点白桃的粉。"),
    "草莓粉": ("bento:牛奶", "草莓奶昔溅了一小点，粉得可爱。"),
    "蓝莓": ("bento:牛奶", "蓝莓酸奶蹭到耳朵尖，紫蓝紫蓝的。"),
    "牛油果": ("bento:小鱼饼干", "你分了半块牛油果吐司，绿得很健康。"),
    "南瓜色": ("bento:小鱼饼干", "秋天第一块南瓜饼，暖橙暖橙。"),
    "柿子橙": ("walk", "散步经过柿子树，落了一片柿子色。"),
    "银杏黄": ("walk", "踩过一地银杏叶，黄得脆生生。"),
    "桂花酿": ("walk", "风把桂花香吹进巷子，连毛都带酒香。"),
    "海盐蓝": ("walk", "海边跑了一圈，风把盐粒和蓝一起吹上来。"),
    "森林绿": ("walk", "钻进公园树影里，绿得像一小片森林。"),
    "月光白": ("night", "夜里月光刚好落在枕头上，白得发亮。"),
    "月白": ("night", "半夜醒来望了一眼月亮，毛尖泛了月白。"),
    "星空紫": ("night", "陪你熬夜看星星，星空的紫落了一身。"),
    "午夜蓝": ("night", "零点过后，窗外的蓝最深。"),
    "雾蓝": ("weather:cloudy", "清晨起雾，蓝蒙蒙的像隔着窗。"),
    "雾紫": ("weather:cloudy", "雾气里混了点晚霞，紫得朦胧。"),
    "雾霭蓝": ("weather:cloudy", "雨前雾霭压低了天，蓝得很轻。"),
    "雪青": ("weather:snow", "雪光里带一点青，冷得干净。"),
    "霁蓝": ("weather:rain", "雨过天晴那一瞬，蓝得透亮。"),
    "春雨绿": ("weather:rain", "第一场雨过后，草尖冒了新绿。"),
    "晴空蓝": ("weather:sunny", "大晴天翻了个身，蓝得毫无保留。"),
    "樱花": ("weather:sunny", "樱花落在窗台上，顺手蹭了一身粉。"),
    "柠檬": ("bento:小鱼饼干", "柠檬饼干太酸，整只都精神了。"),
    "蜂蜜黄": ("bento:小鱼干", "蜂蜜涂多了，黄得黏乎乎。"),
    "青提": ("bento:牛奶", "青提酸奶分了我一小勺。"),
    "石榴紫": ("bento:小鱼干", "咬开一籽石榴，紫汁沾在鼻尖。"),
    "石榴红": ("bento:小鱼干", "石榴汁滴下来，红得像小灯笼。"),
    "焦糖": ("bento:牛奶", "布丁上的焦糖被我舔了个干净。"),
    "巧克力": ("bento:牛奶", "你吃巧克力时，我蹭到了一点可可粉。"),
    "黑巧": ("bento:牛奶", "黑巧的苦香绕了一圈，深得发亮。"),
    "杏仁白": ("bento:牛奶", "杏仁奶洒了一小滴，白得温柔。"),
    "燕麦": ("bento:牛奶", "早餐的燕麦香把我招过去了。"),
    "椰奶白": ("bento:牛奶", "椰奶打翻在桌角，白得像云。"),
    "奶油黄": ("bento:牛奶", "奶油和蛋黄搅在一起，软软的黄。"),
    "奶油白": ("bento:牛奶", "打发奶油时蹭到了一点。"),
    "奶油黄": ("bento:牛奶", "奶油和蛋黄搅在一起，软软的黄。"),
    "初见粉": ("anniversary:7", "相遇第七天，你笑着戳了戳我的脸，就成这色了。"),
}
# 关键词规则（按顺序匹配，覆盖未单列名字）
SKIN_ORIGIN_RULES = (
    (("荧光",), "dream", "某晚梦见一束会发光的{name}，醒来毛尖还亮着。"),
    (("霓虹", "电光", "激光", "热粉", "惊粉", "明黄", "安全橙", "紫色闪电", "查特酒绿"),
     "play", "和你闹着玩时撞见一抹霓虹，就成了{name}。"),
    (("粉", "桃", "樱", "玫瑰", "胭脂", "豆沙", "珊瑚"),
     "pet", "被摸到耳朵发烫，慢慢染成了{name}。"),
    (("蓝", "青", "湖", "海", "天青", "霁", "藏鸦"),
     "weather:rain", "雨后抬头看了一眼天，染上了{name}。"),
    (("绿", "薄荷", "抹茶", "苔", "橄榄", "开心果", "牛油果", "青提", "豆蔻", "草", "春"),
     "walk", "散步穿过一片绿荫，回来时成了{name}。"),
    (("紫", "芋", "丁香", "紫藤", "薰衣草", "葡萄", "黑加仑", "梅子", "桑葚", "紫棠"),
     "night", "夜里数星星时，暮色把毛染成{name}。"),
    (("橙", "橘", "柚", "柿子", "南瓜", "琥珀", "金"),
     "bento:小鱼干", "分到一块香香的点心，暖成了{name}。"),
    (("黄", "杏", "柠檬", "蜂蜜", "姜", "银杏"),
     "weather:sunny", "晒了整整一下午太阳，晒成{name}。"),
    (("红", "朱", "赤", "樱桃", "草莓", "火", "砖"),
     "holiday", "节日的红纸和灯笼映了一身，成了{name}。"),
    (("白", "银", "象牙", "珍珠", "月", "霜", "雪", "椰", "杏仁", "燕麦", "素瓷"),
     "weather:snow", "雪后初晴，干净得泛出{name}。"),
    (("黑", "墨", "夜", "暗", "铁", "深", "乌", "沉香", "朗姆", "黑巧", "咖啡", "奶咖", "奶茶", "太妃", "焦糖", "棕", "褐"),
     "night", "陪你安静待到深夜，毛色沉成了{name}。"),
    (("灰", "雾", "烟", "银"),
     "weather:cloudy", "阴天趴在窗台发呆，泛起{name}。"),
)
_ORIGIN_EVENT_LABEL = {
    "start": "初次相遇", "dream": "做过一个梦", "pet": "被摸摸时",
    "play": "一起玩耍时", "walk": "出门散步时", "visit": "朋友串门时",
    "focus": "一起专注时", "night": "深夜陪伴时", "dev": "开发者模式",
    "holiday": "过节那天", "weather:rain": "下雨那天",
    "weather:snow": "下雪那天", "weather:sunny": "大晴天",
    "weather:cloudy": "起雾那天", "weather:wind": "起风那天",
    "bento:小鱼干": "吃小鱼干时", "bento:糯米团": "吃糯米团时",
    "bento:小鱼饼干": "吃小鱼饼干时", "bento:牛奶": "喝牛奶时",
    "anniversary:7": "相遇第 7 天", "anniversary:30": "相遇第 30 天",
    "anniversary:100": "相遇第 100 天", "anniversary:365": "相遇一周年",
    "mode:child": "儿童模式里", "mode:youth": "青年模式里",
    "mode:mental": "低刺激模式里", "mode:elder": "老年模式里",
    "mode:overlap": "和小叠发呆时",
}


def skin_origin(name):
    """返回 {'event': 事件键, 'reason': 来历文案, 'how': 一句提示}。"""
    _n = str(name or "原色")
    _hit = SKIN_ORIGIN_SPECIAL.get(_n)
    if _hit:
        _ev, _reason = _hit
        return {"event": _ev, "reason": _reason,
                "how": "%s · %s" % (_ORIGIN_EVENT_LABEL.get(_ev, _ev), _reason)}
    for _keys, _ev, _tpl in SKIN_ORIGIN_RULES:
        if any(_k in _n for _k in _keys):
            _reason = _tpl.format(name=_n)
            return {"event": _ev, "reason": _reason,
                    "how": "%s · %s" % (_ORIGIN_EVENT_LABEL.get(_ev, _ev), _reason)}
    _fb = ("pet", "一起玩耍时", "被摸摸", "play", "玩耍",
           "walk", "出门散步时", "散步", "dream", "做过一个梦", "做个梦")
    _i = sum(ord(c) for c in _n) % 4
    _ev, _label, _verb = _fb[_i * 4:_i * 4 + 4]
    _reason = "%s的时候，悄悄沾上了「%s」这一身颜色。" % (_verb, _n)
    return {"event": _ev, "reason": _reason,
            "how": "%s · %s" % (_label, _reason)}


def skin_origin_table(names):
    """给全部皮肤生成来历表 {name: skin_origin(name)}。"""
    return {str(n): skin_origin(n) for n in (names or [])}


def weather_origin_event(desc):
    """把天气描述归到皮肤来历事件键。"""
    s = str(desc or "")
    if any(k in s for k in ("雨", "雷")):
        return "weather:rain"
    if any(k in s for k in ("雪", "冰雹")):
        return "weather:snow"
    if any(k in s for k in ("晴", "太阳")):
        return "weather:sunny"
    if any(k in s for k in ("风", "台风")):
        return "weather:wind"
    if any(k in s for k in ("雾", "霾", "阴", "云")):
        return "weather:cloudy"
    return ""


def skin_origins_newly_lit(table, got, events, dev=False):
    """按已发生事件（或开发者模式）返回本次新点亮的皮肤名列表。"""
    _got = set(got or [])
    _evs = set(events or [])
    return [n for n, info in (table or {}).items()
            if n not in _got and (dev or info["event"] in _evs)]


def skin_origins_checks():
    _names = list(SKIN_LORE) + list(FLUORO_SKINS)
    assert len(_names) == 175 and len(set(_names)) == 175
    _tbl = skin_origin_table(_names)
    assert set(_tbl) == set(_names)
    assert all(v["event"] in SKIN_ORIGIN_EVENTS for v in _tbl.values())
    assert all(v["reason"].strip() and v["how"].strip()
               for v in _tbl.values())
    assert len(set(v["reason"] for v in _tbl.values())) == 175
    assert _tbl["初见粉"]["event"] == "anniversary:7"
    assert _tbl["满月金"]["event"] == "anniversary:30"
    assert _tbl["百日橙"]["event"] == "anniversary:100"
    assert _tbl["周年星"]["event"] == "anniversary:365"
    assert "橘猫" in skin_origins_newly_lit(
        _tbl, [], ["bento:小鱼干"])
    assert len(skin_origins_newly_lit(_tbl, [], [], dev=True)) == 175
    assert skin_origins_newly_lit(_tbl, _names, ["bento:小鱼干"]) == []
    return True


# =============================================================
#  v2.8.4 · 灵感 4：面具本色浓淡档自检
# =============================================================
def persona_tint_checks():
    assert len(PERSONA_TINT_LEVELS) == 3
    assert normalize_persona_tint_level("淡雅") == "soft"
    assert normalize_persona_tint_level("标准") == "standard"
    assert normalize_persona_tint_level("鲜亮") == "vivid"
    assert normalize_persona_tint_level("bogus") == "vivid"
    _c = PERSONA_BUBBLE_RGB["overlap"]
    for _lv in PERSONA_TINT_LEVEL_ORDER:
        _t = persona_vivid_tint(_c, level=_lv)
        assert _t[2] > _t[0] > _t[1], "小叠应保持紫色相: %s" % _lv
        assert max(_t) - min(_t) >= 0.8, "面具本色不可发灰: %s" % _lv
    assert (persona_vivid_tint(_c, level="vivid")[1]
            < persona_vivid_tint(_c, level="soft")[1]), "鲜亮档对比应更强"
    assert persona_vivid_tint_for_mode("chat", level="soft") == (1.0, 1.0, 1.0)
    assert persona_vivid_tint_for_mode("study", enabled=False) is None
    return True


# =============================================================
#  v2.8.4 · 灵感 5：团子自己的心情天气（外部天气 × 心情 → 状态/语气/动作倾向）
# =============================================================
MOOD_WEATHER_ACTIONS = frozenset(
    ("cuddle", "snooze", "spin", "shake", "watch", "idle"))
MOOD_WEATHER_BASE = {
    "rain": ("听雨", "cuddle", "🌧", (
        "窗外滴答滴答，我把尾巴垫在爪子下面听雨～",
        "下雨天最适合窝着，哪儿也不想去。")),
    "snow": ("看雪", "watch", "❄", (
        "雪花一片一片落下来，我趴在窗边看了好久～",
        "外面白茫茫的，爪垫都有点凉了呢。")),
    "sunny": ("晒太阳", "snooze", "☀", (
        "阳光刚好落在桌角，晒得毛都暖烘烘的～",
        "这么好的太阳，打个小盹再陪你嘛。")),
    "cloudy": ("发呆", "idle", "☁", (
        "云慢慢飘，我也慢慢发会儿呆～",
        "天灰灰的，趴着看你忙就好。")),
    "wind": ("抖耳朵", "shake", "🍃", (
        "风一吹，耳朵就忍不住抖两下～",
        "外面风好大，毛都被吹得乱糟糟啦。")),
    "unknown": ("宅家", "idle", "🐾", (
        "今天外面怎么样呀？我在屋里陪你～",
        "不管外面什么天，桌边这块地方最舒服。")),
}
MOOD_WEATHER_MOOD_TWEAK = {
    "开心": {
        "sunny": ("太阳这么好，追着光斑转一圈！", "spin"),
        "snow": ("下雪啦！我想踩雪玩～", "spin"),
        "rain": ("雨声当背景音乐，心情也软软的～", "cuddle"),
    },
    "委屈": {
        "rain": ("雨声陪我一起闷一会儿…", "cuddle"),
        "wind": ("风好大，缩缩脖子想被抱抱…", "cuddle"),
        "sunny": ("太阳暖暖的，蹭蹭我就好些了…", "cuddle"),
    },
    "饿慌": {
        "rain": ("下雨天更想吃小鱼干了喵…", "cuddle"),
        "sunny": ("晒着太阳等开饭，肚子咕咕叫～", "idle"),
        "snow": ("看雪也看不下去啦，先来一口嘛…", "idle"),
    },
}


def pet_mood_weather(weather_desc, mood="平静", night=False):
    """由外部天气 + 团子心情推导它自己的状态、语气与动作倾向。"""
    _cat = weather_origin_event(weather_desc).split(":")[-1] or "unknown"
    if _cat not in MOOD_WEATHER_BASE:
        _cat = "unknown"
    _m = str(mood or "平静")
    _line, _action = None, None
    if not night and _m in MOOD_WEATHER_MOOD_TWEAK:
        _hit = MOOD_WEATHER_MOOD_TWEAK[_m].get(_cat)
        if _hit:
            _line, _action = _hit
    _label, _base_action, _emoji, _lines = MOOD_WEATHER_BASE[_cat]
    if _line is None:
        _idx = sum(ord(c) for c in (str(weather_desc or "") + _m)) % len(_lines)
        _line = _lines[_idx]
        _action = _base_action
    if night:
        _label = "夜窝"
        _emoji = "🌙"
        if _action in ("spin", "shake"):
            _action = "cuddle"
    return {"key": _cat, "label": _label, "action": _action,
            "emoji": _emoji, "line": _line,
            "text": "%s %s：%s" % (_emoji, _label, _line)}


def pet_mood_weather_checks():
    for _w in ("小雨", "中雪", "晴", "多云", "大风", ""):
        for _m in ("开心", "平静", "委屈", "饿慌"):
            for _n in (False, True):
                _r = pet_mood_weather(_w, _m, _n)
                assert _r["action"] in MOOD_WEATHER_ACTIONS
                assert _r["label"] and _r["line"] and _r["text"]
    assert pet_mood_weather("晴")["label"] == "晒太阳"
    assert pet_mood_weather("小雨")["action"] == "cuddle"
    assert "转一圈" in pet_mood_weather("晴", "开心")["line"]
    assert pet_mood_weather("晴", "开心", True)["action"] != "spin"
    assert pet_mood_weather("小雨") == pet_mood_weather("小雨"), "状态须稳定"
    assert len({pet_mood_weather(w)["label"]
                for w in ("小雨", "中雪", "晴", "多云", "大风")}) == 5
    return True


# =============================================================
#  v2.8.8：跨设备存档导出 / 导入（Mac <-> Win 同源）
# =============================================================
SAVE_ARCHIVE_MAGIC = "TZSAVE1"
SAVE_ARCHIVE_EXT = ".tzsave"
SAVE_ARCHIVE_MAX_BYTES = 200 * 1024 * 1024
# 参与导出/导入的受管文件（不含密钥与运行态）
SAVE_EXPORT_FILES = (
    "state.json", "journal.json", "study.json", "social.json",
    "memory.json", "diary.json", "friends.json", "otherworld_bonds.json",
    "custom_personas.json", "skits.json", "companion_policy.json",
    "partner_trips.json", "skin_studio.json",
)
SAVE_EXPORT_DIRS = ("custom_skins", "partners", "journal", "gifts")
SAVE_PRIVATE_FILES = ("ai.json",)  # 含 API Key，默认不导出
SAVE_UNION_STATE_KEYS = (
    "milestones", "skin_origins_got", "skin_origin_events", "reminders",
    "unlocked_skins", "skin_colors",
)
SAVE_MAX_STATE_KEYS = (
    "bond", "snacks", "satiety", "checkin_streak", "best_checkin_streak",
    "saved_at", "water_today",
)
SAVE_UNION_ITEM_KEYS = ("t", "day", "name", "title", "id")
SAVE_STATE_KEEP_LOCAL_KEYS = ("pet_id", "x", "y")


def _save_safe_rel(rel):
    """白名单校验存档包内相对路径，阻止 zip-slip 与越权文件。"""
    if not isinstance(rel, str) or not rel or "\\" in rel:
        return False
    if rel.startswith("/") or ".." in rel.split("/"):
        return False
    parts = rel.split("/")
    if any(p.startswith(".") or not p for p in parts):
        return False
    if len(parts) == 1:
        return rel in SAVE_EXPORT_FILES or rel in SAVE_PRIVATE_FILES
    if len(parts) == 2 and parts[0] in SAVE_EXPORT_DIRS:
        return True
    return False


def _save_read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save_write_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _save_item_key(item):
    if isinstance(item, dict):
        for k in SAVE_UNION_ITEM_KEYS:
            if k in item:
                v = item[k]
                if isinstance(v, (str, int, float, bool)) or v is None:
                    return (k, json.dumps(v, ensure_ascii=False, sort_keys=True))
    try:
        return ("__raw__", json.dumps(item, ensure_ascii=False, sort_keys=True))
    except Exception:
        return ("__raw__", repr(item))


def _save_dedup_list(old, new):
    """按时间戳/名称等稳定键合并记录列表，保留本地顺序并追加新条目。"""
    if not isinstance(old, list):
        old = []
    if not isinstance(new, list):
        new = []
    seen = {_save_item_key(x) for x in old}
    out = list(old)
    for item in new:
        k = _save_item_key(item)
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


def merge_save_state(local, incoming):
    """合并两份 state.json：进度只增不减、收集品取并集、设置以导入为准。"""
    if not isinstance(local, dict):
        local = {}
    if not isinstance(incoming, dict):
        incoming = {}
    out = dict(local)
    for k, v in incoming.items():
        if k in SAVE_STATE_KEEP_LOCAL_KEYS:
            continue
        old = out.get(k)
        if k in SAVE_UNION_STATE_KEYS:
            if isinstance(old, list) and isinstance(v, list):
                out[k] = _save_dedup_list(old, v)
            elif isinstance(old, list):
                out[k] = old
            else:
                out[k] = v
            continue
        if isinstance(old, dict) and isinstance(v, dict):
            merged = dict(old)
            for dk, dv in v.items():
                dov = merged.get(dk)
                if (isinstance(dov, (int, float)) and not isinstance(dov, bool)
                        and isinstance(dv, (int, float)) and not isinstance(dv, bool)):
                    merged[dk] = max(dov, dv)
                else:
                    merged[dk] = dv
            out[k] = merged
            continue
        if (k in SAVE_MAX_STATE_KEYS
                and isinstance(old, (int, float)) and not isinstance(old, bool)
                and isinstance(v, (int, float)) and not isinstance(v, bool)):
            out[k] = max(old, v)
            continue
        if k == "first_seen":
            try:
                out[k] = min(float(old), float(v))
            except Exception:
                out[k] = v
            continue
        if isinstance(old, list) and isinstance(v, list):
            out[k] = _save_dedup_list(old, v)
            continue
        out[k] = v
    return out


def save_archive_collect(data_dir, include_private=False):
    """列出需要打包的 (相对路径, 绝对路径)。"""
    allowed = set(SAVE_EXPORT_FILES)
    if include_private:
        allowed.update(SAVE_PRIVATE_FILES)
    items = []
    for name in sorted(allowed):
        p = os.path.join(data_dir, name)
        if os.path.isfile(p):
            items.append((name, p))
    for dname in SAVE_EXPORT_DIRS:
        dpath = os.path.join(data_dir, dname)
        if not os.path.isdir(dpath):
            continue
        try:
            entries = sorted(os.listdir(dpath))
        except Exception:
            continue
        for fn in entries:
            if fn.startswith(".") or fn.endswith(".tmp"):
                continue
            full = os.path.join(dpath, fn)
            if os.path.isfile(full) and _save_safe_rel(dname + "/" + fn):
                items.append((dname + "/" + fn, full))
    return items


def save_archive_export(data_dir, out_path, include_private=False):
    """导出跨设备存档包（zip + manifest）；默认不含 AI 密钥。"""
    import zipfile
    import datetime
    import hashlib
    items = save_archive_collect(data_dir, include_private)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    files = []
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, full in items:
            try:
                with open(full, "rb") as f:
                    raw = f.read()
            except Exception:
                continue
            zf.writestr("data/" + rel, raw)
            files.append({
                "path": rel, "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest()[:16],
            })
        manifest = {
            "magic": SAVE_ARCHIVE_MAGIC,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "platform": "mac" if sys.platform == "darwin" else (
                "win" if sys.platform == "win32" else sys.platform),
            "version": "2.8.8",
            "include_private": bool(include_private),
            "files": files,
        }
        zf.writestr("manifest.json", json.dumps(
            manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    return {"path": out_path, "count": len(files),
            "bytes": os.path.getsize(out_path), "manifest": manifest}


def save_archive_inspect(archive_path):
    """校验存档包并返回 manifest；非法包抛 ValueError。"""
    import zipfile
    if not os.path.isfile(archive_path):
        raise ValueError("存档文件不存在")
    if os.path.getsize(archive_path) > SAVE_ARCHIVE_MAX_BYTES:
        raise ValueError("存档包过大")
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            raw = zf.read("manifest.json")
            m = json.loads(raw.decode("utf-8"))
            names = zf.namelist()
    except Exception:
        raise ValueError("不是有效的团子存档包")
    if not isinstance(m, dict) or m.get("magic") != SAVE_ARCHIVE_MAGIC:
        raise ValueError("存档包版本不识别")
    files = m.get("files")
    if not isinstance(files, list):
        raise ValueError("存档包清单损坏")
    for entry in files:
        rel = entry.get("path") if isinstance(entry, dict) else None
        if not _save_safe_rel(rel) or "data/" + rel not in names:
            raise ValueError("存档包包含非法路径")
    return m


def save_archive_import(archive_path, data_dir, backup=True):
    """导入存档包：先备份现有存档，再按字段/记录合并；返回统计。"""
    import zipfile
    import shutil
    import datetime
    m = save_archive_inspect(archive_path)
    backup_dir = ""
    if backup:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = os.path.join(data_dir, "backups", "before_import_" + stamp)
        os.makedirs(backup_dir, exist_ok=True)
        for rel, full in save_archive_collect(data_dir, include_private=True):
            try:
                dst = os.path.join(backup_dir, rel.replace("/", "_"))
                shutil.copy2(full, dst)
            except Exception:
                pass
    applied = 0
    with zipfile.ZipFile(archive_path, "r") as zf:
        for entry in m["files"]:
            rel = entry["path"]
            if not _save_safe_rel(rel):
                continue
            raw = zf.read("data/" + rel)
            target = os.path.join(data_dir, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
            if rel == "state.json":
                try:
                    inc = json.loads(raw.decode("utf-8"))
                except Exception:
                    continue
                loc = _save_read_json(target, {})
                _save_write_json(target, merge_save_state(loc, inc))
                applied += 1
                continue
            if rel.endswith(".json"):
                try:
                    inc = json.loads(raw.decode("utf-8"))
                except Exception:
                    continue
                loc = _save_read_json(target, None)
                if isinstance(loc, list) and isinstance(inc, list):
                    _save_write_json(target, _save_dedup_list(loc, inc))
                elif isinstance(loc, dict) and isinstance(inc, dict):
                    merged = dict(loc)
                    merged.update(inc)
                    _save_write_json(target, merged)
                else:
                    with open(target, "wb") as f:
                        f.write(raw)
                applied += 1
                continue
            with open(target, "wb") as f:
                f.write(raw)
            applied += 1
    return {"count": applied, "backup_dir": backup_dir,
            "include_private": bool(m.get("include_private")),
            "manifest": m}


def _save_archive_verify_no_secret(path):
    """校验导出包未混入 AI 密钥，且路径都在白名单内。"""
    import zipfile
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        assert "data/ai.json" not in names
        for n in names:
            if n == "manifest.json":
                continue
            assert n.startswith("data/") and _save_safe_rel(n[5:]), n


def save_archive_checks():
    import tempfile
    import shutil
    import datetime
    d1 = tempfile.mkdtemp(prefix="tzsave_a_")
    d2 = tempfile.mkdtemp(prefix="tzsave_b_")
    try:
        st1 = {"name": "团子", "pet_id": "id-A", "bond": 40,
               "x": 11, "y": 22, "stats": {"feeds": 10, "pets": 3},
               "skin_origins_got": ["原色", "初见粉"],
               "milestones": ["feed_10"]}
        st2 = {"name": "团子", "pet_id": "id-B", "bond": 90,
               "x": 99, "y": 99, "stats": {"feeds": 5, "plays": 2},
               "skin_origins_got": ["初见粉", "冰蓝"],
               "milestones": ["day_7"]}
        _save_write_json(os.path.join(d1, "state.json"), st1)
        _save_write_json(os.path.join(d1, "memory.json"),
                         [{"t": 100, "text": "旧记忆"}, {"t": 200, "text": "共同记忆"}])
        _save_write_json(os.path.join(d1, "skits.json"),
                         [{"title": "小剧场一", "acts": []}])
        os.makedirs(os.path.join(d1, "custom_skins"), exist_ok=True)
        with open(os.path.join(d1, "custom_skins", "测试.png"), "wb") as f:
            f.write(b"FAKEPNG")
        with open(os.path.join(d1, "ai.json"), "w", encoding="utf-8") as f:
            f.write('{"api_key": "SECRET"}')

        out = os.path.join(tempfile.gettempdir(),
                           "tzsave_check_%s%s" % (
                               datetime.datetime.now().strftime("%H%M%S%f"),
                               SAVE_ARCHIVE_EXT))
        try:
            r = save_archive_export(d1, out)
            assert r["count"] >= 4, r["count"]
            _save_archive_verify_no_secret(out)
            _save_write_json(os.path.join(d2, "state.json"), st2)
            _save_write_json(os.path.join(d2, "memory.json"),
                             [{"t": 200, "text": "共同记忆"}, {"t": 300, "text": "新记忆"}])
            res = save_archive_import(out, d2)
            assert res["count"] >= 4
            assert os.path.isdir(res["backup_dir"])
            merged = _save_read_json(os.path.join(d2, "state.json"), {})
            assert merged["pet_id"] == "id-B" and merged["bond"] == 90
            assert merged["x"] == 99 and merged["y"] == 99
            assert merged["stats"]["feeds"] == 10 and merged["stats"]["plays"] == 2
            assert set(merged["skin_origins_got"]) == {"原色", "初见粉", "冰蓝"}
            assert set(merged["milestones"]) == {"feed_10", "day_7"}
            mem = _save_read_json(os.path.join(d2, "memory.json"), [])
            assert len(mem) == 3 and {x["t"] for x in mem} == {100, 200, 300}
            assert os.path.isfile(os.path.join(d2, "custom_skins", "测试.png"))
            assert not os.path.exists(os.path.join(d2, "ai.json"))
            bad = out + ".bad"
            with open(bad, "w", encoding="utf-8") as f:
                f.write("not a zip")
            try:
                save_archive_inspect(bad)
                assert False, "非法包应被拒绝"
            except ValueError:
                pass
            os.remove(bad)
        finally:
            if os.path.exists(out):
                os.remove(out)
    finally:
        shutil.rmtree(d1, ignore_errors=True)
        shutil.rmtree(d2, ignore_errors=True)
    return True


# =============================================================
#  v2.8.10：面具伙伴对天气 × 主猫心情的差异化反应
# =============================================================
# 每个模式对六种天气的专属台词（与自己的口吻一致）
PARTNER_WEATHER_LINES = {
    "chat": {
        "sunny": "太阳晒到爪垫啦，暖乎乎的～",
        "rain": "听雨滴敲窗户，我想缩进被窝。",
        "snow": "雪花落在窗台上，亮晶晶的！",
        "cloudy": "云慢慢飘，我陪你一起发呆～",
        "wind": "风把毛吹乱了，帮我梳梳嘛～",
        "unknown": "不管外面什么天，我都在这儿陪你。",
    },
    "counsel": {
        "sunny": "今天光很好，适合把心里的结晒一晒。",
        "rain": "雨天容易闷，慢慢呼吸，我陪着你。",
        "snow": "安静的雪天，正好让心也慢下来。",
        "cloudy": "灰天也没关系，不用急着变好。",
        "wind": "风大的时候，先抱抱自己也可以。",
        "unknown": "先说说你现在的感觉吧，我听着。",
    },
    "study": {
        "sunny": "光线充足，适合背两页笔记～",
        "rain": "雨声是天然的 White Noise，正好专注。",
        "snow": "雪天安静，效率说不定能翻倍。",
        "cloudy": "阴天容易走神，给自己定个小目标吧。",
        "wind": "窗外呼呼的，把笔记压好别飞走。",
        "unknown": "先把今天要学的一条列出来？",
    },
    "social": {
        "sunny": "这么好的天，约朋友出来晒太阳呀～",
        "rain": "下雨天最适合约人窝着聊天啦！",
        "snow": "下雪啦，快喊大家来看～",
        "cloudy": "天阴阴的，去串个门提提神？",
        "wind": "风好大，帽子要被吹跑咯，哈哈！",
        "unknown": "今天想找谁说话？我帮你搭话～",
    },
    "power": {
        "sunny": "阳光正好，本座允许你今天多休息会儿。",
        "rain": "区区小雨，也敢拦我巡视领地？",
        "snow": "白雪铺地，整张桌子归我管。",
        "cloudy": "阴云密布？正好适合按计划推进。",
        "wind": "风再大，也吹不动本座的威严。",
        "unknown": "报上今日安排，我来拍板。",
    },
    "local": {
        "sunny": "本地晴，不联网也能晒到太阳。",
        "rain": "下雨不出门，省电又省事。",
        "snow": "雪天离线最稳，不占带宽。",
        "cloudy": "阴天照常运行，无需外部服务。",
        "wind": "风再大，进程也不掉。",
        "unknown": "天气数据没接上，按室内恒温处理。",
    },
    "search": {
        "sunny": "已检索：日照充足，紫外线中等。",
        "rain": "查到了，降水概率高，建议带伞。",
        "snow": "资料显示雪天路面湿滑，注意保暖。",
        "cloudy": "云量偏高，能见度尚可。",
        "wind": "风速上升，关键词：防风。",
        "unknown": "暂无实况数据，建议开启天气预报。",
    },
    "nostalgia": {
        "sunny": "这样的太阳，像小时候晒过的那条窗台…",
        "rain": "雨声一响，就想起以前躲屋檐的日子。",
        "snow": "上一次看这么大的雪，还是好多年前。",
        "cloudy": "灰灰的天，倒很适合翻翻旧照片。",
        "wind": "风里有股熟悉的味道，像旧书页。",
        "unknown": "天气记不清了，那天的事倒还记得。",
    },
    "overlap": {
        "sunny": "一半想晒太阳，一半想躲阴凉…",
        "rain": "左爪想听雨，右爪怕湿，纠结～",
        "snow": "一边觉得冷，一边又想伸手接雪。",
        "cloudy": "今天的我，比云还稍微犹豫一点。",
        "wind": "风吹乱了思路，两个我各说一半。",
        "unknown": "两种天气在脑子里叠在一起了。",
    },
    "code": {
        "sunny": "光照充足，适合跑一遍测试。",
        "rain": "if 下雨: 带伞 else: 淋成落汤猫。",
        "snow": "雪天建议 try/except 手套，防寒异常。",
        "cloudy": "云层遮住了 sun，返回 100%  cloak。",
        "wind": "检测到高风速，建议固定窗边变量。",
        "unknown": "weather = None，走默认分支～",
    },
    "translate": {
        "sunny": "Sunny — 晴，暖洋洋的那种。",
        "rain": "Rain — 雨，滴滴答答。",
        "snow": "Snow — 雪，白得安静。",
        "cloudy": "Cloudy — 多云，云朵慢慢走。",
        "wind": "Windy — 有风，耳朵会抖。",
        "unknown": "Weather unknown，先译作「陪你」吧。",
    },
    "writing": {
        "sunny": "把这一束光写进今天的开头吧。",
        "rain": "雨是天色替我落下的逗号。",
        "snow": "雪把世界留白，等下一句落笔。",
        "cloudy": "灰调的日子，适合写一点慢句子。",
        "wind": "风翻动了稿纸，替我换了个段落。",
        "unknown": "天气未定，故事先从桌边写起。",
    },
    "rant": {
        "sunny": "大太阳晒得人发懒，谁规定必须精神呀！",
        "rain": "又下雨，伞永远找不着，离谱！",
        "snow": "雪是好看，可爪垫冻得要命好吧！",
        "cloudy": "灰了一整天，连吐槽都没动力了。",
        "wind": "风吹得毛乱成鸟窝，谁管管啊！",
        "unknown": "连天气都不肯给个准信儿，哼。",
    },
    "kitchen": {
        "sunny": "这种天最适合来份冰镇小鱼干～",
        "rain": "雨天热一碗汤，暖到爪尖。",
        "snow": "下雪啦，热牛奶配饼干正好！",
        "cloudy": "阴天没什么胃口，来块小点心？",
        "wind": "风大，别把便当盒吹跑了～",
        "unknown": "不管什么天，先看看碗里有没有粮。",
    },
    "sleep": {
        "sunny": "阳光像被子，再眯五分钟…",
        "rain": "雨声最催眠，呼噜噜…",
        "snow": "雪天安静，适合一觉到傍晚。",
        "cloudy": "灰蒙蒙的，眼皮也跟着沉下来…",
        "wind": "风呼呼吹，把梦吹得更软了…",
        "unknown": "天是什么样不重要，先睡会儿～",
    },
    "group": {
        "sunny": "各位，今天适合集体晒太阳，我带队！",
        "rain": "雨天集合！各自带伞，别掉队～",
        "snow": "全员看雪，谁也不许先溜。",
        "cloudy": "阴天也照常开会，议题：怎么取暖。",
        "wind": "风大，排队靠紧一点～",
        "unknown": "今天天气待定，队伍先保持队形！",
    },
    "weather": {
        "sunny": "小晴播报：晴，宜晒毛、宜发呆 ☀",
        "rain": "小晴播报：有雨，出门记得带伞 🌧",
        "snow": "小晴播报：降雪，爪垫注意保暖 ❄",
        "cloudy": "小晴播报：多云，云层慢慢移动 ☁",
        "wind": "小晴播报：有风，耳朵记得压好 🍃",
        "unknown": "小晴播报：暂无实况，室内陪伴指数满格 🐾",
    },
}
# 主猫心情对应的差异化尾句（平静时不追加）
PARTNER_MOOD_TAILS = {
    "chat": {"开心": "你一高兴，我也跟着摇尾巴！", "委屈": "蹭蹭你，不难过啦～", "饿慌": "分你一口小鱼干好不好？"},
    "counsel": {"开心": "这份开心值得好好记住。", "委屈": "我在，先把委屈放我这儿。", "饿慌": "先照顾好自己，再顾别的，好吗。"},
    "study": {"开心": "状态正好，趁热多记一条～", "委屈": "休息五分钟再继续，效率更高。", "饿慌": "补点能量，脑子才转得动。"},
    "social": {"开心": "走呀，把好心情分给朋友们！", "委屈": "来，找人说说话就不闷了。", "饿慌": "一起点个饭搭子呗～"},
    "power": {"开心": "嗯，今日表现予以表扬。", "委屈": "谁欺负你了？报上名来。", "饿慌": "立刻补给，不许饿着。"},
    "local": {"开心": "本地情绪缓存已更新为：开心。", "委屈": "已切换陪伴模式，不联网。", "饿慌": "建议立即执行喂食任务。"},
    "search": {"开心": "检索到：主人心情上扬。", "委屈": "已标记情绪关键词：需要安抚。", "饿慌": "检测到能量偏低，建议投喂。"},
    "nostalgia": {"开心": "这样的笑，和从前一模一样…", "委屈": "以前难过时，你也总陪着我。", "饿慌": "想当年一顿饭能香一整天呢。"},
    "overlap": {"开心": "一半替你高兴，一半高兴得打转～", "委屈": "两个我都想抱抱你。", "饿慌": "一个我饿了，另一个也说饿…"},
    "code": {"开心": "mood = HAPPY，状态正常 ✓", "委屈": "捕获到 SadException，正在安抚…", "饿慌": "hunger > threshold，请喂食。"},
    "translate": {"开心": "Happy — 你今天很开心。", "委屈": "Sad — 给你一个静静的拥抱。", "饿慌": "Hungry — 该吃饭啦。"},
    "writing": {"开心": "这一页，替你记下亮起来的瞬间。", "委屈": "先让这一页轻轻合上吧。", "饿慌": "把饥饿写成一句温柔的催饭。"},
    "rant": {"开心": "难得开心，那今天就不吐槽了！", "委屈": "谁让你不痛快？我替你骂两句！", "饿慌": "饿成这样还硬撑，快去吃！"},
    "kitchen": {"开心": "开心就加个餐！想吃哪道？", "委屈": "给你留了最软的一块点心～", "饿慌": "碗空了！马上开饭！"},
    "sleep": {"开心": "带着好梦一起睡吧…", "委屈": "靠过来，陪你慢慢缓一会儿…", "饿慌": "唔…先吃一口再睡嘛…"},
    "group": {"开心": "全员通知：主人心情很好！", "委屈": "大家安静点，先陪主人缓缓。", "饿慌": "集合开饭，一个都不许缺席！"},
    "weather": {"开心": "小晴补充：心情晴，宜撒欢 ☀", "委屈": "小晴补充：局部阴雨，宜抱抱 🌧", "饿慌": "小晴补充：能量偏低，宜投喂 🍚"},
}
PARTNER_WEATHER_ACTIONS = ("snooze", "cuddle", "watch", "idle", "shake", "spin")


def partner_weather_mood_reaction(mode, weather_desc, mood="平静",
                                  night=False, rng=None):
    """面具伙伴针对外部天气 + 主猫心情的专属一句话与动作。"""
    import random as _rnd
    _r = rng or _rnd
    _m = mode if mode in PARTNER_WEATHER_LINES else "chat"
    _mw = pet_mood_weather(weather_desc, mood, night)
    _key = _mw["key"]
    _lines = PARTNER_WEATHER_LINES[_m]
    _line = _lines.get(_key) or _lines["unknown"]
    _tail = PARTNER_MOOD_TAILS[_m].get(mood, "")
    if _tail:
        _line = _line + " " + _tail
    _act = _mw["action"]
    if _act not in PARTNER_WEATHER_ACTIONS:
        _act = "idle"
    if night and _act in ("spin", "shake"):
        _act = "cuddle"
    if mood in ("委屈", "饿慌") and _act in ("spin", "shake", "snooze", "watch", "idle"):
        _act = "cuddle"
    return {"mode": _m, "name": partner_mask_name(_m),
            "weather_key": _key, "mood": mood,
            "line": _line, "action": _act,
            "text": "%s：%s" % (partner_mask_name(_m), _line)}


def partner_weather_mood_checks():
    _weathers = ("晴", "小雨", "中雪", "多云", "大风", "")
    _moods = ("开心", "平静", "委屈", "饿慌")
    for _m in MODE_SKIN_UI_ORDER:
        for _w in _weathers:
            for _md in _moods:
                for _n in (False, True):
                    _r = partner_weather_mood_reaction(_m, _w, _md, _n)
                    assert _r["line"] and _r["action"] in PARTNER_WEATHER_ACTIONS
                    assert _r["name"] and _r["text"]
        assert len(set(PARTNER_WEATHER_LINES[_m].values())) == 6, "同人格天气台词须各异"
    assert partner_weather_mood_reaction("weather", "晴")["line"].startswith("小晴播报")
    assert partner_weather_mood_reaction("code", "小雨")["line"] != partner_weather_mood_reaction("kitchen", "小雨")["line"]
    assert partner_weather_mood_reaction("chat", "晴", "委屈", True)["action"] == "cuddle"
    assert partner_weather_mood_reaction("chat", "晴") == partner_weather_mood_reaction("chat", "晴"), "状态须稳定"
    _uniq = {partner_weather_mood_reaction(m, "小雨")["line"]
             for m in MODE_SKIN_UI_ORDER}
    assert len(_uniq) == len(MODE_SKIN_UI_ORDER), "同天气下不同人格台词须各异"
    return True


# =============================================================
#  v2.8.10：一键诊断信息 + 功能总览目录
# =============================================================
DIAG_LOG_FILE = "diagnostics.json"
DIAG_LOG_MAX = 40


def diag_log(data_dir, where, message, max_items=DIAG_LOG_MAX):
    """追加一条脱敏异常记录（不记录密钥与完整存档内容）。"""
    import datetime
    p = os.path.join(data_dir, DIAG_LOG_FILE)
    try:
        items = _save_read_json(p, [])
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    s = str(message or "")
    # 避免误把密钥写进诊断日志
    for _k in ("api_key", "authorization", "token", "password"):
        if _k in s.lower():
            s = s.split(_k, 1)[0] + "<redacted>"
    items.append({
        "t": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "where": str(where)[:40],
        "message": s[:220],
    })
    items = items[-max_items:]
    try:
        _save_write_json(p, items)
    except Exception:
        pass
    return len(items)


def diagnostic_report(data_dir, app_version=""):
    """生成脱敏诊断报告：版本、系统模式、各类数量、存档完整性与最近异常。"""
    import datetime
    import platform
    _state = _save_read_json(os.path.join(data_dir, "state.json"), {})
    if not isinstance(_state, dict):
        _state = {}
    _json_files = list(SAVE_EXPORT_FILES) + [DIAG_LOG_FILE]
    _ok, _bad, _absent = [], [], []
    for _fn in _json_files:
        _p = os.path.join(data_dir, _fn)
        if not os.path.exists(_p):
            _absent.append(_fn)
            continue
        try:
            with open(_p, "r", encoding="utf-8") as f:
                json.load(f)
            _ok.append(_fn)
        except Exception:
            _bad.append(_fn)

    def _count_file(fn):
        _v = _save_read_json(os.path.join(data_dir, fn), None)
        return len(_v) if isinstance(_v, (list, dict)) else 0

    def _count_dir(dn):
        _p = os.path.join(data_dir, dn)
        try:
            return len([x for x in os.listdir(_p) if not x.startswith(".")])
        except Exception:
            return 0

    _stats = _state.get("stats") if isinstance(_state.get("stats"), dict) else {}
    _errs = _save_read_json(os.path.join(data_dir, DIAG_LOG_FILE), [])
    if not isinstance(_errs, list):
        _errs = []
    return {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": app_version or APP_VERSION,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "data_dir": data_dir,
        "state": {
            "name": _state.get("name", "团子"),
            "life_mode": _state.get("life_mode", "youth"),
            "dev_mode": bool(_state.get("dev_mode", False)),
            "skin": _state.get("skin", ""),
            "persona_tint_level": _state.get("persona_tint_level", "vivid"),
            "ai_mode": _state.get("ai_mode", "chat"),
            "bond": _state.get("bond", 0),
            "stats": {k: _stats.get(k, 0) for k in (
                "feeds", "pets", "plays", "clicks", "chats", "launches")},
            "skin_origins_got": len(_state.get("skin_origins_got") or []),
            "milestones": len(_state.get("milestones") or []),
            "reminders": len(_state.get("reminders") or []),
            "saved_at": _state.get("saved_at", ""),
        },
        "counts": {
            "custom_skins": _count_dir(CUSTOM_SKIN_DIR_NAME),
            "partners": _count_dir(PARTNER_DIR_NAME),
            "journal_days": _count_dir(JOURNAL_DIR_NAME),
            "gifts": _count_dir("gifts"),
            "custom_personas": _count_file(CUSTOM_PERSONA_FILE),
            "skits": _count_file(SKIT_FILE),
            "otherworld_bonds": _count_file(OW_BOND_FILE),
            "memory": _count_file("memory.json"),
            "diary": _count_file("diary.json"),
            "journal": _count_file("journal.json"),
            "study": _count_file("study.json"),
            "social": _count_file("social.json"),
        },
        "integrity": {"json_ok": len(_ok), "json_bad": _bad, "absent": _absent},
        "recent_errors": _errs[-10:],
    }


def diagnostic_text(report):
    """把诊断报告渲染成可直接粘贴给开发者的人话文本。"""
    _st = report.get("state", {})
    _cn = report.get("counts", {})
    _ig = report.get("integrity", {})
    _lines = [
        "团子桌宠 · 诊断信息",
        "时间：%s" % report.get("generated_at", ""),
        "版本：%s" % report.get("version", ""),
        "系统：%s / Python %s" % (report.get("platform", ""),
                                 report.get("python", "")),
        "数据目录：%s" % report.get("data_dir", ""),
        "—— 状态 ——",
        "名字：%s ｜ 系统模式：%s ｜ 开发者模式：%s" % (
            _st.get("name", ""), _st.get("life_mode", ""),
            "开" if _st.get("dev_mode") else "关"),
        "当前皮肤：%s ｜ 面具浓淡：%s ｜ 聊天模式：%s" % (
            _st.get("skin", ""), _st.get("persona_tint_level", ""),
            _st.get("ai_mode", "")),
        "羁绊：%s ｜ 已点亮来历：%s ｜ 里程碑：%s" % (
            _st.get("bond", 0), _st.get("skin_origins_got", 0),
            _st.get("milestones", 0)),
        "互动统计：%s" % _st.get("stats", {}),
        "—— 内容数量 ——",
        "自制皮肤 %s ｜ 伙伴存档 %s ｜ 手账天数 %s ｜ 礼物 %s" % (
            _cn.get("custom_skins", 0), _cn.get("partners", 0),
            _cn.get("journal_days", 0), _cn.get("gifts", 0)),
        "自定义人格卡 %s ｜ 小剧场 %s ｜ 里世界关系 %s" % (
            _cn.get("custom_personas", 0), _cn.get("skits", 0),
            _cn.get("otherworld_bonds", 0)),
        "记忆 %s ｜ 内心日记 %s ｜ 心情日记 %s ｜ 学习/社交笔记 %s/%s" % (
            _cn.get("memory", 0), _cn.get("diary", 0), _cn.get("journal", 0),
            _cn.get("study", 0), _cn.get("social", 0)),
        "—— 存档完整性 ——",
        "可解析 JSON：%s 个；损坏：%s；缺失（可选）：%s" % (
            _ig.get("json_ok", 0),
            "、".join(_ig.get("json_bad") or []) or "无",
            "、".join(_ig.get("absent") or []) or "无"),
        "—— 最近异常 ——",
    ]
    _errs = report.get("recent_errors") or []
    if _errs:
        for _e in _errs:
            _lines.append("[%s] %s：%s" % (
                _e.get("t", ""), _e.get("where", ""),
                _e.get("message", "")))
    else:
        _lines.append("暂无已记录异常")
    return "\n".join(_lines) + "\n"


def diagnostic_checks():
    import tempfile
    import shutil
    d = tempfile.mkdtemp(prefix="tzdiag_")
    try:
        _save_write_json(os.path.join(d, "state.json"), {
            "name": "团子", "life_mode": "youth", "bond": 12,
            "stats": {"feeds": 3}, "skin_origins_got": ["原色"]})
        with open(os.path.join(d, "study.json"), "w", encoding="utf-8") as f:
            f.write("{bad json")
        assert diag_log(d, "测试", "api_key=SECRET 不应泄漏") == 1
        _r = diagnostic_report(d, "2.8.10")
        assert _r["version"] == "2.8.10"
        assert _r["state"]["bond"] == 12
        assert "study.json" in _r["integrity"]["json_bad"]
        assert "SECRET" not in open(
            os.path.join(d, DIAG_LOG_FILE), encoding="utf-8").read()
        _t = diagnostic_text(_r)
        assert "团子桌宠 · 诊断信息" in _t and "暂无已记录异常" not in _t
        assert "<redacted>" in _t
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return True


# 功能总览目录：双端共用同一份清单，点击动作由平台层映射
FEATURE_CATALOG = (
    ("陪伴互动", "喂食 / 逗一逗 / 摸摸", "给团子投喂、玩耍和抚摸，涨饱食度与羁绊"),
    ("陪伴互动", "聊天与人格模式", "和团子说话，切换 17 种人格面具聊天模式"),
    ("陪伴互动", "便当菜单", "用小鱼干、糯米团等库存做便当"),
    ("陪伴互动", "桌边小纸条", "看看团子趁你不在时写的小纸条"),
    ("陪伴互动", "待办提醒", "让团子替你记住待办事项"),
    ("皮肤与人格", "175 款皮肤图鉴", "查看全部皮肤、稀有度、色卡与获得理由"),
    ("皮肤与人格", "自制皮肤导入", "选一张图片当团子的新皮肤"),
    ("皮肤与人格", "面具本色浓淡", "柔和 / 标准 / 鲜亮三档，主猫与伙伴同步生效"),
    ("里世界与伙伴", "里世界人格大厅", "五场景里的人格、关系网与作息"),
    ("里世界与伙伴", "召唤面具伙伴", "把人格面具召唤到桌面作伴，换肤永久保留"),
    ("里世界与伙伴", "团子今天的状态", "外部天气 × 心情，以及伙伴的专属反应"),
    ("里世界与伙伴", "小窝缩略图", "把伙伴的小窝画成一张迷你地图"),
    ("记录与回忆", "心情日记", "翻看每天的心情记录与周报"),
    ("记录与回忆", "团子的记忆 / 日记", "回声长期记忆与团子的内心日记"),
    ("记录与回忆", "羁绊档案", "羁绊等级、日记、回忆与成就"),
    ("记录与回忆", "我们的故事", "陪伴历程自动写成的章节"),
    ("记录与回忆", "今日团子手账", "当天互动汇总，月底生成明信片"),
    ("记录与回忆", "月底明信片", "把陪伴了一个月的日子印成一张卡片"),
    ("创作与分享", "创作工坊", "自己捏人格卡、调色皮肤、编小剧场并导出分享码"),
    ("创作与分享", "导入工坊分享码", "粘贴 TZ2:P:/S:/K: 分享码入库"),
    ("创作与分享", "导出表情包", "把团子的表情导出成图片"),
    ("创作与分享", "月度陪伴报告", "生成这个月的陪伴统计"),
    ("创作与分享", "串门暗号房间", "和别的团子进同一暗号房间串门、玩小游戏"),
    ("系统与数据", "系统模式", "儿童 / 青年 / 心理疾病 / 老年模式真裁剪"),
    ("系统与数据", "隐蔽开发者模式", "设置底部 build 连点 5 次，解锁全部功能"),
    ("系统与数据", "检查更新", "从 GitHub 检查并一键更新"),
    ("系统与数据", "存档导出 / 导入", "导出 .tzsave 带到另一台电脑继续养"),
    ("系统与数据", "导出诊断信息", "打包版本、模式、数量、完整性与最近异常"),
    ("系统与数据", "功能总览", "这一页，搜索并直达所有功能入口"),
    ("皮肤与人格", "气象皮肤", "按窗外天气与昼夜自动微调毛色，可开关"),
    ("皮肤与人格", "分区染色", "身体/耳朵/尾巴/配饰/面具分别调色并导出分享码"),
    ("皮肤与人格", "材质手感", "绒/瓷/果冻/玻璃/金属，抚摸台词与光泽各不同"),
    ("皮肤与人格", "衣橱随机搭配", "收集里程碑解锁，随机抽取已点亮皮肤"),
    ("里世界与伙伴", "伙伴关系图", "把人格之间的投缘与拌嘴画成一张关系网"),
    ("里世界与伙伴", "桌边值班表", "按人设给伙伴派报时、天气、喝水等小职责"),
    ("里世界与伙伴", "派伙伴出差", "伙伴出门串门，带回纪念品并涨关系值"),
    ("里世界与伙伴", "伙伴合影", "把在场伙伴排成合影，附专属称呼"),
    ("陪伴互动", "今日节气彩蛋", "二十四节气应季道具、台词与手账印章"),
    ("陪伴互动", "团子收音机", "雨声、壁炉、咖啡馆等程序化环境音，随天气心情选曲"),
    ("陪伴互动", "手势暗号", "在团子身上画圈、画心、双击额头触发小动作"),
    ("里世界与伙伴", "伙伴时段排班与交接", "早/午/夜三班轮值，换班在手账留交接便签"),
    ("里世界与伙伴", "心情传染", "伙伴之间互相安抚，心理疾病模式只留安抚"),
    ("记录与回忆", "小剧场四格漫画", "把伙伴互聊自动排成四格 PNG 导出"),
    ("记录与回忆", "陪伴周报", "最近七天的心情、互动与手账周报卡片"),
    ("记录与回忆", "离屏梦境", "锁屏与休眠期间团子做的梦，醒来记进手账"),
    ("记录与回忆", "领养证书", "陪伴天数、投喂抚摸次数与里程碑汇成证书 PNG"),
    ("皮肤与人格", "HSL 染色工坊", "自由调色并生成 TZ2:S: 分享码，一键导入复现"),
    ("系统与数据", "低刺激模式", "关粒子、闪烁与弹窗，降帧率，安静陪伴"),
    ("里世界与伙伴", "原版六伙伴（Win 同款）", "小绿/大虎/小耄/小雪/小橘/小紫，独立窗口与独立存档"),
    ("里世界与伙伴", "🐑 绵绵羊", "macOS 独立小绵羊伙伴，手机同步与好友串门（仅 macOS）"),
)


def feature_catalog_filter(query=""):
    q = str(query or "").strip().lower()
    if not q:
        return list(FEATURE_CATALOG)
    return [e for e in FEATURE_CATALOG
            if q in (" ".join(e)).lower()]


def feature_catalog_checks():
    assert len(FEATURE_CATALOG) >= 25
    assert len({e[1] for e in FEATURE_CATALOG}) == len(FEATURE_CATALOG), "名称须唯一"
    assert {"陪伴互动", "皮肤与人格", "里世界与伙伴",
            "记录与回忆", "创作与分享", "系统与数据"} == {e[0] for e in FEATURE_CATALOG}
    assert len(feature_catalog_filter("存档")) >= 1
    assert len(feature_catalog_filter("不存在的关键词xyz")) == 0
    assert feature_catalog_filter() == list(FEATURE_CATALOG)
    return True


# =====================================================================
#  v2.8.11：皮肤四项（气象 / 分区染色 / 材质手感 / 里程碑实体化）
#           + 伙伴四项（关系网 / 值班职责 / 出差旅行 / 合影与称呼）
#  纯逻辑层：不碰平台 API，两端共用。
# =====================================================================

# ---------- 皮肤 1：气象皮肤（外部天气 × 时段 → 毛色倍率） ----------
WEATHER_SKIN_RULES = {
    "晴":     (1.06, 1.02, 0.94, "晴昼暖阳"),
    "多云":   (1.01, 1.01, 1.00, "多云柔光"),
    "阴":     (0.96, 0.98, 1.02, "阴天薄雾"),
    "雾":     (1.02, 1.02, 1.04, "雾里朦胧"),
    "小雨":   (0.92, 0.99, 1.09, "雨天微蓝"),
    "中雨":   (0.90, 0.98, 1.10, "雨中静色"),
    "大雨":   (0.88, 0.97, 1.12, "骤雨深蓝"),
    "阵雨":   (0.93, 0.99, 1.08, "阵雨清凉"),
    "雷阵雨": (0.89, 0.92, 1.10, "雷鸣电光"),
    "小雪":   (1.05, 1.07, 1.12, "初雪泛白"),
    "中雪":   (1.06, 1.08, 1.14, "雪日银装"),
    "大雪":   (1.08, 1.10, 1.16, "大雪素白"),
    "大风":   (0.98, 1.00, 1.06, "风起清冷"),
}


def weather_skin_mult(weather_desc, night=False):
    """天气描述 + 是否夜晚 → (rm, gm, bm, 气象皮肤名)；室内无天气时不改变毛色。"""
    key = str(weather_desc or "").strip()
    rule = WEATHER_SKIN_RULES.get(key)
    if rule is None:
        for k, v in WEATHER_SKIN_RULES.items():
            if k in key:
                rule = v
                break
    if rule is None:
        if night:
            return (0.86, 0.89, 1.03, "夜色静蓝")
        return (1.0, 1.0, 1.0, "室内恒温")
    rm, gm, bm, label = rule
    if night:
        rm, gm, bm = rm * 0.88, gm * 0.90, bm * 1.03
        label = "夜·" + label
    return (round(rm, 3), round(gm, 3), round(bm, 3), label)


def weather_skin_checks():
    assert weather_skin_mult("")[:3] == (1.0, 1.0, 1.0)
    assert weather_skin_mult("小雨")[2] > 1.0
    assert weather_skin_mult("大雪")[0] > 1.0
    _n = weather_skin_mult("晴", True)
    assert "夜" in _n[3] and _n[0] < weather_skin_mult("晴")[0]
    assert len(WEATHER_SKIN_RULES) >= 10
    return True


# ---------- 皮肤 2：分区染色（身体 / 耳朵 / 尾巴 / 配饰 / 面具） ----------
SKIN_ZONES = ("body", "ears", "tail", "accessory", "mask")
SKIN_ZONE_LABELS = {
    "body": "身体", "ears": "耳朵", "tail": "尾巴",
    "accessory": "配饰", "mask": "面具",
}
_V2_ZONE_PREFIX = "TZ2:Z:"


def _zone_clamp(v):
    try:
        return round(max(0.1, min(2.0, float(v))), 3)
    except Exception:
        return 1.0


def skin_zone_preset(name, zones=None):
    """构造分区染色预设：zones = {zone: (r,g,b)}，缺省 1.0。"""
    z = {}
    for key in SKIN_ZONES:
        rgb = (zones or {}).get(key, (1.0, 1.0, 1.0))
        if not isinstance(rgb, (list, tuple)) or len(rgb) < 3:
            rgb = (1.0, 1.0, 1.0)
        z[key] = [_zone_clamp(rgb[0]), _zone_clamp(rgb[1]), _zone_clamp(rgb[2])]
    return {"name": str(name or "分区新皮").strip()[:16] or "分区新皮", "z": z}


def skin_zone_mult(pre, zone="body"):
    p = pre if isinstance(pre, dict) else {}
    z = p.get("z") if isinstance(p.get("z"), dict) else {}
    rgb = z.get(zone, (1.0, 1.0, 1.0))
    if not isinstance(rgb, (list, tuple)) or len(rgb) < 3:
        rgb = (1.0, 1.0, 1.0)
    return tuple(_zone_clamp(v) for v in rgb[:3])


def skin_zone_share_code(pre):
    import json as _j
    p = pre if isinstance(pre, dict) and isinstance(pre.get("z"), dict) else None
    if p is None:
        raise ValueError("分区预设非法")
    clean = skin_zone_preset(p.get("name"), p["z"])
    raw = _j.dumps(clean, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _V2_ZONE_PREFIX + _v2_b64.urlsafe_b64encode(raw).decode("ascii")


def skin_zone_import_code(code):
    import json as _j
    s = str(code or "").strip()
    if not s.startswith(_V2_ZONE_PREFIX):
        raise ValueError("不是分区染色分享码")
    try:
        obj = _j.loads(_v2_b64.urlsafe_b64decode(
            s[len(_V2_ZONE_PREFIX):].encode("ascii")).decode("utf-8"))
    except Exception:
        raise ValueError("分享码损坏")
    if not isinstance(obj, dict) or not isinstance(obj.get("z"), dict):
        raise ValueError("分享码内容非法")
    return skin_zone_preset(obj.get("name"), obj["z"])


SKIN_ZONE_TEMPLATES = (
    ("三花拼色", {"ears": (1.45, 0.72, 0.55), "tail": (1.35, 0.80, 0.60),
                  "accessory": (0.72, 0.76, 0.85)}),
    ("雪顶渐层", {"ears": (1.25, 1.28, 1.32), "tail": (1.18, 1.20, 1.26),
                  "body": (0.94, 0.98, 1.06)}),
    ("围巾撞色", {"accessory": (1.55, 0.62, 0.68), "mask": (1.06, 1.04, 0.98)}),
    ("面具反差", {"mask": (0.68, 0.86, 1.38), "ears": (1.24, 1.08, 0.76)}),
)


def skin_zone_masks(img):
    """按猫图 alpha 包围盒生成 5 个分区蒙版（L 模式，透明区恒为 0）。"""
    alpha = img.convert("RGBA").split()[3]
    box = alpha.getbbox()
    if not box:
        blank = Image.new("L", img.size, 0)
        return {k: blank.copy() for k in SKIN_ZONES}
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)
    full = Image.new("L", img.size, 0)
    ImageDraw.Draw(full).rectangle(box, fill=255)
    masks = {"body": full}
    ears = Image.new("L", img.size, 0)
    ImageDraw.Draw(ears).rectangle(
        (x0, y0, x1, y0 + int(h * 0.30)), fill=255)
    masks["ears"] = ears
    tail = Image.new("L", img.size, 0)
    ImageDraw.Draw(tail).rectangle(
        (x0 + int(w * 0.68), y0 + int(h * 0.32), x1, y1), fill=255)
    masks["tail"] = tail
    acc = Image.new("L", img.size, 0)
    ImageDraw.Draw(acc).rectangle(
        (x0 + int(w * 0.22), y0 + int(h * 0.76),
         x0 + int(w * 0.78), y1), fill=255)
    masks["accessory"] = acc
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse(
        (x0 + int(w * 0.30), y0 + int(h * 0.24),
         x0 + int(w * 0.70), y0 + int(h * 0.56)), fill=255)
    masks["mask"] = mask
    for k, m in masks.items():
        # 与 alpha 求交，保证透明像素不被染色
        from PIL import ImageChops
        masks[k] = ImageChops.multiply(m, alpha)
    return masks


def custom_skin_save_zoned(data_dir, name, zone_pre, base_img=None):
    """按分区倍率染底图并存为自制皮肤 PNG，返回 (ok, 名字或错误)。"""
    try:
        if base_img is None:
            return (False, "缺底图，请从平台层传入猫图")
        src = base_img.convert("RGBA")
        r, g, b, a = src.split()
        masks = skin_zone_masks(src)
        cur = src
        for zone in SKIN_ZONES:
            rm, gm, bm = skin_zone_mult(zone_pre, zone)
            if rm == 1.0 and gm == 1.0 and bm == 1.0:
                continue
            rlut = [min(255, int(v * rm)) for v in range(256)]
            glut = [min(255, int(v * gm)) for v in range(256)]
            blut = [min(255, int(v * bm)) for v in range(256)]
            dyed = Image.merge("RGBA", (r.point(rlut), g.point(glut), b.point(blut), a))
            cur = Image.composite(dyed, cur, masks[zone])
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            cur.save(tmp, "PNG")
            ok, final = import_custom_skin(tmp, data_dir, name)
            return (ok, final)
        finally:
            try:
                os.remove(tmp)
            except Exception:
                pass
    except Exception as e:
        return (False, "分区染色保存失败：%s" % e)


def skin_zone_checks():
    pre = skin_zone_preset("三花", {"ears": (1.4, 0.7, 0.6)})
    assert skin_zone_mult(pre, "ears") == (1.4, 0.7, 0.6)
    assert skin_zone_mult(pre, "body") == (1.0, 1.0, 1.0)
    code = skin_zone_share_code(pre)
    assert code.startswith(_V2_ZONE_PREFIX)
    back = skin_zone_import_code(code)
    assert back["name"] == "三花" and back["z"]["ears"] == [1.4, 0.7, 0.6]
    assert len(SKIN_ZONE_TEMPLATES) >= 4 and len(SKIN_ZONES) == 5
    return True


# ---------- 皮肤 3：材质手感（绒 / 瓷 / 果冻 / 玻璃 / 金属） ----------
SKIN_MATERIALS = {
    "velvet": {
        "label": "绒", "gloss": 0.0, "border": "#C9A06A",
        "touch": ("摸起来软软的，像把云朵揉成一团～",
                  "绒毛蹭到手心，暖暖的。", "呼噜声都变得毛茸茸了。")},
    "porcelain": {
        "label": "瓷", "gloss": 0.35, "border": "#7AA9D6",
        "touch": ("叮～光滑得像刚出窑的小瓷猫。",
                  "轻轻一摸，凉丝丝的釉面。", "别太用力呀，会磕出小缺角的。")},
    "jelly": {
        "label": "果冻", "gloss": 0.45, "border": "#E487A8",
        "touch": ("咣啾～弹了一下，软乎乎回弹！",
                  "手指陷进去又慢慢弹回来啦。", "甜甜的，晃起来还会抖三抖～")},
    "glass": {
        "label": "玻璃", "gloss": 0.65, "border": "#8CC6D9",
        "touch": ("透亮透亮的，光从耳朵尖漏过去了。",
                  "叮铃～清脆得像碰了小玻璃杯。", "阳光下有一小片亮晶晶的反光。")},
    "metal": {
        "label": "金属", "gloss": 0.55, "border": "#B7A56A",
        "touch": ("凉凉的，摸上去有一点沉甸甸。",
                  "当～像敲了下小小铃铛。", "反光顺着尾巴滑了一圈。")},
}
SKIN_MATERIAL_ORDER = ("velvet", "porcelain", "jelly", "glass", "metal")


def skin_material(name, custom_tag=""):
    """按皮肤名稳定选材质；自制皮肤可用 custom_tag 显式指定。"""
    tag = str(custom_tag or "").strip().lower()
    if tag in SKIN_MATERIALS:
        return tag
    for k, v in SKIN_MATERIALS.items():
        if v["label"] in str(custom_tag or ""):
            return k
    return _stable_pick(str(name or "团子"), list(SKIN_MATERIAL_ORDER))


def material_touch_line(material, rng=None):
    import random as _rnd
    m = SKIN_MATERIALS.get(material) or SKIN_MATERIALS["velvet"]
    return (rng or _rnd).choice(m["touch"])


def material_bubble_border(material):
    return (SKIN_MATERIALS.get(material) or SKIN_MATERIALS["velvet"])["border"]


def material_gloss_image(img, material, strength=1.0):
    """给高光材质叠一层顶缘柔光（低光泽材质原样返回）。

    v2.8.12：原来在脸部偏上叠的白色椭圆，在深色/黑色皮肤上会显成
    一团明显的灰白圆斑（用户说的「脸上的白点」）。改为只沿头顶/
    耳朵上缘铺一条很淡的渐变光泽，不落在脸部中央。
    """
    m = SKIN_MATERIALS.get(material) or SKIN_MATERIALS["velvet"]
    gloss = float(m["gloss"]) * float(strength)
    if gloss <= 0.01:
        return img
    try:
        out = img.convert("RGBA")
        alpha = out.split()[3]
        box = alpha.getbbox()
        if not box:
            return out
        x0, y0, x1, y1 = box
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        hl = Image.new("RGBA", out.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(hl)
        for i in range(12):
            t = i / 12.0
            yy = y0 + int(h * (0.01 + 0.14 * t))
            d.line([(x0, yy), (x1, yy)],
                   fill=(255, 255, 255, int(30 * gloss * (1 - t))),
                   width=max(1, int(h * 0.025)))
        hl = hl.filter(ImageFilter.GaussianBlur(max(2, int(h * 0.018))))
        from PIL import ImageChops
        hl.putalpha(ImageChops.multiply(hl.split()[3], alpha))
        return Image.alpha_composite(out, hl)
    except Exception:
        return img


def skin_material_checks():
    assert len(SKIN_MATERIALS) == 5
    assert skin_material("随便", "果冻") == "jelly"
    assert skin_material("随便", "metal") == "metal"
    assert skin_material("原色") == skin_material("原色")
    assert material_bubble_border("glass").startswith("#")
    assert material_touch_line("jelly") in SKIN_MATERIALS["jelly"]["touch"]
    im = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((10, 10, 70, 70), fill=(180, 120, 80, 255))
    assert material_gloss_image(im, "velvet") is im
    assert material_gloss_image(im, "glass") is not im
    return True


# ---------- 皮肤 4：收集里程碑实体化（相框 / 随机搭配） ----------
MILESTONE_PERKS = (
    {"at": 10, "key": "crest", "label": "初识徽章",
     "desc": "图鉴页眉挂上初识徽章"},
    {"at": 25, "key": "frame", "label": "收藏家相框",
     "desc": "图鉴卡片换上双线相框"},
    {"at": 50, "key": "random", "label": "衣橱随机搭配",
     "desc": "可一键随机抽一套已点亮皮肤"},
    {"at": 100, "key": "triple", "label": "衣橱三选一",
     "desc": "随机搭配一次抽三套挑一套"},
    {"at": 128, "key": "gold", "label": "全图鉴金框",
     "desc": "图鉴卡片镀金描边与专属印章"},
)


def milestone_perks(unlocked=0):
    u = int(unlocked or 0)
    return [dict(p, reached=u >= int(p["at"])) for p in MILESTONE_PERKS]


def milestone_frame_style(unlocked=0):
    u = int(unlocked or 0)
    if u >= 128:
        return {"name": "全图鉴金框", "border": "#D4A227", "width": 3,
                "badge": "✦ 全图鉴"}
    if u >= 25:
        return {"name": "收藏家相框", "border": "#9A7B4F", "width": 2,
                "badge": "★ 收藏家"}
    if u >= 10:
        return {"name": "初识徽章", "border": "#C9A06A", "width": 1,
                "badge": "· 初识"}
    return {"name": "素框", "border": "#D8C9AF", "width": 1, "badge": ""}


def wardrobe_random_pick(skin_names, unlocked=0, rng=None, count=1):
    """从已点亮皮肤里随机抽 count 套；未达 50 款里程碑只允许 1 套。"""
    import random as _rnd
    names = [str(n) for n in (skin_names or []) if str(n or "").strip()]
    if not names:
        return []
    if int(unlocked or 0) < 50:
        count = 1
    else:
        count = max(1, min(3, int(count or 1)))
    r = rng or _rnd
    if count >= len(names):
        return list(names)
    return r.sample(names, count)


def milestone_perks_checks():
    p10 = milestone_perks(10)
    assert p10[0]["reached"] and not p10[1]["reached"]
    assert milestone_frame_style(128)["border"] == "#D4A227"
    assert len(wardrobe_random_pick(["a", "b", "c"], 10, count=3)) == 1
    assert len(wardrobe_random_pick(["a", "b", "c"], 100, count=3)) == 3
    assert len(MILESTONE_PERKS) == 5
    return True


# ---------- 伙伴 9：关系网可视化（主实现见文件末尾 v2.8.13 段） ----------
def relation_graph_text(graph):
    g = graph or {}
    lines = ["「伙伴关系网」· %d 位在场，%d 条关系" %
             (len(g.get("nodes") or []), len(g.get("edges") or []))]
    names = {n.get("id", n.get("mode")): n.get("name", n.get("mode", ""))
             for n in (g.get("nodes") or [])}
    for e in (g.get("edges") or [])[:16]:
        na = names.get(e["a"], e["a"])
        nb = names.get(e["b"], e["b"])
        lines.append("· %s ↔ %s：%s（%s）" %
                     (na, nb, e["label"], "+" if e["value"] > 0 else "") + str(e["value"]))
    if not g.get("edges"):
        lines.append("大家还只是点头之交，多让它们一起聊聊天吧～")
    return "\n".join(lines)


def relation_graph_checks():
    g = relation_graph(MODE_SKIN_UI_ORDER, ow_initial_bonds())
    assert len(g["nodes"]) == len(MODE_SKIN_UI_ORDER)
    assert any(e["value"] < 0 for e in g["edges"])
    txt = relation_graph_text(g)
    assert "关系网" in txt and "拌嘴" in txt
    img = draw_relation_graph({"nodes": g["nodes"][:3], "edges": g["edges"][:1]})
    assert img.width >= 320 and img.height > 100
    return True


# ---------- 伙伴 10：桌边小职责（值班表） ----------
PARTNER_DUTIES = {
    "time": {
        "label": "报时", "modes": ("power", "study", "code"),
        "lines": ("现在是 %d 点啦，别忘了伸个懒腰～",
                  "整点播报：%d 点，记得喝水哦。")},
    "weather": {
        "label": "天气播报", "modes": ("weather", "nostalgia", "social"),
        "lines": ("外面%s，出门记得看一眼天空～",
                  "今天外面%s，我把窗边的风替你记下了。")},
    "water": {
        "label": "提醒喝水", "modes": ("kitchen", "counsel", "sleep"),
        "lines": ("杯子空了哦，喝一口再忙嘛～",
                  "水要温水，别又忘记啦。")},
    "night": {
        "label": "守夜", "modes": ("sleep", "power", "nostalgia"),
        "lines": ("夜深了，我替你守着桌角，放心睡～",
                  "灯我调暗了一点，晚安。")},
    "bento": {
        "label": "便当管理", "modes": ("kitchen", "social", "study"),
        "lines": ("便当盒我收好啦，下一顿还给你留着～",
                  "小鱼干库存我数过了，够吃好几顿！")},
    "mood": {
        "label": "心情看护", "modes": ("counsel", "rant", "writing"),
        "lines": ("今天辛苦了，把不开心都交给我吧～",
                  "要不要先歇三分钟，我陪你发会儿呆。")},
}


def partner_duty_assign(modes, rng=None):
    """按人设给在场伙伴各派一项职责，尽量不重复。"""
    import random as _rnd
    r = rng or _rnd
    valid = [m for m in (modes or []) if m in MODE_SKIN_UI_ORDER]
    used = set()
    out = {}
    for m in valid:
        fit = [k for k, v in PARTNER_DUTIES.items()
               if m in v["modes"] and k not in used]
        if not fit:
            fit = [k for k in PARTNER_DUTIES if k not in used] or list(PARTNER_DUTIES)
        k = r.choice(fit)
        out[m] = k
        used.add(k)
    return out


def partner_duty_roster(assigned):
    lines = ["「桌边值班表」"]
    for m, k in (assigned or {}).items():
        info = PARTNER_DUTIES.get(k)
        if info:
            lines.append("· %s → %s" % (partner_mask_name(m), info["label"]))
    if len(lines) == 1:
        lines.append("还没有伙伴值班，先召唤几只吧～")
    return "\n".join(lines)


def partner_duty_due(assigned, hour=None, weather="", mood="", rng=None):
    """按当前时段/天气/心情返回该说话的值班伙伴台词。"""
    import random as _rnd
    r = rng or _rnd
    try:
        hr = int(datetime.datetime.fromtimestamp(time.time()).hour
                 if hour is None else hour)
    except Exception:
        hr = 12
    due = []
    for m, k in (assigned or {}).items():
        info = PARTNER_DUTIES.get(k)
        if not info:
            continue
        hit = False
        if k == "time" and hr in (9, 12, 18, 21):
            hit = True
        elif k == "weather" and weather:
            hit = True
        elif k == "water" and hr in (10, 15, 20):
            hit = True
        elif k == "night" and (hr >= 22 or hr < 6):
            hit = True
        elif k == "bento" and hr in (11, 17):
            hit = True
        elif k == "mood" and mood in ("委屈", "饿慌", "难过"):
            hit = True
        if hit:
            tpl = r.choice(info["lines"])
            if "%s" in tpl:
                line = tpl % (weather or "天气多变")
            elif "%d" in tpl:
                line = tpl % hr
            else:
                line = tpl
            due.append({"mode": m, "name": partner_mask_name(m),
                        "duty": info["label"], "line": line})
    return due


def partner_duty_checks():
    a = partner_duty_assign(list(MODE_SKIN_UI_ORDER))
    assert len(a) == len(MODE_SKIN_UI_ORDER)
    assert "桌边值班表" in partner_duty_roster(a)
    d = partner_duty_due({"weather": "weather"}, hour=14, weather="小雨")
    assert len(d) == 1 and "小雨" in d[0]["line"]
    d2 = partner_duty_due({"power": "time"}, hour=21)
    assert len(d2) == 1 and "21" in d2[0]["line"]
    return True


# ---------- 伙伴 11：出差 / 串门旅行 ----------
TRIP_DESTINATIONS = (
    "窗台花市", "楼下面包店", "隔壁阳台", "书架第二层",
    "街角邮筒", "雨后的小花园", "便利店的暖光柜台",
)
TRIP_SOUVENIRS = ("一枚亮晶晶的扣子", "花瓣书签", "小鱼干碎屑",
                  "拍立得小照片", "一张手写小纸条", "一粒玻璃弹珠")


def partner_trip_start(mode, now=None, rng=None, duration=180):
    """派某只面具伙伴出门，返回 trip dict（默认 3 分钟后回来）。"""
    import random as _rnd
    r = rng or _rnd
    t = float(time.time() if now is None else now)
    return {
        "mode": str(mode),
        "name": partner_mask_name(mode),
        "dest": r.choice(TRIP_DESTINATIONS),
        "souvenir": r.choice(TRIP_SOUVENIRS),
        "start": t,
        "end": t + max(30, int(duration)),
    }


def partner_trip_status(trips, now=None):
    """返回 (还在外面, 已到期列表)。"""
    t = float(time.time() if now is None else now)
    away, ready = [], []
    for k, v in (trips or {}).items():
        if not isinstance(v, dict):
            continue
        try:
            end = float(v.get("end", 0))
        except Exception:
            end = 0
        (ready if end <= t else away).append(dict(v, mode=v.get("mode", k)))
    return away, ready


def partner_trip_finish(trips, now=None, bonds=None, rng=None):
    """处理到期归来，返回 (剩余 trips, 事件列表)；事件含台词、纪念品与好感变化。"""
    import random as _rnd
    r = rng or _rnd
    trips = dict(trips or {})
    away, ready = partner_trip_status(trips, now=now)
    events = []
    for v in ready:
        mode = v.get("mode")
        name = v.get("name") or partner_mask_name(mode)
        delta = r.choice((3, 5, 8))
        events.append({
            "mode": mode,
            "name": name,
            "text": "%s从「%s」回来了，带回%s，关系 +%d～" %
                    (name, v.get("dest", "外面"), v.get("souvenir", "小礼物"), delta),
            "souvenir": v.get("souvenir", ""),
            "bond_delta": delta,
        })
        if bonds is not None and mode in MODE_SKIN_UI_ORDER:
            others = [m for m in MODE_SKIN_UI_ORDER if m != mode]
            if others:
                bonds = ow_bond_adjust(bonds, mode, r.choice(others), delta)
        trips.pop(mode, None)
        trips.pop(name, None)
    return trips, events


def partner_trip_checks():
    t0 = 1000.0
    a = partner_trip_start("weather", now=t0, duration=120)
    trips = {a["mode"]: a}
    away, ready = partner_trip_status(trips, now=t0 + 10)
    assert len(away) == 1 and not ready
    left, ev = partner_trip_finish(trips, now=t0 + 200, bonds=ow_initial_bonds())
    assert not left and len(ev) == 1
    assert "回来了" in ev[0]["text"] and ev[0]["bond_delta"] > 0
    assert len(TRIP_DESTINATIONS) >= 5 and len(TRIP_SOUVENIRS) >= 5
    return True


# ---------- 伙伴 12：合影与专属称呼 ----------
ADDRESS_BY_TIER = (
    "喂，你", "主人", "我的搭子", "最亲的人",
)


def partner_form_of_address(mode, bond=0):
    """按羁绊等级给每只面具伙伴一个专属称呼。"""
    tier = bond_level(bond)["level"] if isinstance(bond_level(bond), dict) else 0
    tier = max(0, min(len(ADDRESS_BY_TIER) - 1, int(tier)))
    base = ADDRESS_BY_TIER[tier]
    suffix = {
        "sleep": "（晚安搭子）", "weather": "（看天的人）",
        "kitchen": "（投喂官）", "code": "（debug 搭档）",
        "rant": "（树洞）", "nostalgia": "（旧时光）",
    }.get(mode, "")
    return base + suffix


def partner_address_line(mode, bond, text):
    return "%s：%s" % (partner_form_of_address(mode, bond), str(text))


def partner_photo_caption(modes, title="伙伴合影", days_together=1):
    names = [partner_mask_name(m) for m in (modes or [])
             if m in MODE_SKIN_UI_ORDER]
    if not names:
        return "「%s」· 桌边还空着，先召唤几只伙伴吧～" % title
    return "「%s」· %s 和团子在一起的第 %d 天" % (
        title, "、".join(names[:8]), max(1, int(days_together or 1)))


def draw_partner_group_photo(modes, cat_img=None, bonds=None, width=720,
                             title="伙伴合影", days_together=1):
    """把在场伙伴与主猫排成一张合影 PNG（含称呼与标题）。"""
    return _draw_group_photo_impl(modes, cat_img=cat_img, bonds=bonds,
                                  width=width, title=title,
                                  days_together=days_together)


def _draw_group_photo_impl(modes, cat_img=None, bonds=None, width=720,
                           title="伙伴合影", days_together=1):
    ms = [m for m in (modes or []) if m in MODE_SKIN_UI_ORDER][:10]
    w = max(420, int(width))
    h = 300
    img = Image.new("RGB", (w, h), "#FFF8EC")
    d = ImageDraw.Draw(img)
    f_title = load_font(15, bold=True)
    f_name = load_font(11)
    f_small = load_font(10)
    d.rectangle((10, 10, w - 10, h - 10), outline="#D0A96A", width=2)
    d.text((22, 18), "「%s」· 相伴第 %d 天" % (title, max(1, int(days_together or 1))),
           fill="#5A4632", font=f_title)
    # 主猫居中偏右，伙伴环绕
    if cat_img is not None:
        try:
            thumb = cat_img.convert("RGBA").resize((88, 88), Image.LANCZOS)
            img.paste(thumb, (w // 2 - 44, 92), thumb)
        except Exception:
            pass
    d.ellipse((w // 2 - 46, 90, w // 2 + 46, 182),
              outline="#C9A06A", width=2)
    n = len(ms)
    for i, m in enumerate(ms):
        ang = -math.pi / 2 + 2 * math.pi * i / max(1, n)
        x = w / 2 + (w * 0.34) * math.cos(ang)
        y = 148 + 78 * math.sin(ang)
        name = partner_mask_name(m)
        addr = partner_form_of_address(m, 0 if not bonds else
                                       max(0, sum(v for k, v in bonds.items()
                                                  if m in k.split("|"))))
        d.ellipse((x - 26, y - 26, x + 26, y + 26),
                  fill="#F5E4C8", outline="#9A7B4F", width=2)
        _nw = text_width(d, name[:4], f_name)
        d.text((x - _nw / 2, y - 8), name[:4], fill="#4A3725", font=f_name)
        _aw = text_width(d, addr[:8], f_small)
        d.text((x - _aw / 2, y + 30), addr[:8], fill="#9A7B4F", font=f_small)
    d.text((22, h - 34), "—— 团子与面具伙伴们留影", fill="#9A7B4F", font=f_small)
    return img


def partner_photo_checks():
    a = partner_form_of_address("weather", 0)
    b = partner_form_of_address("weather", 100)
    assert a != b and "看天的人" in partner_form_of_address("weather", 10)
    assert partner_address_line("weather", 10, "你好").startswith("主人")
    assert "团子" in partner_photo_caption(["weather", "sleep"], days_together=5)
    img = _draw_group_photo_impl(["weather", "sleep"], width=520, days_together=5)
    assert img.width == 520 and img.height == 300
    return True


def v2811_checks():
    assert weather_skin_checks()
    assert skin_zone_checks() and skin_material_checks()
    assert milestone_perks_checks()
    assert relation_graph_checks() and partner_duty_checks()
    assert partner_trip_checks() and partner_photo_checks()
    return True


# ---------- v2.8.12：材质高光不得在脸上形成白点（防回归） ----------
def face_gloss_checks():
    """黑底上叠各高光材质，脸部中央不得出现明显亮斑。"""
    from PIL import Image
    base = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(base).ellipse((38, 27, 168, 175), fill=(0, 0, 0, 255))
    p = base.load()
    for key in ("porcelain", "jelly", "glass", "metal"):
        out = material_gloss_image(base, key)
        q = out.load()
        diffs = [sum(q[x, y][:3]) - sum(p[x, y][:3])
                 for y in range(60, 130) for x in range(60, 140)]
        assert max(diffs) <= 12, (key, "face glare returned")
        assert sum(diffs) / len(diffs) <= 3.0, (key, "face too bright")
    assert material_gloss_image(base, "velvet") is base
    return True


# =====================================================================
#  v2.8.13：节气 / 收音机 / 排班交接 / 四格漫画 / 周报 / 手势 /
#           HSL 染色分享码 / 离屏梦境 / 心情传染 / 低刺激 / 领养证书
# =====================================================================

V2813_STATE_DEFAULTS = {
    "solar_term_enabled": True,
    "radio_enabled": False,
    "radio_track": "auto",
    "partner_shifts": {},
    "low_stim_mode": False,
    "last_shift_key": "",
    "last_solar_term": "",
    "offline_dream_count": 0,
}

# ---------- 1：二十四节气彩蛋（道具 + 台词 + 手账印章） ----------
SOLAR_TERMS = (
    ("小寒", 1, 5, "暖手炉", "小寒了，把爪子揣好，我替你捂着桌面～", "#8FA8C8"),
    ("大寒", 1, 20, "热可可", "大寒最冷的时候，记得给自己倒杯热的呀。", "#7D97BD"),
    ("立春", 2, 4, "嫩芽", "立春啦，窗台上好像冒出一点新绿呢～", "#8CC48D"),
    ("雨水", 2, 19, "小雨伞", "雨水节气，出门带伞，别让毛毛雨淋湿。", "#96B9D6"),
    ("惊蛰", 3, 5, "小铃铛", "惊蛰一到，连桌角的小虫都醒啦，我听见了！", "#B8C77C"),
    ("春分", 3, 20, "纸风筝", "春分昼夜一样长，今天适合把窗子打开透气。", "#9BCB8E"),
    ("清明", 4, 4, "青团", "清明有青团的香味，慢慢来，不着急。", "#8CBF9E"),
    ("谷雨", 4, 20, "小水壶", "谷雨落下来，盆里的叶子喝饱了～", "#8FB8C9"),
    ("立夏", 5, 5, "蒲扇", "立夏了，风开始带一点暖，我替你扇一下。", "#E8BA6B"),
    ("小满", 5, 21, "麦穗", "小满刚刚好，不用太满，慢慢长就好。", "#D9BC72"),
    ("芒种", 6, 5, "小竹篮", "芒种忙而不乱，你也记得歇一会儿哦。", "#D2AF62"),
    ("夏至", 6, 21, "西瓜片", "夏至日最长，我把阴凉地方给你占好啦。", "#E69A5C"),
    ("小暑", 7, 7, "冰汽水", "小暑有点闷，来一口凉快的吧～", "#E8A35C"),
    ("大暑", 7, 22, "小凉席", "大暑最热，我趴在凉席上陪你慢慢熬。", "#E58A53"),
    ("立秋", 8, 7, "梧桐叶", "立秋了，傍晚的风终于软下来一点。", "#D2A25C"),
    ("处暑", 8, 23, "蒲扇", "处暑收暑，夜里可以少开一会儿空调啦。", "#C9B06A"),
    ("白露", 9, 7, "玻璃杯", "白露起得早，杯壁上有细细的小水珠。", "#A9BFD0"),
    ("秋分", 9, 23, "桂花枝", "秋分桂花开，整条街都是甜甜的。", "#DFB35E"),
    ("寒露", 10, 8, "毛线球", "寒露凉了，我团成一团给你当暖手宝～", "#C99A66"),
    ("霜降", 10, 23, "小围巾", "霜降记得添衣，脖子别受风呀。", "#B99A80"),
    ("立冬", 11, 7, "热汤碗", "立冬啦，今晚喝点热汤好不好？", "#B5937B"),
    ("小雪", 11, 22, "小雪花", "小雪落下的时候，桌面会安静下来。", "#A6B8D0"),
    ("大雪", 12, 7, "雪球", "大雪封窗，我今天就在你桌边守着～", "#9BB0CC"),
    ("冬至", 12, 21, "汤圆碗", "冬至要吃热乎的，汤圆我给你留了一颗～", "#8EA6C8"),
)


def solar_term_today(ts=None):
    """按本地日期近似返回 (名称, 月, 日, 道具, 台词, 印章色)。"""
    try:
        lt = time.localtime(float(time.time() if ts is None else ts))
        mo, dy = int(lt.tm_mon), int(lt.tm_mday)
    except Exception:
        mo, dy = 1, 1
    key = (mo, dy)
    for item in SOLAR_TERMS:
        if (item[1], item[2]) == key:
            return item
    # 非节气当天：返回最近已过的一个节气（便于显示「当前节气」）
    prev = SOLAR_TERMS[-1]
    for item in SOLAR_TERMS:
        if (item[1], item[2]) <= key:
            prev = item
    return prev


def solar_term_is_today(ts=None):
    try:
        lt = time.localtime(float(time.time() if ts is None else ts))
        key = (int(lt.tm_mon), int(lt.tm_mday))
    except Exception:
        return False
    return any((t[1], t[2]) == key for t in SOLAR_TERMS)


def solar_term_stamp(term=None, days_together=1):
    """手账里的节气印章文案。"""
    t = term or solar_term_today()
    return "【%s · %s】相伴第 %d 天" % (t[0], t[3], max(1, int(days_together or 1)))


def solar_term_checks():
    assert len(SOLAR_TERMS) == 24
    assert len({t[0] for t in SOLAR_TERMS}) == 24
    t = solar_term_today(ts=1704067200)  # 2024-01-01 前后
    assert len(t) == 6 and t[0] in {x[0] for x in SOLAR_TERMS}
    assert solar_term_is_today(ts=time.mktime((2024, 1, 10, 12, 0, 0, 0, 0, -1))) is False
    assert solar_term_today()[0] in solar_term_stamp()
    return True


# ---------- 2：团子收音机（程序化环境音，无需外部音频） ----------
RADIO_TRACKS = {
    "rain": {"label": "窗外小雨", "weather": ("雨", "小雨", "大雨", "阵雨"),
             "mood": (), "hours": ()},
    "fireplace": {"label": "壁炉噼啪", "weather": ("雪", "阴", "霾"),
                  "mood": ("委屈", "困困"), "hours": (18, 19, 20, 21, 22)},
    "cafe": {"label": "街角咖啡馆", "weather": ("晴", "多云"),
             "mood": ("专注", "平静"), "hours": (9, 10, 11, 14, 15, 16)},
    "leaves": {"label": "风吹树叶", "weather": ("晴", "多云", "风"),
               "mood": ("平静", "开心"), "hours": (7, 8, 9, 16, 17)},
    "waves": {"label": "远处的海", "weather": ("晴", "多云"),
              "mood": ("平静", "委屈"), "hours": ()},
    "desk": {"label": "安静书桌", "weather": (), "mood": ("专注", "困困"),
             "hours": (22, 23, 0, 1)},
}
RADIO_TRACK_ORDER = ("rain", "fireplace", "cafe", "leaves", "waves", "desk")


def radio_pick_track(weather="", mood="", hour=None):
    """按天气 × 心情 × 时段选最合适的一条环境音。"""
    try:
        hr = int(datetime.datetime.now().hour if hour is None else hour)
    except Exception:
        hr = 12
    w = str(weather or "")
    best, score = "rain", -1
    for key in RADIO_TRACK_ORDER:
        info = RADIO_TRACKS[key]
        s = 0
        if any(x in w for x in info["weather"]):
            s += 6
        if mood in info["mood"]:
            s += 3
        if hr in info["hours"]:
            s += 2
        if s > score:
            best, score = key, s
    return best if score > 0 else "desk"


def radio_status_line(track, enabled=True, weather="", mood=""):
    if not enabled:
        return "收音机关着，需要的时候再打开～"
    key = track if track in RADIO_TRACKS else radio_pick_track(weather, mood)
    if track == "auto":
        key = radio_pick_track(weather, mood)
    label = RADIO_TRACKS[key]["label"]
    return "团子收音机正在播「%s」" % label


def radio_synth_wav(track_id, path, seconds=5.0, sample_rate=11025):
    """用纯 Python 合成一段可循环的环境音 WAV；返回是否成功。"""
    import wave, struct, random as _rnd
    key = track_id if track_id in RADIO_TRACKS else radio_pick_track()
    n = max(2205, int(sample_rate * min(20.0, max(1.0, seconds))))
    r = _rnd.Random(20281213 + sum(ord(c) for c in key))
    lp = 0.0
    lp2 = 0.0
    frames = bytearray()
    for i in range(n):
        white = r.uniform(-1.0, 1.0)
        t = i / float(sample_rate)
        if key == "rain":
            lp = lp * 0.72 + white * 0.28
            val = lp * 0.55 + (white * 0.16 if r.random() < 0.012 else 0.0)
        elif key == "fireplace":
            lp = lp * 0.94 + white * 0.06
            crack = (r.uniform(-0.9, 0.9) if r.random() < 0.004 else 0.0)
            val = lp * 0.9 + crack
        elif key == "cafe":
            lp = lp * 0.85 + white * 0.15
            lp2 = lp2 * 0.995 + lp * 0.005
            hum = 0.05 * math.sin(2 * math.pi * 92 * t)
            clink = (0.22 * math.sin(2 * math.pi * 1650 * t)
                     if r.random() < 0.00025 else 0.0)
            val = lp * 0.30 + lp2 * 0.9 + hum + clink
        elif key == "leaves":
            lp = lp * 0.55 + white * 0.45
            swell = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.18 * t))
            val = lp * swell * 0.45
        elif key == "waves":
            lp = lp * 0.88 + white * 0.12
            swell = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.14 * t))
            val = lp * swell * 0.8
        else:  # desk：极轻、低刺激友好
            lp = lp * 0.97 + white * 0.03
            val = lp * 0.35
        v = max(-1.0, min(1.0, val))
        frames.extend(struct.pack("<h", int(v * 12000)))
    try:
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(bytes(frames))
        return True
    except Exception:
        return False


def radio_checks():
    assert len(RADIO_TRACKS) == 6
    assert radio_pick_track("小雨", "委屈", 21) == "rain"
    assert radio_pick_track("晴", "专注", 10) in ("cafe", "desk")
    assert "收音机" in radio_status_line("rain", True)
    assert "关着" in radio_status_line("rain", False)
    import os, tempfile
    p = os.path.join(tempfile.gettempdir(), "tuanzi_radio_check.wav")
    assert radio_synth_wav("rain", p, 1.0)
    assert os.path.getsize(p) > 2000
    try:
        os.remove(p)
    except Exception:
        pass
    return True


# ---------- 3：伙伴时段排班与交接便签 ----------
PARTNER_SHIFTS = {
    "morning": {"label": "早班", "hours": (6, 12), "icon": "☀"},
    "afternoon": {"label": "午班", "hours": (12, 18), "icon": "◐"},
    "night": {"label": "夜班", "hours": (18, 6), "icon": "☾"},
}
PARTNER_SHIFT_ORDER = ("morning", "afternoon", "night")
SHIFT_HANDOFF_LINES = (
    "交接完毕：%s去休息了，接下来由%s守着桌角～",
    "%s把桌边的小灯交给%s，一切安好。",
    "换班啦，%s记下了刚才的事，%s接着陪你。",
)


def shift_key_for_hour(hour=None):
    try:
        hr = int(datetime.datetime.now().hour if hour is None else hour)
    except Exception:
        hr = 12
    if 6 <= hr < 12:
        return "morning"
    if 12 <= hr < 18:
        return "afternoon"
    return "night"


def partner_shift_assign(modes, rng=None):
    """把在场伙伴分到早/午/夜三班，人数够时每班都有人。"""
    import random as _rnd
    r = rng or _rnd
    ms = [m for m in (modes or []) if m in MODE_SKIN_UI_ORDER]
    if not ms:
        return {}
    ms = list(ms)
    r.shuffle(ms)
    out = {}
    for i, m in enumerate(ms):
        out[m] = PARTNER_SHIFT_ORDER[i % len(PARTNER_SHIFT_ORDER)]
    return {m: out[m] for m in (modes or []) if m in out}


def partner_shift_on_duty(roster, hour=None):
    key = shift_key_for_hour(hour)
    return [m for m, k in (roster or {}).items() if k == key]


def partner_shift_roster_text(roster):
    lines = ["「伙伴值班表」· 早班 06–12 / 午班 12–18 / 夜班 18–06"]
    for k in PARTNER_SHIFT_ORDER:
        names = [partner_mask_name(m) for m, v in (roster or {}).items() if v == k]
        info = PARTNER_SHIFTS[k]
        lines.append("· %s %s：%s" % (
            info["icon"], info["label"], "、".join(names) if names else "（空缺）"))
    return "\n".join(lines)


def partner_shift_handoff(roster, prev_key, now_key, weather="", mood="", rng=None):
    """班别切换时生成交接便签文本；没有换班则返回空串。"""
    import random as _rnd
    if not prev_key or prev_key == now_key:
        return ""
    r = rng or _rnd
    prev = partner_shift_on_duty(roster, {"morning": 8, "afternoon": 14, "night": 21}[prev_key])
    cur = partner_shift_on_duty(roster, {"morning": 8, "afternoon": 14, "night": 21}[now_key])
    if not prev or not cur:
        return ""
    a, b = partner_mask_name(prev[0]), partner_mask_name(cur[0])
    tpl = r.choice(SHIFT_HANDOFF_LINES)
    line = tpl % (a, b)
    extra = ("（窗外%s）" % weather) if weather else ""
    if mood in ("委屈", "难过", "饿慌"):
        extra += "「%s今天有点需要哄，拜托啦～」" % mood
    return ("【交接便签】%s %s" % (line, extra)).strip()


def partner_shift_checks():
    ms = list(MODE_SKIN_UI_ORDER)[:6]
    roster = partner_shift_assign(ms)
    assert len(roster) == 6
    assert len(partner_shift_on_duty(roster, 8)) >= 1
    assert len(partner_shift_on_duty(roster, 14)) >= 1
    assert len(partner_shift_on_duty(roster, 21)) >= 1
    assert "早班" in partner_shift_roster_text(roster)
    assert shift_key_for_hour(8) == "morning"
    assert shift_key_for_hour(15) == "afternoon"
    assert shift_key_for_hour(23) == "night"
    note = partner_shift_handoff(roster, "morning", "afternoon", "小雨", "委屈")
    assert "交接便签" in note and "小雨" in note
    assert partner_shift_handoff(roster, "morning", "morning") == ""
    return True


# ---------- 4：小剧场四格漫画（伙伴互聊 → PNG） ----------
COMIC_FALLBACK = (
    ("团子", "今天的桌面阳光刚刚好呢～", "#E6A65C"),
    ("小晴", "我把窗边的风记下来啦。", "#8CB8E0"),
    ("小叠", "要不要一起蜷成一团？", "#C2A6DC"),
    ("团子", "好呀，你先占个软软的角落～", "#E6A65C"),
)


def comic_build(entries, modes=None, cat_name="团子", bonds=None):
    """把最近互聊/手账条目整理成 4 格分镜数据。"""
    out = []
    for e in (entries or []):
        if not isinstance(e, dict):
            continue
        txt = str(e.get("text") or e.get("line") or e.get("content") or "").strip()
        if not txt or len(out) >= 4:
            continue
        spk = str(e.get("speaker") or e.get("name") or cat_name or "团子")
        m = e.get("mode") or ""
        col = persona_bubble_rgb(m) if m in MODE_SKIN_UI_ORDER else None
        if col is None:
            col = (230, 166, 92)
        out.append({"speaker": spk[:8], "text": txt[:48],
                    "color": "#%02X%02X%02X" % tuple(int(x) for x in col[:3])})
    while len(out) < 4:
        i = len(out)
        nm, tx, col = COMIC_FALLBACK[i]
        if i == 0 and cat_name:
            nm = cat_name
        out.append({"speaker": nm, "text": tx, "color": col})
    return out


def draw_comic_strip(frames, width=720, cat_name="团子", title="桌边小剧场"):
    """2×2 四格漫画，节点用伙伴颜色，气泡自动换行。"""
    w = max(480, int(width))
    cell_w, cell_h = (w - 48) // 2, 178
    h = cell_h * 2 + 76
    img = Image.new("RGB", (w, h), "#FFFBF3")
    d = ImageDraw.Draw(img)
    f_title = load_font(17, bold=True)
    f_body = load_font(13)
    f_small = load_font(11)
    d.text((18, 12), "「%s」· %s与伙伴们" % (title, cat_name),
           fill="#5A4632", font=f_title)
    for idx, fr in enumerate((frames or [])[:4]):
        row, col = divmod(idx, 2)
        x0, y0 = 18 + col * (cell_w + 12), 48 + row * (cell_h + 10)
        x1, y1 = x0 + cell_w, y0 + cell_h
        d.rounded_rectangle((x0, y0, x1, y1), radius=10,
                            fill="#FFFFFF", outline="#D8C3A0", width=2)
        d.text((x0 + 10, y0 + 8), "%d." % (idx + 1), fill="#B48A52", font=f_small)
        c = fr.get("color") or "#E6A65C"
        try:
            rgb = tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            rgb = (230, 166, 92)
        cx, cy = x0 + 36, y0 + 52
        d.ellipse((cx - 20, cy - 18, cx + 20, cy + 20),
                  fill=rgb, outline="#6B5540", width=2)
        d.ellipse((cx - 9, cy - 4, cx - 5, cy), fill="#3A2F25")
        d.ellipse((cx + 5, cy - 4, cx + 9, cy), fill="#3A2F25")
        d.text((x0 + 64, y0 + 30), str(fr.get("speaker") or "团子")[:8],
               fill="#5A4632", font=f_small)
        bx0, by0, bx1, by1 = x0 + 14, y0 + 78, x1 - 14, y1 - 14
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=8,
                            fill="#FFF4E2", outline="#E4CFA8", width=1)
        for li, line in enumerate(wrap_text(d, str(fr.get("text") or ""),
                                            f_body, bx1 - bx0 - 18)[:4]):
            d.text((bx0 + 9, by0 + 8 + li * 20), line,
                   fill="#4A3725", font=f_body)
    d.text((18, h - 22), "—— 由桌边对话自动排版 · 团子手账",
           fill="#9A7B4F", font=f_small)
    return img


def comic_checks():
    fr = comic_build([{"speaker": "小晴", "text": "今天天气真好", "mode": "weather"}],
                     cat_name="团子")
    assert len(fr) == 4 and fr[0]["speaker"] == "小晴"
    assert all(x["color"].startswith("#") for x in fr)
    img = draw_comic_strip(fr, width=560)
    assert img.width >= 480 and img.height > 200
    return True


# ---------- 5：陪伴周报（最近 7 天） ----------
def weekly_collect(journal, stats, days_together=1, name="团子", now=None,
                   entries=None):
    """汇总最近 7 天的心情/互动/手账，供周报卡片使用。"""
    now = float(now or time.time())
    since = now - 7 * 86400
    jr = [e for e in (journal or [])
          if isinstance(e, dict) and float(e.get("t", 0) or 0) >= since]
    moods = {}
    for e in jr:
        m = e.get("mood")
        if m:
            moods[str(m)] = moods.get(str(m), 0) + 1
    lines = []
    for e in (entries or []):
        if isinstance(e, dict):
            tx = str(e.get("text") or e.get("content") or "").strip()
            if tx:
                lines.append(tx)
    st = stats or {}
    top_mood = max(moods.items(), key=lambda kv: kv[1])[0] if moods else "平静"
    return {
        "name": name or "团子",
        "days_together": max(1, int(days_together or 1)),
        "period": "%s ~ %s" % (
            time.strftime("%m-%d", time.localtime(since)),
            time.strftime("%m-%d", time.localtime(now))),
        "moods": moods,
        "top_mood": top_mood,
        "feeds": int(st.get("feeds", 0) or 0),
        "pets": int(st.get("pets", 0) or 0),
        "plays": int(st.get("plays", 0) or 0),
        "journal_count": len(jr) + len(lines),
        "top_line": max(set(lines), key=lines.count)[:28] if lines else "",
        "generated": time.strftime("%Y-%m-%d", time.localtime(now)),
    }


def weekly_report_lines(data):
    d = data or {}
    moods = d.get("moods") or {}
    mood_txt = "、".join("%s %d" % (k, v) for k, v in
                        sorted(moods.items(), key=lambda kv: -kv[1])[:4]) or "暂无记录"
    out = ["「%s的陪伴周报」%s · 相伴第 %d 天" % (
        d.get("name", "团子"), d.get("period", ""), d.get("days_together", 1)),
        "· 心情分布：%s（主旋律：%s）" % (mood_txt, d.get("top_mood", "平静")),
        "· 被摸 %d 次 · 投喂 %d 次 · 玩耍 %d 次 · 手账 %d 页" % (
            d.get("pets", 0), d.get("feeds", 0), d.get("plays", 0),
            d.get("journal_count", 0))]
    if d.get("top_line"):
        out.append("· 这周最常说的话：「%s」" % d["top_line"])
    return out


def draw_weekly_card(data, width=600):
    d = data or {}
    w = max(420, int(width))
    h = int(w * 1.18)
    img = Image.new("RGB", (w, h), "#FFF9F0")
    dr = ImageDraw.Draw(img)
    f_t = load_font(18, bold=True)
    f_b = load_font(13)
    f_s = load_font(11)
    dr.rounded_rectangle((14, 14, w - 14, h - 14), radius=14,
                         outline="#D8B77E", width=2)
    dr.text((32, 30), "%s的陪伴周报" % d.get("name", "团子"),
            fill="#5A4632", font=f_t)
    dr.text((32, 60), "%s · 相伴第 %d 天" % (
        d.get("period", ""), d.get("days_together", 1)),
        fill="#9A7B4F", font=f_s)
    y = 96
    moods = d.get("moods") or {}
    if moods:
        mx = max(moods.values()) or 1
        for k, v in sorted(moods.items(), key=lambda kv: -kv[1])[:6]:
            col = MOOD_BARS.get(k, (208, 168, 110))
            dr.text((32, y), k, fill="#5A4632", font=f_b)
            bw = int((w - 170) * v / mx)
            dr.rounded_rectangle((86, y + 3, 86 + max(8, bw), y + 17),
                                 radius=6, fill=col)
            dr.text((96 + max(8, bw), y), str(v), fill="#9A7B4F", font=f_b)
            y += 28
    else:
        dr.text((32, y), "这周还没有心情记录，明天多陪我聊聊天吧～",
                fill="#9A7B4F", font=f_b)
        y += 32
    y += 10
    dr.line((32, y, w - 32, y), fill="#E4D2B4", width=1)
    y += 14
    for line in ("被摸 %d 次 · 投喂 %d 次 · 玩耍 %d 次" % (
                     d.get("pets", 0), d.get("feeds", 0), d.get("plays", 0)),
                 "手账 %d 页" % d.get("journal_count", 0),
                 ("最常说的话：「%s」" % d["top_line"]) if d.get("top_line")
                 else "每一天的陪伴都记在心里。"):
        for li, tx in enumerate(wrap_text(dr, line, f_b, w - 64)[:2]):
            dr.text((32, y), tx, fill="#4A3725", font=f_b)
            y += 22
    dr.text((32, h - 38), "—— %s 生成于 %s" % (
        d.get("name", "团子"), d.get("generated", "")),
        fill="#9A7B4F", font=f_s)
    return img


def weekly_checks():
    now = time.time()
    jr = [{"t": now - 3600, "mood": "开心"}, {"t": now - 7200, "mood": "开心"},
          {"t": now - 20 * 86400, "mood": "委屈"}]
    d = weekly_collect(jr, {"pets": 7, "feeds": 3}, 42, "团子", now,
                       entries=[{"text": "今天很好"}, {"text": "今天很好"}])
    assert d["top_mood"] == "开心" and d["journal_count"] == 4
    assert d["top_line"] == "今天很好"
    assert "陪伴周报" in "\n".join(weekly_report_lines(d))
    img = draw_weekly_card(d, width=480)
    assert img.width == 480 and img.height > 400
    return True


# ---------- 6：手势暗号（轨迹识别） ----------
GESTURE_DEFS = {
    "circle": {"label": "画圈", "action": "spin", "line": "转了个圈圈～晕乎乎！"},
    "heart": {"label": "画心", "action": "pet", "line": "诶嘿，被比心啦，蹭蹭～"},
    "zigzag": {"label": "折线", "action": "play", "line": "抖抖毛，精神一下！"},
    "double_forehead": {"label": "双击额头", "action": "nap", "line": "额头被点了两下，困意上来了…"},
}
GESTURE_ORDER = ("circle", "heart", "zigzag", "double_forehead")


def _gesture_path_len(pts):
    return sum(math.hypot(pts[i][0] - pts[i - 1][0],
                          pts[i][1] - pts[i - 1][1])
               for i in range(1, len(pts)))


def _gesture_turns(pts):
    """统计折返次数（方向夹角 > 75°）。"""
    turns = 0
    for i in range(2, len(pts)):
        ax, ay = pts[i - 1][0] - pts[i - 2][0], pts[i - 1][1] - pts[i - 2][1]
        bx, by = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if la < 2 or lb < 2:
            continue
        cosv = (ax * bx + ay * by) / (la * lb)
        if cosv < 0.25:
            turns += 1
    return turns


def gesture_recognize(points, bounds=None, now=None):
    """points: [(x, y, t), ...]；返回 GESTURE_DEFS 的键或空串。"""
    pts = [(float(p[0]), float(p[1]),
            float(p[2]) if len(p) > 2 else 0.0)
           for p in (points or []) if isinstance(p, (list, tuple)) and len(p) >= 2]
    if len(pts) < 2:
        return ""
    # 双击额头：短轨迹 + 两次点击间隔 < 0.5s + 落在上半部
    if len(pts) <= 3:
        span = abs(pts[-1][2] - pts[0][2]) if now is None else 0.0
        if now is not None:
            span = 0.5  # 平台层以双击事件传入，间隔已判定
        near = math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) < 28
        forehead = True
        if bounds and len(bounds) >= 4:
            bw, bh = max(1.0, bounds[2] - bounds[0]), max(1.0, bounds[3] - bounds[1])
            forehead = (pts[0][1] - bounds[1]) < bh * 0.45
        if near and forehead and span <= 0.5:
            return "double_forehead"
        return ""
    path = [(p[0], p[1]) for p in pts]
    xs = [p[0] for p in path]
    ys = [p[1] for p in path]
    bw, bh = max(xs) - min(xs), max(ys) - min(ys)
    if bw < 18 or bh < 18:
        return ""
    length = _gesture_path_len(path)
    turns = _gesture_turns(path)
    close = math.hypot(path[0][0] - path[-1][0], path[0][1] - path[-1][1]) <= max(28, bw * 0.35)
    # 心形：顶部中央有凹口（左右双峰）、底部尖点靠近中轴
    cx = (min(xs) + max(xs)) / 2.0
    bh = max(ys) - min(ys)
    ymin, ymax = min(ys), max(ys)
    top_band = [p for p in path if p[1] <= ymin + 0.12 * bh]
    notch_ok = not any(abs(p[0] - cx) < 0.10 * bw for p in top_band)
    two_peaks = (any(p[0] < cx - 0.12 * bw for p in top_band)
                 and any(p[0] > cx + 0.12 * bw for p in top_band))
    bottom = max(path, key=lambda p: p[1])
    if close and notch_ok and two_peaks and abs(bottom[0] - cx) < 0.25 * bw:
        return "heart"
    if close and length > 1.35 * (bw + bh) and turns <= 8:
        return "circle"
    if turns >= 2 and not close:
        return "zigzag"
    return ""


def gesture_outcome(gid):
    d = GESTURE_DEFS.get(gid)
    return (d["action"], d["line"]) if d else ("", "")


def gesture_checks():
    import math as _m
    circle = [(_m.cos(a) * 40 + 50, _m.sin(a) * 40 + 50, a / 6.28)
              for a in [i * 0.35 for i in range(19)]]
    assert gesture_recognize(circle) == "circle"
    heart = [(50 + 16 * _m.sin(t) ** 3,
              52 - (13 * _m.cos(t) - 5 * _m.cos(2 * t)
                    - 2 * _m.cos(3 * t) - _m.cos(4 * t)),
              t / 6.28)
             for t in [i * 0.35 for i in range(19)]]
    assert gesture_recognize(heart) == "heart"
    zig = [(10, 20, 0), (50, 70, 0.1), (70, 15, 0.2), (110, 75, 0.3)]
    assert gesture_recognize(zig) == "zigzag"
    assert gesture_recognize([(40, 20, 0), (43, 22, 0.2)],
                             bounds=(0, 0, 100, 100), now=1) == "double_forehead"
    assert gesture_outcome("heart")[0] == "pet"
    return True


# ---------- 7：HSL 自由染色 + 分享码（复用 TZ2:S: 格式） ----------
def hsl_to_rgb_mult(h, s, l):
    """色相 0..360、饱和度/亮度 0..1 → 相对原图基础毛色的 RGB 倍率。"""
    import colorsys
    h = (float(h) % 360.0) / 360.0
    s = max(0.0, min(1.0, float(s)))
    l = max(0.0, min(1.0, float(l)))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return tuple(round(max(0.1, min(2.0, (v * 255.0) / SKIN_BASE_RGB[i])), 3)
                 for i, v in enumerate((r, g, b)))


def dye_from_hsl(name, h, s, l):
    return skin_tint_preset(name, *hsl_to_rgb_mult(h, s, l))


def dye_share_code(name, h, s, l):
    return skin_share_code(dye_from_hsl(name, h, s, l))


def dye_import_code(code):
    return skin_import_code(code)


def dye_checks():
    pre = dye_from_hsl("自调薄荷", 155, 0.45, 0.62)
    r, g, b = skin_tint_mult(pre)
    assert 0.1 <= r <= 2.0 and g > r and g > b
    code = dye_share_code("自调薄荷", 155, 0.45, 0.62)
    back = dye_import_code(code)
    assert back["name"] == "自调薄荷" and abs(back["g"] - g) < 0.002
    return True


# ---------- 8：离屏梦境（锁屏 / 休眠 / 挂起期间做的梦） ----------
DREAM_WEATHER_IMAGES = {
    "雨": ("雨点敲在玻璃上，变成了一串小铃铛", "撑着一把会飘的小伞走过水洼"),
    "雪": ("雪堆里埋着一颗热乎乎的汤圆", "和雪花一起慢慢转圈圈"),
    "晴": ("阳光晒得毛茸茸的，蜷在窗台上打盹", "追着一小块金色的光跑了好远"),
    "阴": ("云朵软得像棉花糖，躺上去陷进去一点", "在灰蓝色的午后听了很多悄悄话"),
    "风": ("被风托着轻轻飞过书页", "和落叶一起坐了趟慢慢的小车"),
}
DREAM_OPENERS = (
    "你不在的时候，我偷偷做了个梦：",
    "刚才眯了一会儿，梦见",
    "桌边安静下来以后，我梦见",
)


def offline_dream_make(away_seconds, last_line="", weather="", stats=None,
                       now=None, rng=None):
    """离开 >= 180 秒才生成一段离屏梦话；不足返回空串。"""
    import random as _r
    if float(away_seconds or 0) < 180:
        return ""
    r = rng or _r
    key = next((k for k in DREAM_WEATHER_IMAGES if k in str(weather or "")), "晴")
    img = r.choice(DREAM_WEATHER_IMAGES[key])
    opener = r.choice(DREAM_OPENERS)
    tail = ""
    if last_line:
        tail = "还隐约记得你最后说的「%s」" % str(last_line).strip()[:16]
    else:
        tail = "醒来的时候，桌面还是你离开时的样子"
    return "%s%s，%s。" % (opener, img, tail)


def offline_dream_entry(away_seconds, last_line="", weather="", stats=None,
                        name="团子", now=None, rng=None):
    txt = offline_dream_make(away_seconds, last_line, weather, stats, now, rng)
    if not txt:
        return None
    return {"t": float(now or time.time()), "mood": "", "text": txt,
            "tag": "离屏梦境", "name": name}


def offline_dream_checks():
    assert offline_dream_make(30, "你好", "晴") == ""
    a = offline_dream_make(600, "明天见", "小雨")
    assert "梦" in a and "明天见" in a
    e = offline_dream_entry(400, "", "雪", name="团子")
    assert e and e["tag"] == "离屏梦境" and "雪" in e["text"]
    return True


# ---------- 9：心情传染（伙伴之间互相安抚，心理疾病模式只留安抚） ----------
NEGATIVE_MOODS = ("委屈", "难过", "饿慌", "焦虑")
POSITIVE_MOODS = ("开心", "平静", "专注")
MOOD_CONTAGION_LINES = (
    "%s，别急呀，我陪你慢慢缓一缓～",
    "%s，先把今天放一放，靠我一会儿吧。",
    "看见%s了，来，一起深呼吸一下～",
)


def mood_contagion_step(partner_moods, bonds=None, psych_mode=False,
                        low_stim=False, rng=None):
    """返回 (new_moods, event_or_None)。event 为安抚对话。"""
    import random as _r
    r = rng or _r
    src = dict(partner_moods or {})
    neg = [m for m, v in src.items() if v in NEGATIVE_MOODS]
    pos = [m for m, v in src.items() if v in POSITIVE_MOODS]
    if not neg or not pos:
        return src, None
    # 关系越投缘越容易安抚成功；心理疾病模式关闭负向传染，只让正面方安抚
    target = r.choice(neg)
    soothers = []
    for m in pos:
        v = ow_bond_get(bonds, m, target) if bonds else 0
        if v >= -10 or psych_mode:
            soothers.append(m)
    if not soothers:
        return src, None
    if not psych_mode and not low_stim and r.random() < 0.18:
        # 普通模式下轻微双向影响：正面方偶尔也被带低一点
        soother = r.choice(soothers)
        src[soother] = "平静"
    soother = r.choice(soothers)
    line = r.choice(MOOD_CONTAGION_LINES) % (
        partner_mask_name(target) if target in MODE_SKIN_UI_ORDER else target)
    src[target] = "平静"
    return src, {"soother": soother, "comforted": target, "line": line}


def mood_contagion_checks():
    moods = {"weather": "开心", "sleep": "委屈"}
    new, ev = mood_contagion_step(moods, rng=random.Random(7))
    assert ev and ev["soother"] == "weather" and ev["comforted"] == "sleep"
    assert new["sleep"] == "平静"
    # 心理疾病模式：只安抚，不让正面方掉心情
    m2 = {"weather": "开心", "sleep": "委屈"}
    n2, e2 = mood_contagion_step(m2, psych_mode=True, rng=random.Random(7))
    assert e2 and n2["weather"] == "开心"
    assert mood_contagion_step({"weather": "开心"})[1] is None
    return True


# ---------- 10：低刺激模式（一键安静下来） ----------
LOW_STIM_PROFILE = {
    "on": {"particles": 0, "flash": False, "fps_cap": 12,
           "quiet_dialogs": True, "tts_rate": 0.85, "animation_scale": 0.5},
    "off": {"particles": 1, "flash": True, "fps_cap": 0,
            "quiet_dialogs": False, "tts_rate": 1.0, "animation_scale": 1.0},
}


def low_stim_profile(enabled):
    return dict(LOW_STIM_PROFILE["on" if enabled else "off"])


def low_stim_checks():
    on, off = low_stim_profile(True), low_stim_profile(False)
    assert on["particles"] == 0 and on["fps_cap"] == 12 and not on["flash"]
    assert off["particles"] == 1 and off["animation_scale"] == 1.0
    return True


# ---------- 11：领养证书 / 团子档案卡 ----------
def adoption_cert_data(stats, days_together=1, skin="原色", milestones=None,
                       journal=None, name="团子", adopted_at="", now=None):
    now = float(now or time.time())
    st = stats or {}
    ms = sorted({str(x) for x in (milestones or [])})
    jr = journal or []
    days = max(1, int(days_together or 1))
    seed = "%s|%s|%s|%d" % (name, skin, adopted_at or "初见", days)
    import hashlib as _hl
    cid = _hl.sha1(seed.encode("utf-8")).hexdigest()[:8].upper()
    return {
        "name": name or "团子",
        "skin": skin or "原色",
        "adopted_at": str(adopted_at or time.strftime("%Y-%m-%d", time.localtime(now))),
        "days_together": days,
        "feeds": int(st.get("feeds", 0) or 0),
        "pets": int(st.get("pets", 0) or 0),
        "plays": int(st.get("plays", 0) or 0),
        "milestones": len(ms),
        "journal_pages": len(jr) if isinstance(jr, (list, tuple)) else 0,
        "cert_id": "TZ-" + cid,
        "issued": time.strftime("%Y-%m-%d", time.localtime(now)),
    }


def adoption_cert_lines(data):
    d = data or {}
    return [
        "「团子领养证书」%s" % d.get("cert_id", ""),
        "· 团子：%s（毛色：%s）" % (d.get("name", "团子"), d.get("skin", "原色")),
        "· 领养日：%s · 已相伴 %d 天" % (d.get("adopted_at", ""), d.get("days_together", 1)),
        "· 投喂 %d 次 / 抚摸 %d 次 / 玩耍 %d 次" % (
            d.get("feeds", 0), d.get("pets", 0), d.get("plays", 0)),
        "· 里程碑 %d 枚 · 手账 %d 页" % (
            d.get("milestones", 0), d.get("journal_pages", 0)),
    ]


def draw_adoption_cert(data, width=680):
    d = data or {}
    w = max(520, int(width))
    h = int(w * 0.78)
    img = Image.new("RGB", (w, h), "#FFF9EC")
    dr = ImageDraw.Draw(img)
    f_t = load_font(22, bold=True)
    f_b = load_font(14)
    f_s = load_font(11)
    dr.rectangle((14, 14, w - 14, h - 14), outline="#C79B54", width=3)
    dr.rectangle((22, 22, w - 22, h - 22), outline="#E4CFA8", width=1)
    dr.text((w // 2 - 105, 42), "团 子 领 养 证 书", fill="#6B4C2A", font=f_t)
    dr.text((w // 2 - 60, 78), "ADOPTION CERTIFICATE", fill="#B58E55", font=f_s)
    dr.text((40, 118), "兹证明 %s（%s）" % (d.get("name", "团子"), d.get("skin", "原色")),
            fill="#4A3725", font=f_b)
    dr.text((40, 146), "自 %s 起陪伴左右，至今已 %d 天。" % (
        d.get("adopted_at", ""), d.get("days_together", 1)),
        fill="#4A3725", font=f_b)
    y = 186
    rows = (
        ("投喂", d.get("feeds", 0)), ("抚摸", d.get("pets", 0)),
        ("玩耍", d.get("plays", 0)), ("里程碑", d.get("milestones", 0)),
        ("手账页数", d.get("journal_pages", 0)),
    )
    col_w = (w - 80) // 3
    for i, (k, v) in enumerate(rows):
        r, c = divmod(i, 3)
        x0 = 40 + c * col_w
        y0 = y + r * 54
        dr.rounded_rectangle((x0, y0, x0 + col_w - 12, y0 + 44), radius=8,
                             fill="#FFFDF7", outline="#E4CFA8", width=1)
        dr.text((x0 + 12, y0 + 6), k, fill="#9A7B4F", font=f_s)
        dr.text((x0 + 12, y0 + 21), str(v), fill="#5A4632", font=f_b)
    dr.text((40, h - 68), "证书编号：%s" % d.get("cert_id", ""),
            fill="#9A7B4F", font=f_s)
    dr.text((40, h - 46), "签发于 %s · 桌角的每一天都算数。" % d.get("issued", ""),
            fill="#9A7B4F", font=f_s)
    # 右下角印章
    sx, sy = w - 106, h - 108
    dr.ellipse((sx, sy, sx + 66, sy + 66), outline="#C46A4A", width=3)
    dr.text((sx + 12, sy + 22), "团子", fill="#C46A4A", font=f_b)
    return img


def adoption_cert_checks():
    d = adoption_cert_data({"feeds": 12, "pets": 30}, 88, "奶油", ["a", "b"],
                           [1, 2, 3], "团子", "2026-01-01")
    assert d["cert_id"].startswith("TZ-") and d["days_together"] == 88
    assert d["milestones"] == 2 and d["journal_pages"] == 3
    assert "领养证书" in "\n".join(adoption_cert_lines(d))
    img = draw_adoption_cert(d, width=560)
    assert img.width == 560 and img.height > 300
    return True


# ---------- v2.8.13：关系图节点显示伙伴实际颜色 + 汇总自检 ----------
def _color_hex(c):
    if isinstance(c, (tuple, list)) and len(c) >= 3:
        return "#%02X%02X%02X" % tuple(max(0, min(255, int(x))) for x in c[:3])
    s = str(c or "").strip()
    if s.startswith("#") and len(s) == 7:
        return s.upper()
    return ""


def _text_on_color(hex_col):
    """按亮度选黑色或白色文字，保证在深色伙伴上也看得清。"""
    try:
        r, g, b = (int(hex_col[i:i + 2], 16) for i in (1, 3, 5))
        return "#FFFFFF" if (0.299 * r + 0.587 * g + 0.114 * b) < 145 else "#3A2F25"
    except Exception:
        return "#3A2F25"


def relation_graph(modes, bonds=None, partner_colors=None, entries=None):
    """把在场伙伴/人格关系网整理成可绘制的节点与连线（纯数据）。

    v2.8.13：每个节点带 color（伙伴实际毛色），未指定时回退人格气泡色。
    v2.8.14：支持 entries（在场伙伴逐只建节点），解决普通毛色伙伴
    因为没有人格面具而被过滤、关系图只显示 1 个的问题。
    """
    if entries:
        nodes = []
        seen = set()
        for ent in entries:
            if not isinstance(ent, dict):
                continue
            key = str(ent.get("id") or ent.get("name") or "").strip()
            if not key or key in seen:
                continue
            seen.add(key)
            mode = str(ent.get("mode") or "")
            if mode not in MODE_SKIN_UI_ORDER:
                mode = ""
            col = _color_hex(ent.get("color")) or (
                _color_hex(persona_bubble_rgb(mode)) if mode else "#F5E4C8")
            nodes.append({"id": key, "mode": mode,
                          "name": str(ent.get("name") or key),
                          "degree": 0, "color": col})
    else:
        ms = [m for m in (modes or []) if m in MODE_SKIN_UI_ORDER]
        seen = set()
        ms = [m for m in ms if not (m in seen or seen.add(m))]
        colors = partner_colors or {}
        nodes = [{"id": m, "mode": m, "name": partner_mask_name(m), "degree": 0,
                  "color": _color_hex(colors.get(m)) or _color_hex(persona_bubble_rgb(m))}
                 for m in ms]
    idx = {n["id"]: i for i, n in enumerate(nodes)}
    edges = []
    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            ma, mb = a["mode"], b["mode"]
            if ma and mb:
                v = ow_bond_get(bonds, ma, mb)
                label = ow_affinity_pair(bonds, ma, mb)
            elif entries:
                v = companion_bond_seed(a["id"], b["id"])
                label = ow_affinity_label(v)
            else:
                v = 0
                label = "点头之交"
            if v == 0:
                continue
            edges.append({"a": a["id"], "b": b["id"], "value": v,
                          "label": label, "ai": idx[a["id"]], "bi": idx[b["id"]]})
            a["degree"] += 1
            b["degree"] += 1
    edges.sort(key=lambda e: -abs(e["value"]))
    return {"nodes": nodes, "edges": edges}


def draw_relation_graph(graph, width=520, cat_name="团子", show_colors=True):
    """PIL 绘制圆形关系图：暖色=投缘，冷色=拌嘴，节点大小按关系数。

    v2.8.13：节点填充伙伴毛色，文字按亮度自适应黑白。
    v2.8.14：统一用 load_font 绘制中文，修复默认位图字体的方框字；
    节点文字按实际字宽居中，避免中文溢出圆形。
    """
    g = graph or {}
    nodes = g.get("nodes") or []
    w = max(320, int(width))
    h = int(w * 0.82)
    img = Image.new("RGB", (w, h), "#FFFBF3")
    d = ImageDraw.Draw(img)
    f_title = load_font(15, bold=True)
    f_edge = load_font(11)
    f_node = load_font(12, bold=True)
    d.text((14, 10), "%s的伙伴关系网 · %d 位在场%s" % (
        cat_name, len(nodes), " · 节点颜色＝伙伴毛色" if show_colors else ""),
        fill="#5A4632", font=f_title)
    if not nodes:
        return img
    cx, cy = w / 2.0, h / 2.0 + 14
    rx, ry = w * 0.37, h * 0.34
    pos = {}
    n = len(nodes)
    for i, node in enumerate(nodes):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        pos[node.get("id", node["mode"])] = (
            cx + rx * math.cos(ang), cy + ry * math.sin(ang))
    _edges = sorted((g.get("edges") or []), key=lambda e: -abs(int(e["value"])))
    # 标签只标关系最强的前几条，人多时避免文字糊成一团
    _label_ids = {id(e) for e in _edges[:10] if abs(int(e["value"])) >= 12}
    for e in _edges:
        p1, p2 = pos.get(e["a"]), pos.get(e["b"])
        if not p1 or not p2:
            continue
        v = int(e["value"])
        col = "#D08A2B" if v > 0 else "#5E86B8"
        d.line((p1[0], p1[1], p2[0], p2[1]), fill=col,
               width=max(1, min(4, 1 + abs(v) // 25)))
        if id(e) not in _label_ids:
            continue
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        _lw = text_width(d, str(e["label"]), f_edge)
        d.rounded_rectangle((mx - _lw / 2 - 4, my - 8,
                             mx + _lw / 2 + 4, my + 8),
                            radius=4, fill="#FFFBF3")
        d.text((mx - _lw / 2, my - 7), str(e["label"]), fill=col, font=f_edge)
    for node in nodes:
        key = node.get("id", node["mode"])
        x, y = pos[key]
        r = 21 + min(7, node["degree"] * 2)
        fill = (node.get("color") or "#F5E4C8") if show_colors else "#F5E4C8"
        if not _color_hex(fill):
            fill = "#F5E4C8"
        d.ellipse((x - r, y - r, x + r, y + r),
                  fill=fill, outline="#6B5540", width=2)
        label = str(node.get("name") or key)[:4]
        _lw = text_width(d, label, f_node)
        d.text((x - _lw / 2, y - 8), label,
               fill=_text_on_color(fill) if show_colors else "#4A3725",
               font=f_node)
    return img


def relation_graph_color_checks():
    colors = {"weather": (30, 30, 34), "sleep": (245, 240, 230)}
    g = relation_graph(["weather", "sleep"], ow_initial_bonds(), colors)
    by_mode = {n["mode"]: n for n in g["nodes"]}
    assert by_mode["weather"]["color"] == "#1E1E22"
    assert by_mode["sleep"]["color"] == "#F5F0E6"
    assert _text_on_color("#1E1E22") == "#FFFFFF"
    assert _text_on_color("#F5F0E6") == "#3A2F25"
    g2 = relation_graph(["weather"])
    assert g2["nodes"][0]["color"].startswith("#")
    img = draw_relation_graph(g, width=400)
    assert img.width == 400
    # v2.8.14：7 只普通毛色伙伴必须全部出现在关系图里，且中文不是方框
    entries = [{"id": "skin%d" % i, "name": "小橘%d" % i, "mode": "",
                "color": "#E6A65C"} for i in range(7)]
    g7 = relation_graph([], ow_initial_bonds(), entries=entries)
    assert len(g7["nodes"]) == 7
    assert len(g7["edges"]) >= 7
    assert [n["name"] for n in g7["nodes"]] == ["小橘%d" % i for i in range(7)]
    assert all(n["color"] == "#E6A65C" for n in g7["nodes"])
    txt7 = relation_graph_text(g7)
    assert "7 位在场" in txt7 and "小橘0" in txt7
    assert _font_has_cjk(load_font(12)) and _font_has_cjk(load_font(15, bold=True))
    img7 = draw_relation_graph(g7, width=560, cat_name="团子")
    assert img7.width == 560 and img7.height > 300
    return True


def v2813_checks():
    import random as _r
    assert solar_term_checks()
    assert radio_checks()
    assert partner_shift_checks()
    assert comic_checks()
    assert weekly_checks()
    assert gesture_checks()
    assert dye_checks()
    assert offline_dream_checks()
    assert mood_contagion_checks()
    assert low_stim_checks()
    assert adoption_cert_checks()
    assert relation_graph_color_checks()
    # 确定性随机冒烟：保证各随机分支不会因边界输入崩掉
    r = _r.Random(2813)
    assert mood_contagion_step({"chat": "开心", "sleep": "难过"}, rng=r)[1]
    return True


def v2817_checks():
    import tempfile
    assert v2813_checks()
    with tempfile.TemporaryDirectory() as td:
        save_roster(td, [
            {"skin": "薄荷", "name": "小荷"},
            {"skin": "薄荷", "name": "小荷2"},          # 重复皮肤
            {"skin": "不存在的皮肤", "name": "幽灵"},     # 非法皮肤
            {"skin": "@面具:weather", "name": "团子"},   # 旧档脏名
            {"skin": "奶油", "name": "团子"},            # 旧档脏名
            {"skin": "原色", "name": "小原"},
        ])
        got = partner_restore_entries(td, ["薄荷", "奶油", "原色"], max_partners=4)
        assert len(got) <= 4
        assert [e["skin"] for e in got] == ["薄荷", "@面具:weather", "奶油", "原色"]
        assert got[1]["name"] == "小晴", "面具伙伴脏名应修回面具名"
        assert got[2]["name"] != "团子", "普通伙伴脏名应修回昵称"
        assert all(e["name"] for e in got)
        # 空皮肤表时只留合法面具伙伴，坏 JSON 不应报错
        assert [e["skin"] for e in partner_restore_entries(
            td, [], max_partners=2)] == ["@面具:weather"]
        with open(partner_roster_file(td), "w", encoding="utf-8") as f:
            f.write("{bad json")
        assert partner_restore_entries(td, ["薄荷"]) == []
        # 只迁移合法皮肤状态文件，跳过 bond.json 等旧系统文件
        os.makedirs(partners_dir(td), exist_ok=True)
        with open(os.path.join(partners_dir(td), "bond.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"bonds": {}, "presence": {}, "version": 1}, f)
        with open(partner_state_file(td, "薄荷"), "w", encoding="utf-8") as f:
            json.dump({"name": "团子", "satiety": 80}, f)
        files = legacy_partner_state_files(td)
        assert len(files) == 1 and files[0][0] == "薄荷", files
        # 原版伙伴子目录存档不会被 Qt 伙伴名单扫描误读
        os.makedirs(os.path.dirname(original_partner_state_file(td, "XiaoLvDesktopPet")),
                    exist_ok=True)
        with open(original_partner_state_file(td, "XiaoLvDesktopPet"), "w",
                  encoding="utf-8") as f:
            json.dump({"name": "小绿", "satiety": 90}, f)
        assert len(legacy_partner_state_files(td)) == 1
        assert partner_restore_entries(td, ["薄荷"]) == []
    assert len(ORIGINAL_PARTNER_SKINS) == 6
    assert {e[0] for e in ORIGINAL_PARTNER_SKINS} == {
        "xiaolv", "dahu", "xiaomao", "xiaoxue", "xiaoju", "xiaozi"}
    return True
