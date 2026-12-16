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

APP_VERSION = "1.19.0"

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


def mode_persona(mode):
    """取某模式的人格面具；未知模式回退到普通聊天面具。"""
    return MODE_PERSONAS.get(str(mode or ""), MODE_PERSONAS["chat"])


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
                    ("group", "小群")):
        assert MODE_PERSONAS[_k]["name"] == _nm, "缺新模式面具: %s" % _k
        assert NEW_MODE_SYSTEMS[_k] and len(NEW_MODE_SYSTEMS[_k]) < 180, \
            "新模式 system 应简短: %s" % _k
        assert _nm in mode_persona_system(_k, "基础设定"), \
            "新模式面具应叠加: %s" % _k
    # v1.19.9：菜单正式名映射，且皮肤（面具）名不受影响
    for _k, _dn in (("code", "编程"), ("translate", "翻译"), ("writing", "写作"),
                    ("rant", "吐槽"), ("kitchen", "厨房"), ("sleep", "哄睡"),
                    ("group", "多猫群聊")):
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
}
for _k, _v in _NEW_MODE_PERSONAS.items():
    MODE_PERSONAS[_k] = _v

# v1.19.9：菜单/提示里用的「模式正式名」，与皮肤（人格面具）名分开。
# 皮肤面板仍显示面具名（小码/小译/…），但主菜单的「XX模式：开/关」、
# 切换提示等处用这里的正式名（编程/翻译/…）。仅影响文案，不改任何状态。
MODE_DISPLAY_NAMES = {
    "code": "编程", "translate": "翻译", "writing": "写作",
    "rant": "吐槽", "kitchen": "厨房", "sleep": "哄睡",
    "group": "多猫群聊",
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
    if n in _FESTIVE_SKINS:
        return RARITY[1]
    return RARITY[0]


def skin_lore(name):
    r = skin_rarity(name)
    pool = (_LORE_COMMON, _LORE_RARE, _LORE_HIDDEN)[r["tier"]]
    return _stable_pick(name, pool)


def skin_unlocked(name, stats=None, days=1):
    """返回 (是否已解锁, 条件文案)；普通/稀有恒解锁。"""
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
        out.append({
            "name": name,
            "tier": r["tier"],
            "label": r["label"],
            "stars": r["stars"],
            "color": r["color"],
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
    return True


# =============================================================
#  v1.19.0 · 多 Key 故障转移判定（纯逻辑，0 token）
#  平台层 ai_chat 负责真发请求，这里只回答两个问题：
#    1) 这次失败值不值得换一家重试？（错误分类）
#    2) 按什么顺序换？（候选构造：当前 → 其它已存 Key → 本地 Ollama）
# =============================================================
_FAILOVER_HINTS = (
    "连接被对方重置", "连接超时", "网络错误", "DNS 解析失败",
    "连不上服务器", "加密握手失败", "429", "500", "502", "503", "504",
    "服务器开小差", "服务器返回了奇怪的东西", "什么都没说",
    "想得太久", "timed out", "connection reset",
)
_NO_FAILOVER_HINTS = (
    "401:", "402:", "Key 无效", "Key 已过期", "余额不足",
)


def should_failover(err_text):
    s = str(err_text or "")
    low = s.lower()
    for h in _NO_FAILOVER_HINTS:
        if h.lower() in low:
            return False
    for h in _FAILOVER_HINTS:
        if h.lower() in low:
            return True
    return True


def failover_candidates(active_provider, saved_keys, providers=None,
                        local_base_url="", local_model="",
                        local_ready=True, max_extra=3):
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
        out.append({"provider": pid, "key": "" if is_local else key,
                    "model": model, "base_url": base, "is_local": bool(is_local)})

    _add(active)
    added = 0
    for pid in providers:
        if pid == active or added >= int(max_extra):
            continue
        if pid in saved and str((saved[pid] or {}).get("key", "") or "").strip():
            _add(pid)
            added += 1
    if local_ready and str(local_base_url or "").strip().startswith("http"):
        out.append({"provider": "local", "key": "ollama",
                    "model": str(local_model or "").strip() or "qwen2.5:0.5b",
                    "base_url": str(local_base_url).strip(), "is_local": True})
    return out


def failover_checks():
    ps = {"deepseek": {"base_url": "https://api.deepseek.com",
                       "model": "deepseek-chat"},
          "glm": {"base_url": "https://open.bigmodel.cn/api/paas/v4",
                  "model": "glm-4-flash"}}
    keys = {"glm": {"key": "abcdefgh.ijklmnopqrst"}}
    chain = failover_candidates("glm", keys, ps,
                                "http://127.0.0.1:11434/v1", "qwen2.5:0.5b")
    assert chain and chain[0]["provider"] == "glm"
    assert chain[-1]["is_local"] and chain[-1]["provider"] == "local"
    assert should_failover("连接被对方重置（试了 4 次都没通）")
    assert should_failover("429:请求太频繁")
    assert should_failover("连接超时")
    assert not should_failover("401:Key 无效或已过期")
    assert not should_failover("402:余额不足")
    assert not should_failover("401:xxx")
    assert failover_candidates("glm", {}, ps, "", "") == []
    return True


# =============================================================
#  v1.19.0 · 皮肤收集里程碑（纯逻辑，0 token）
# =============================================================
MILESTONES = (
    {"at": 10, "title": "初识团子", "reward": "解锁称号：初识团子"},
    {"at": 25, "title": "毛色收藏家", "reward": "解锁称号：毛色收藏家"},
    {"at": 50, "title": "图鉴达人", "reward": "解锁称号：图鉴达人"},
    {"at": 100, "title": "图鉴大师", "reward": "解锁称号：图鉴大师"},
    {"at": 128, "title": "全图鉴达成", "reward": "解锁称号：全图鉴达成"},
)


def codex_milestones(progress):
    unlocked = int((progress or {}).get("unlocked", 0) or 0)
    out = []
    for m in MILESTONES:
        at = int(m["at"])
        out.append({"at": at, "title": m["title"], "reward": m["reward"],
                    "reached": unlocked >= at, "remain": max(0, at - unlocked)})
    return out


def milestone_next(progress):
    for m in codex_milestones(progress):
        if not m["reached"]:
            return m
    return None


def milestone_checks():
    p = {"unlocked": 30, "total": 128}
    ms = codex_milestones(p)
    assert ms[0]["reached"] and ms[1]["reached"]
    assert not ms[2]["reached"] and ms[2]["remain"] == 20
    nxt = milestone_next(p)
    assert nxt and nxt["at"] == 50
    assert milestone_next({"unlocked": 128, "total": 128}) is None
    assert all(m["reward"] for m in ms)
    return True


# =============================================================
#  v1.19.0 · 面具联动换肤（纯逻辑，0 token）
# =============================================================
PERSONA_SKINS = {
    "chat": "原色", "counsel": "雾霭蓝", "study": "墨墨", "social": "玫瑰",
    "power": "铁灰", "local": "抹茶", "search": "天青蓝", "nostalgia": "桂花酿",
}


def persona_skin(mode, skin_table=None, enabled=True):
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
    assert persona_skin("bogus", {"原色": (1, 1, 1)}) == "原色"
    assert persona_skin("study", {"墨墨": (1, 1, 1)}) == "墨墨"
    assert persona_skin("study", {"原色": (1, 1, 1)}) == ""
    assert persona_skin("study", {"墨墨": (1, 1, 1)}, enabled=False) == ""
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
    "social":    (255, 240, 220),   # 社交橘
    "power":     (255, 248, 200),   # 权限淡黄
    "local":     (214, 244, 240),   # 本地淡青
    "nostalgia": (255, 215, 200),   # 回忆杀淡橙红
    "search":    (222, 238, 255),   # 搜索淡蓝
    "overlap":   (232, 218, 255),   # 重叠淡紫
    "code":      (222, 230, 238),   # 编程淡银灰
    "translate": (232, 246, 216),   # 翻译淡青柠
    "writing":   (230, 226, 246),   # 写作淡墨紫
    "rant":      (255, 224, 216),   # 吐槽淡珊瑚
    "kitchen":   (250, 236, 208),   # 厨房淡奶油
    "sleep":     (220, 226, 244),   # 哄睡淡夜蓝
    "group":     (240, 232, 246),   # 群聊淡藕荷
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
             "code", "translate", "writing", "rant", "kitchen", "sleep", "group")
    for m in modes:
        c = PERSONA_BUBBLE_RGB.get(m)
        assert c and len(c) == 3 and all(0 <= v <= 255 for v in c), \
            "气泡色缺失或越界: %s" % m
    assert persona_bubble_rgb("study", True, True) == PERSONA_BUBBLE_RGB["overlap"]
    assert persona_bubble_rgb("study", False, True) == PERSONA_BUBBLE_RGB["search"]
    assert persona_bubble_rgb("bogus") == PERSONA_BUBBLE_RGB["chat"]
    pink = persona_bubble_tint(PERSONA_BUBBLE_RGB["counsel"])
    green = persona_bubble_tint(PERSONA_BUBBLE_RGB["study"])
    cyan = persona_bubble_tint(PERSONA_BUBBLE_RGB["local"])
    assert pink[0] > pink[1], "辅导粉应偏红"
    assert green[1] > green[0], "学习绿应偏绿"
    assert cyan[2] > cyan[0], "本地淡青应偏蓝"
    assert persona_bubble_tint_for_mode("study", enabled=False) is None
    assert persona_bubble_tint_for_mode("study") == persona_bubble_tint(
        PERSONA_BUBBLE_RGB["study"])
    assert persona_bubble_tint_for_mode("chat") == (1.0, 1.0, 1.0)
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


def mode_skin_entries():
    """皮肤面板用的模式皮肤：[(mode, 面具名, 气泡RGB), ...]。"""
    out = []
    for m in MODE_SKIN_ORDER:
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
    assert len(es) == len(MODE_SKIN_ORDER) == 16, "应有 16 款人格面具皮肤"
    for m, name, rgb in es:
        assert name == mode_persona(m)["name"], "名字须取人格面具: %s" % m
        assert rgb == persona_bubble_rgb(m), "颜色须取气泡色: %s" % m
    assert [n for _, n, _ in es] == ["团子", "听雨", "小墨", "阿灵",
                                     "小管家", "团团", "小书童", "小忆", "小叠",
                                     "小码", "小译", "小笔", "小炮", "小厨", "小眠", "小群"]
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
    return True
