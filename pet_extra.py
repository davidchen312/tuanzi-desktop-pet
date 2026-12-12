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
import re
import threading
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

APP_VERSION = "1.15.2"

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