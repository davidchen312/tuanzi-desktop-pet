# -*- coding: utf-8 -*-
"""生成「团子桌宠」产品介绍 PPT(16:9,13 页)。

用法: python tools/build_ppt.py [输出路径]
默认输出: 团子桌宠_产品介绍.pptx
"""
import sys
import os

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "团子桌宠_产品介绍.pptx")

SW, SH = 13.333, 7.5
M = 0.55  # 页边距

# ---- 配色(团子暖橙色系) ----
BG      = RGBColor(0xFF, 0xF9, 0xF1)
CARD    = RGBColor(0xFF, 0xFF, 0xFF)
BORDER  = RGBColor(0xF3, 0xE7, 0xD8)
INK     = RGBColor(0x4A, 0x3A, 0x2E)   # 主文字
BODY    = RGBColor(0x6B, 0x5A, 0x4A)   # 正文
MUTE    = RGBColor(0x9C, 0x8C, 0x7B)   # 弱化文字
ACC     = RGBColor(0xFF, 0x8A, 0x50)   # 团子橙
ACC_D   = RGBColor(0xE8, 0x6A, 0x32)
ROSE    = RGBColor(0xF2, 0x7B, 0x93)
SKY     = RGBColor(0x5F, 0xA8, 0xE8)
MINT    = RGBColor(0x57, 0xB8, 0x94)
GOLD    = RGBColor(0xE9, 0xA9, 0x3E)
SOFT_ACC = RGBColor(0xFF, 0xEF, 0xE2)
SOFT_ROSE = RGBColor(0xFD, 0xEB, 0xF0)
SOFT_SKY  = RGBColor(0xE9, 0xF3, 0xFC)
SOFT_MINT = RGBColor(0xE7, 0xF6, 0xEF)
SOFT_GOLD = RGBColor(0xFD, 0xF3, 0xE0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT = "微软雅黑"

# 24 色调色板(与 pet_gift.py 一致)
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


def set_run_font(run, name=FONT):
    run.font.name = name
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn('a:ea'))
    if ea is None:
        ea = rPr.makeelement(qn('a:ea'), {})
        rPr.append(ea)
    ea.set('typeface', name)


def text_w(text, size):
    """粗略文本宽度(英寸): CJK 全角 ≈ size,拉丁 ≈ 0.56*size。"""
    w = 0.0
    for ch in text:
        w += size if ord(ch) > 0x2E80 else size * 0.56
    return w / 72.0


def rect(slide, x, y, w, h, fill, line=None, radius=None, line_w=1.0):
    shp = slide.shapes.add_shape(
        MSO_SHAPE.OVAL if radius is None and False else MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
    shp.shadow.inherit = False
    if radius is not None:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    return shp


def oval(slide, x, y, w, h, fill, line=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1.0)
    shp.shadow.inherit = False
    return shp


def txt(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, wrap=True):
    """paras: [(text, size, bold, color, align, space_after, line_spacing), ...]"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, (t, size, bold, color, align, sa, ls) in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(sa)
        p.space_before = Pt(0)
        p.line_spacing = ls
        r = p.add_run()
        r.text = t
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        set_run_font(r)
    return tb


def chip(slide, x, y, text, size=11.5, fg=ACC_D, bg=SOFT_ACC, h=0.46, pad=0.30):
    w = text_w(text, size) + pad
    rect(slide, x, y, w, h, bg, radius=0.5)
    txt(slide, x, y + (h - size / 72.0) / 2 - 0.012, w, size / 72.0 + 0.06,
        [(text, size, True, fg, PP_ALIGN.CENTER, 0, 1.0)])
    return w


def kicker(slide, k, title):
    txt(slide, M, 0.40, 9.0, 0.30, [(k, 11, True, ACC, PP_ALIGN.LEFT, 0, 1.0)])
    txt(slide, M, 0.70, 12.2, 0.52, [(title, 24, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    rect(slide, M + 0.02, 1.32, 0.55, 0.055, ACC, radius=0.5)


def footer(slide, num):
    txt(slide, M, 7.10, 4.0, 0.28, [("团子桌宠 · 产品介绍", 9, False, MUTE, PP_ALIGN.LEFT, 0, 1.0)])
    txt(slide, 11.9, 7.10, 0.88, 0.28, [("%02d" % num, 9, False, MUTE, PP_ALIGN.RIGHT, 0, 1.0)])


def bg(slide):
    rect(slide, 0, 0, SW, SH, BG, radius=None)


def card(slide, x, y, w, h, fill=CARD, line=BORDER, radius=0.045):
    return rect(slide, x, y, w, h, fill, line=line, radius=radius, line_w=1.0)


def card_title(slide, x, y, w, text, color=INK, dot=None, size=13.5):
    dx = 0.0
    if dot is not None:
        oval(slide, x, y + 0.075, 0.16, 0.16, dot)
        dx = 0.26
    txt(slide, x + dx, y, w - dx, 0.34, [(text, size, True, color, PP_ALIGN.LEFT, 0, 1.0)])
    return y + 0.42


prs = Presentation()
prs.slide_width = Inches(SW)
prs.slide_height = Inches(SH)
BLANK = prs.slide_layouts[6]

CAT = os.path.join(HERE, "assets", "cat.png")
ICON = os.path.join(HERE, "assets", "icon_1024.png")
SHEEP = os.path.join(HERE, "partners", "mianmianyang", "docs", "screenshots", "idle.png")

# =====================================================================
# S1 封面
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
oval(s, 9.6, -1.6, 5.6, 5.6, RGBColor(0xFF, 0xEA, 0xD8))
oval(s, -1.2, 5.4, 4.2, 4.2, RGBColor(0xFD, 0xEE, 0xF1))
oval(s, 11.7, 5.9, 2.6, 2.6, RGBColor(0xFF, 0xF0, 0xE0))

rect(s, 0.78, 0.72, 1.02, 1.02, WHITE, line=BORDER, radius=0.28)
s.shapes.add_picture(ICON, Inches(0.82), Inches(0.76), width=Inches(0.94))
txt(s, 2.00, 0.98, 6.0, 0.5, [("团子桌宠 · Tuanzi Desktop Pet", 15, True, INK, PP_ALIGN.LEFT, 0, 1.0)])

txt(s, 0.78, 2.02, 8.0, 1.5, [("团子桌宠", 60, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
txt(s, 0.82, 3.30, 8.0, 0.45, [("Tuanzi Desktop Pet  ·  v1.7 桌宠家族", 18, True, ACC, PP_ALIGN.LEFT, 0, 1.0)])
txt(s, 0.82, 3.92, 6.6, 0.75,
    [("一只从表情包里掉出来、赖在你桌面上不走的", 14, False, BODY, PP_ALIGN.LEFT, 0, 1.25),
     ("糯米团子小猫。", 14, False, BODY, PP_ALIGN.LEFT, 0, 1.25)])

py = 5.10
px = 0.82
px += chip(s, px, py, "Windows · macOS 双平台") + 0.18
px += chip(s, px, py, "AI 聊天 · 心理辅导", fg=ROSE, bg=SOFT_ROSE) + 0.18
chip(s, px, py, "串门 · 礼物 · 伙伴家族", fg=RGBColor(0x3E, 0x8E, 0x6B), bg=SOFT_MINT)

s.shapes.add_picture(CAT, Inches(8.45), Inches(1.72), width=Inches(3.95))
oval(s, 8.95, 5.78, 3.0, 0.34, RGBColor(0xF5, 0xE4, 0xD2))
txt(s, 0.82, 6.30, 7.0, 0.35, [("产品介绍 · 让桌面上多一个会想你的小家伙", 11, False, MUTE, PP_ALIGN.LEFT, 0, 1.0)])

# =====================================================================
# S2 产品概述
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "01 · 产品概述", "它是什么:一只住在你桌面的小猫")

rect(s, M, 1.52, SW - 2 * M, 1.06, SOFT_ROSE, radius=0.10)
rect(s, M, 1.52, 0.09, 1.06, ROSE, radius=0.5)
txt(s, M + 0.34, 1.66, SW - 2 * M - 0.7, 0.80,
    [("「不吵不闹,你理它它就甜,你冷落它就蔫,你忘了喂它就红着脸发脾气——", 12.5, False, RGBColor(0x8A, 0x5A, 0x6A), PP_ALIGN.LEFT, 0, 1.2),
     ("但只要你点它一下,它就会弹起来,把不开心全弹没了。」", 12.5, False, RGBColor(0x8A, 0x5A, 0x6A), PP_ALIGN.LEFT, 0, 1.2)])
txt(s, M + 0.34, 2.27, 3.0, 0.26, [("—— 团子的一句话人设", 10.5, False, MUTE, PP_ALIGN.LEFT, 0, 1.0)])

feats = [
    ("陪伴", ACC, SOFT_ACC, "会饿、会跳、会闹脾气",
     ["点它弹跳、拖它溜达、摸摸呼噜", "饱食度、心情、随机小动作", "桌面上一个活生生的伙伴"]),
    ("智能", SKY, SOFT_SKY, "接入 DeepSeek 大模型",
     ["按猫设聊天,懂你的状态", "共情式心理辅导 + 小练习", "还能给礼物起名字"]),
    ("连接", MINT, SOFT_MINT, "去邻居电脑串门",
     ["局域网自动发现邻居", "跨城市用「串门暗号」互访", "客猫到访,追逐蹦跳冒爱心"]),
    ("家族", ROSE, SOFT_ROSE, "桌宠家族 v1.7",
     ["团子 + 小绿 + 大虎 + 绵绵羊", "伙伴随叫随到,三只同屏", "独立进程,存档互不串档"]),
]
cw, ch, gap = 2.93, 3.30, 0.17
for i, (name, c, soft, sub, lines) in enumerate(feats):
    x = M + i * (cw + gap)
    card(s, x, 2.86, cw, ch)
    rect(s, x, 2.86, cw, 0.10, c, radius=0.0)
    oval(s, x + 0.24, 3.14, 0.30, 0.30, c)
    txt(s, x + 0.64, 3.10, cw - 0.8, 0.40, [(name, 17, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, x + 0.24, 3.60, cw - 0.48, 0.32, [(sub, 11.5, True, c, PP_ALIGN.LEFT, 0, 1.0)])
    paras = [(ln, 10.5, False, BODY, PP_ALIGN.LEFT, 5, 1.15) for ln in lines]
    txt(s, x + 0.24, 4.02, cw - 0.48, 1.9, paras)

rect(s, M, 6.36, SW - 2 * M, 0.58, CARD, line=BORDER, radius=0.5)
stats = ["Windows + macOS 双平台", "数据纯本地存储 · 不上传", "MSI / zip 一键安装 · 单文件可跑"]
tw = sum(text_w(t, 11.5) for t in stats)
gx = (SW - tw) / 2
for t in stats:
    oval(s, gx + 0.02, 6.555, 0.20, 0.20, ACC)
    txt(s, gx + 0.30, 6.52, text_w(t, 11.5) + 0.1, 0.28, [(t, 11.5, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    gx += text_w(t, 11.5) + 1.05
footer(s, 2)

# =====================================================================
# S3 角色档案
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "02 · 角色档案", "团子是谁:角色档案")

card(s, M, 1.50, 4.70, 5.45)
card_title(s, M + 0.26, 1.74, 4.2, "基础档案", dot=ACC)
rows = [
    ("名字", "团子(Tuanzi)"),
    ("物种", "糯米团子小猫——没有骨头,软乎乎、圆滚滚"),
    ("来历", "从一张表情包里掉出来,赖在你的桌面上不走了"),
    ("年龄", "团子历 3 岁(约等于人类的小毛孩)"),
    ("身高", "约 178 像素(可按心情和拉伸变化)"),
    ("体重", "一团,无法称重,但很轻,能被风轻轻吹歪"),
]
ry = 2.24
for label, val in rows:
    txt(s, M + 0.26, ry, 0.95, 0.30, [(label, 11, True, ACC_D, PP_ALIGN.LEFT, 0, 1.0)])
    n_lines = max(1, -(-len(val) // 14))
    txt(s, M + 1.25, ry, 3.25, 0.30 * n_lines + 0.06,
        [(val, 11, False, BODY, PP_ALIGN.LEFT, 0, 1.2)])
    ry += 0.82

card(s, 5.45, 1.50, SW - M - 5.45, 1.86)
card_title(s, 5.71, 1.72, 4.0, "性格关键词", dot=ROSE)
kw = ["呆萌", "黏人", "小傲娇", "容易满足", "偶尔闹脾气"]
kx = 5.71
for k in kw:
    kx += chip(s, kx, 2.20, k, size=12, fg=ACC_D, bg=SOFT_ACC) + 0.16

card(s, 5.45, 3.52, SW - M - 5.45, 1.62)
card_title(s, 5.71, 3.74, 4.0, "口头禅", dot=SKY)
bubs = [("「喵～」", "被点时的满足"), ("「团子要吃饭饭!」", "饿了"),
        ("「陪我玩嘛……」", "委屈时"), ("「呼噜呼噜」", "平静时")]
bx = 5.71
for say, when in bubs:
    rect(s, bx, 4.22, 1.70, 0.74, SOFT_SKY, radius=0.24)
    txt(s, bx, 4.30, 1.70, 0.30, [(say, 10.5, True, RGBColor(0x2F, 0x6E, 0xA8), PP_ALIGN.CENTER, 0, 1.0)])
    txt(s, bx, 4.62, 1.70, 0.24, [(when, 8.5, False, MUTE, PP_ALIGN.CENTER, 0, 1.0)])
    bx += 1.82

card(s, 5.45, 5.30, SW - M - 5.45, 1.65)
card_title(s, 5.71, 5.52, 4.0, "喜欢 & 雷区", dot=MINT)
txt(s, 5.71, 5.98, 3.3, 0.9, [
    ("喜欢", 11, True, MINT, PP_ALIGN.LEFT, 2, 1.2),
    ("被点一下弹起来 · 被喂好吃的 · 被拖着溜达 · 屏幕亮堂", 10.5, False, BODY, PP_ALIGN.LEFT, 0, 1.2)])
txt(s, 9.35, 5.98, 3.3, 0.9, [
    ("讨厌", 11, True, ROSE, PP_ALIGN.LEFT, 2, 1.2),
    ("饿肚子(红脸催饭) · 被晾太久没人理 · 被突然猛拽", 10.5, False, BODY, PP_ALIGN.LEFT, 0, 1.2)])
footer(s, 3)

# =====================================================================
# S4 核心玩法
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "03 · 核心玩法", "核心玩法:桌面陪伴")

plays = [
    ("点击弹跳", ACC, "点一下弹起来;1.1 秒连击越弹越高,3 / 5 / 8 连击有提示,10 连击撒星星庆祝"),
    ("摸摸呼噜", ROSE, "眯眼 + 粉色爱心 + 低频呼噜,心情立刻变开心;悬停久了也会轻轻冒爱心"),
    ("拖动 & 惊吓", SKY, "拖着到处溜达看新鲜;猛拽超过 2200 px/s 会吓得发白、发抖 + 短促惊吓音"),
    ("饱食度", GOLD, "饿了整只变红、提示音催饭;喂饱冒爱心,喂太饱会「呜,好撑……」"),
    ("随机小动作", MINT, "眨眼、伸懒腰、左右张望——静置无人时也「活着」,互不打架"),
    ("心情系统", RGBColor(0x9B, 0x72, 0xE0), "开心 / 平静 / 委屈 / 饿慌,影响整体色调、气泡与小动作概率"),
    ("小账本", RGBColor(0x4A, 0x90, 0xB8), "点击 / 喂食 / 逗弄 / 惊吓 / 最高连击 / 启动次数 / 在线时长,跨重启保留"),
]
cw, ch, gap = 2.93, 2.16, 0.17
for i, (name, c, desc) in enumerate(plays):
    if i < 4:
        x = M + i * (cw + gap)
        y = 1.55
    else:
        x = M + (i - 4) * (cw + gap) + 1.62
        y = 3.88
    card(s, x, y, cw, ch)
    oval(s, x + 0.24, y + 0.26, 0.28, 0.28, c)
    txt(s, x + 0.62, y + 0.20, cw - 0.8, 0.36, [(name, 13.5, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, x + 0.24, y + 0.74, cw - 0.48, ch - 0.9, [(desc, 10.5, False, BODY, PP_ALIGN.LEFT, 0, 1.18)])

rect(s, M, 6.38, SW - 2 * M, 0.54, SOFT_GOLD, radius=0.5)
txt(s, M, 6.50, SW - 2 * M, 0.30,
    [("表现语言:挤压 · 抖动 · 色调 · 浮字——全部由代码绘制,不引入新素材", 11, True, RGBColor(0x9A, 0x6B, 0x1F), PP_ALIGN.CENTER, 0, 1.0)])
footer(s, 4)

# =====================================================================
# S5 心情系统
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "04 · 心情系统", "心情系统:四种脸谱")

moods = [
    ("开心", RGBColor(0x3F, 0xB5, 0x6B), SOFT_MINT, "刚被互动过 & 饱食度 > 75",
     "暖暖的粉调,偶尔冒小爱心,弹跳更欢"),
    ("平静", RGBColor(0x5F, 0xA8, 0xE8), SOFT_SKY, "状态正常,没人理也不饿",
     "默认呼吸,安分守己"),
    ("委屈", RGBColor(0x7A, 0x86, 0x9E), RGBColor(0xEF, 0xF1, 0xF6), "长时间没人理(> 2 分钟)且没饿",
     "淡淡蓝调,偶尔冒「…」"),
    ("饿慌", RGBColor(0xE8, 0x4C, 0x3D), SOFT_ROSE, "饱食度 < 50",
     "整只变红、周期提示音、红脸催饭"),
]
cw, gap = 2.93, 0.17
for i, (name, c, soft, trig, show) in enumerate(moods):
    x = M + i * (cw + gap)
    card(s, x, 1.55, cw, 3.85)
    rect(s, x, 1.55, cw, 0.10, c, radius=0.0)
    oval(s, x + 0.26, 1.86, 0.34, 0.34, c)
    txt(s, x + 0.72, 1.83, cw - 0.9, 0.42, [(name, 16, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    rect(s, x + 0.26, 2.42, cw - 0.52, 0.56, soft, radius=0.22)
    txt(s, x + 0.38, 2.53, cw - 0.76, 0.34, [(trig, 9.5, True, MUTE, PP_ALIGN.LEFT, 0, 1.1)])
    txt(s, x + 0.26, 3.20, cw - 0.52, 1.9, [
        ("表现", 10.5, True, c, PP_ALIGN.LEFT, 3, 1.1),
        (show, 11, False, BODY, PP_ALIGN.LEFT, 0, 1.2)])

rect(s, M, 5.66, SW - 2 * M, 0.58, CARD, line=BORDER, radius=0.5)
txt(s, M, 5.79, SW - 2 * M, 0.32,
    [("心情影响:① 整体色调微染  ② 头顶心情气泡  ③ 某些随机小动作的概率", 11.5, True, INK, PP_ALIGN.CENTER, 0, 1.0)])
footer(s, 5)

# =====================================================================
# S6 AI 聊天与心理辅导
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "05 · AI 聊天与心理辅导", "AI 聊天与心理辅导")

cols = [
    ("AI 聊天 · v1.3", SKY, SOFT_SKY, [
        "人设回复:接 DeepSeek API(OpenAI 兼容),按「团子」猫设说话",
        "短句风格:1~2 句、60 字内,会用口头禅,可撒娇傲娇但永远喜欢主人",
        "状态上下文:附带时间段 + 饱食度 + 心情——饿了真的会喊「团子要吃饭饭!」",
        "展示方式:回复冒在头顶气泡,约 10 秒;聊天窗口日志保留全文",
        "记忆范围:只记本次运行,关掉就忘掉(符合小毛孩人设)",
    ]),
    ("心理辅导模式 · v1.4", ROSE, SOFT_ROSE, [
        "共情倾听:不评判、不贴标签、不说教、不急着给建议",
        "小练习:4-7-8 呼吸 / 5-4-3-2-1 感官聚焦 / 渐进式肌肉放松,一次只给一个",
        "危机安全网:察觉严重信号 → 温柔认真地建议求助专业帮助,不诊断、不写医嘱",
        "心情日记:每轮倾诉自动记录(原话 + 回复 + 时间),最多 500 条,本地回看",
        "上下文隔离:聊天 / 辅导各用各的历史,切换不串味",
    ]),
]
for i, (name, c, soft, items) in enumerate(cols):
    x = M + i * (6.16 + 0.17)
    card(s, x, 1.55, 6.16, 4.28)
    rect(s, x, 1.55, 6.16, 0.10, c, radius=0.0)
    card_title(s, x + 0.28, 1.82, 5.6, name, color=c, dot=c)
    paras = []
    for it in items:
        paras.append((it, 10.8, False, BODY, PP_ALIGN.LEFT, 7, 1.18))
    txt(s, x + 0.28, 2.40, 5.62, 3.3, paras)

rect(s, M, 6.08, SW - 2 * M, 0.66, SOFT_ROSE, radius=0.16)
txt(s, M, 6.22, SW - 2 * M, 0.4,
    [("边界声明:AI 辅导不能替代专业心理咨询;持续困扰请拨打全国心理援助热线 12356",
      11.5, True, RGBColor(0xB0, 0x4A, 0x63), PP_ALIGN.CENTER, 0, 1.0)])
footer(s, 6)

# =====================================================================
# S7 串门
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "06 · 串门社交", "串门:去邻居家玩")

cols = [
    ("局域网串门 · v1.5", MINT, SOFT_MINT, [
        "自动发现:UDP 45678 每 3 秒广播自我介绍,离线 12 秒自动消失",
        "到访协议:TCP 45679 换行 JSON:visit / welcome / refuse / leave / bye",
        "客猫表演:从屏幕边跳进来,染上对方毛色 + 头顶名牌,追逐、蹦跳、碰碰冒爱心",
        "做客规则:一次接待一位,默认陪玩 60 秒;出门留「去 xxx 家串门啦」小门牌,可提前回家",
    ]),
    ("跨城市串门 · v1.6", GOLD, SOFT_GOLD, [
        "一句话:双方填同一个「串门暗号」(如 MIAO88)",
        "通道:经公共 MQTT broker(broker.emqx.io)互相发现,流程与局域网一致",
        "最小传输:只传「来玩啦 / 回家」控制消息,动画全部本地渲染",
        "记忆:暗号跨重启记住;「退出暗号房间」可随时退出",
    ]),
]
for i, (name, c, soft, items) in enumerate(cols):
    x = M + i * (6.16 + 0.17)
    card(s, x, 1.55, 6.16, 3.95)
    rect(s, x, 1.55, 6.16, 0.10, c, radius=0.0)
    card_title(s, x + 0.28, 1.82, 5.6, name, color=c, dot=c)
    paras = [(it, 10.8, False, BODY, PP_ALIGN.LEFT, 8, 1.18) for it in items]
    txt(s, x + 0.28, 2.42, 5.62, 3.0, paras)

rect(s, M, 5.72, SW - 2 * M, 0.66, SOFT_GOLD, radius=0.16)
txt(s, M, 5.86, SW - 2 * M, 0.4,
    [("安全边界:串门协议无鉴权、仅限可信网络;跨城市只传「来玩啦 / 回家」控制消息,不含任何隐私内容",
      11.5, True, RGBColor(0x9A, 0x6B, 0x1F), PP_ALIGN.CENTER, 0, 1.0)])
footer(s, 7)

# =====================================================================
# S8 礼物
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "07 · 礼物系统", "礼物:收下你亲手画的礼物")

steps = [
    ("01", "画", "24 色画板,撤销 / 清除;整块画板由 PIL 合成,随手涂鸦"),
    ("02", "识别", "本地形状识别:连通域 + RDP 轮廓顶点 + 圆润度 + 对称度"),
    ("03", "起名", "把「形状 + 颜色」交给 DeepSeek,团子以猫设猜名字并收下;离线用本地模板兜底"),
    ("04", "收藏", "礼物舱画廊 3×4 翻页;PNG + gifts.json 本地保存"),
]
cw, gap = 2.78, 0.32
x0 = (SW - (4 * cw + 3 * gap)) / 2
for i, (num, name, desc) in enumerate(steps):
    x = x0 + i * (cw + gap)
    card(s, x, 1.55, cw, 2.42)
    oval(s, x + 0.22, 1.79, 0.42, 0.42, ACC)
    txt(s, x + 0.22, 1.86, 0.42, 0.28, [(num, 11, True, WHITE, PP_ALIGN.CENTER, 0, 1.0)])
    txt(s, x + 0.74, 1.80, cw - 0.9, 0.40, [(name, 14, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, x + 0.22, 2.34, cw - 0.44, 1.5, [(desc, 10.5, False, BODY, PP_ALIGN.LEFT, 0, 1.18)])
    if i < 3:
        ar = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                Inches(x + cw + 0.03), Inches(2.55), Inches(0.26), Inches(0.30))
        ar.fill.solid()
        ar.fill.fore_color.rgb = RGBColor(0xF0, 0xC9, 0xA8)
        ar.line.fill.background()
        ar.shadow.inherit = False

txt(s, x0, 4.28, 6.0, 0.30, [("24 色画板 · 从基础色随手涂鸦", 10.5, True, MUTE, PP_ALIGN.LEFT, 0, 1.0)])
ssz, sgap = 0.34, 0.1575
sx = (SW - (24 * ssz + 23 * sgap)) / 2
for i, (name, rgb) in enumerate(PALETTE):
    x = sx + i * (ssz + sgap)
    rect(s, x, 4.62, ssz, ssz, RGBColor(*rgb), line=RGBColor(0xD8, 0xCD, 0xBF), radius=0.18, line_w=0.75)

cats = ["圆", "方", "三角", "星星", "爱心", "长条", "糖果", "涂鸦", "主色"]
cx = 0.0
gx = None
total = sum(text_w(c, 11.5) + 0.30 for c in cats) + 0.12 * (len(cats) - 1)
gx = (SW - total) / 2
for c in cats:
    w = text_w(c, 11.5) + 0.30
    rect(s, gx, 5.36, w, 0.46, CARD, line=BORDER, radius=0.5)
    txt(s, gx, 5.44, w, 0.30, [(c, 11.5, True, ACC_D, PP_ALIGN.CENTER, 0, 1.0)])
    gx += w + 0.12

rect(s, M, 6.18, SW - 2 * M, 0.66, SOFT_GOLD, radius=0.16)
txt(s, M, 6.32, SW - 2 * M, 0.4,
    [("识别结果 → 团子的礼物舱:画过的每一笔都值得收藏;画廊可翻页回看",
      11.5, True, RGBColor(0x9A, 0x6B, 0x1F), PP_ALIGN.CENTER, 0, 1.0)])
footer(s, 8)

# =====================================================================
# S9 伙伴家族
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "08 · 伙伴家族", "伙伴家族:三只同屏")

txt(s, M, 1.42, SW - 2 * M, 0.32,
    [("团子不再独居——右键「伙伴」把朋友叫到桌面,三只同屏共存、独立进程、互不串档", 12.5, True, BODY, PP_ALIGN.LEFT, 0, 1.0)])

fam = [
    ("团子", "糯米团子小猫 · 本家", ACC, SOFT_ACC, 2.62, [
        "点击弹跳 / 心情系统", "AI 聊天 / 心理辅导", "串门 / 礼物"]),
    ("小绿", "绿色小恐龙", MINT, SOFT_MINT, 3.00, [
        "圆脑袋、红围巾、三块尾板", "走动、拎起下落", "吃桌面金币,每颗长大 10%"]),
    ("大虎", "虎式坦克(超级坦克同人)", RGBColor(0x6B, 0x7F, 0x9E), RGBColor(0xEC, 0xF1, 0xF7), 3.00, [
        "主炮开火,独立炮弹窗口", "吸收 3 颗能量星变大", "与小绿一套换肤代码"]),
]
x = 0.63
for i, (name, sub, c, soft, w, lines) in enumerate(fam):
    card(s, x, 1.85, w, 4.45)
    rect(s, x, 1.85, w, 0.10, c, radius=0.0)
    oval(s, x + 0.24, 2.14, 0.30, 0.30, c)
    txt(s, x + 0.62, 2.10, w - 0.8, 0.38, [(name, 16, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, x + 0.24, 2.56, w - 0.48, 0.30, [(sub, 11, True, c, PP_ALIGN.LEFT, 0, 1.0)])
    paras = [(("· " + ln), 10.5, False, BODY, PP_ALIGN.LEFT, 6, 1.2) for ln in lines]
    txt(s, x + 0.24, 3.02, w - 0.48, 1.6, paras)
    x += w + 0.17

# 绵绵羊卡(带截图)
card(s, x, 1.85, 3.00, 4.45)
rect(s, x, 1.85, 3.00, 0.10, ROSE, radius=0.0)
oval(s, x + 0.24, 2.14, 0.30, 0.30, ROSE)
txt(s, x + 0.62, 2.10, 2.2, 0.38, [("绵绵羊", 16, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
txt(s, x + 0.24, 2.56, 2.6, 0.30, [("macOS 专用(Swift + Web)", 10.5, True, ROSE, PP_ALIGN.LEFT, 0, 1.0)])
s.shapes.add_picture(SHEEP, Inches(x + 0.24), Inches(3.00), width=Inches(1.55))
txt(s, x + 1.92, 3.06, 0.95, 1.6,
    [("8 秒「咩」一次", 9.5, False, BODY, PP_ALIGN.LEFT, 4, 1.15),
     ("饱食 / 清洁状态条", 9.5, False, BODY, PP_ALIGN.LEFT, 4, 1.15),
     ("礼物盒 / 跳舞 / 串门", 9.5, False, BODY, PP_ALIGN.LEFT, 4, 1.15),
     ("手机扫码同步", 9.5, False, BODY, PP_ALIGN.LEFT, 0, 1.15)])

rect(s, M, 6.48, SW - 2 * M, 0.48, CARD, line=BORDER, radius=0.5)
txt(s, M, 6.59, SW - 2 * M, 0.30,
    [("「伙伴小屋.bat」全家齐出 / 伙伴们都回家;退出团子不影响伙伴", 11, True, INK, PP_ALIGN.CENTER, 0, 1.0)])
footer(s, 9)

# =====================================================================
# S10 技术架构
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "09 · 技术架构", "技术架构:双平台一套内核")

card(s, M, 1.50, 6.05, 5.42)
card_title(s, M + 0.26, 1.74, 5.4, "分层架构", dot=ACC)
stack = [
    ("平台层 · Windows", "纯 Win32 + UpdateLayeredWindow 分层窗口,逐像素点击穿透,依赖只需 Pillow"),
    ("平台层 · macOS", "PyQt6 透明无边框窗口,隐藏 Dock 图标,不抢键盘焦点"),
    ("共享模块", "pet_gift.py 礼物 / pet_net.py 串门——两个平台同一套实现"),
    ("AI 层", "DeepSeek API(OpenAI 兼容):聊天 / 心理辅导 / 礼物起名"),
    ("存储层", "%APPDATA%\\DeskCatPet 与 ~/Library/…:state / ai / journal / gifts,全部本地"),
]
sy = 2.22
for i, (t, d) in enumerate(stack):
    rect(s, M + 0.26, sy, 5.53, 0.88, RGBColor(0xFA, 0xF6, 0xEF), line=BORDER, radius=0.12)
    oval(s, M + 0.42, sy + 0.28, 0.32, 0.32, ACC)
    txt(s, M + 0.42, sy + 0.31, 0.32, 0.26, [(str(i + 1), 11, True, WHITE, PP_ALIGN.CENTER, 0, 1.0)])
    txt(s, M + 0.88, sy + 0.12, 4.8, 0.28, [(t, 11.5, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, M + 0.88, sy + 0.40, 4.85, 0.42, [(d, 9.5, False, BODY, PP_ALIGN.LEFT, 0, 1.1)])
    sy += 1.00

card(s, 6.78, 1.50, SW - M - 6.78, 5.42)
card_title(s, 7.04, 1.74, 4.0, "工程亮点", dot=MINT)
hl = [
    ("依赖极简", "Windows 版只需 Pillow,单文件即可运行"),
    ("程序化美术", "造型、动画全部代码绘制,换肤只换一张 cat.png"),
    ("伙伴换肤", "小绿 / 大虎一套代码 + 皮肤注册表,互不串档"),
    ("打包自动化", "MSI / PyInstaller / dmg / GitHub Actions 云端构建"),
    ("可测可验", "状态机与渲染分离,共享模块跨平台复用"),
]
hy = 2.22
for i, (t, d) in enumerate(hl):
    rect(s, 7.04, hy, 5.31, 0.88, RGBColor(0xFA, 0xF6, 0xEF), line=BORDER, radius=0.12)
    oval(s, 7.20, hy + 0.28, 0.32, 0.32, MINT)
    txt(s, 7.20, hy + 0.31, 0.32, 0.26, [(str(i + 1), 11, True, WHITE, PP_ALIGN.CENTER, 0, 1.0)])
    txt(s, 7.66, hy + 0.12, 4.5, 0.28, [(t, 11.5, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, 7.66, hy + 0.40, 4.6, 0.42, [(d, 9.5, False, BODY, PP_ALIGN.LEFT, 0, 1.1)])
    hy += 1.00
footer(s, 10)

# =====================================================================
# S11 隐私与安全
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "10 · 隐私与安全", "隐私与安全:安心养猫")

rows = [
    ("数据本地化", "聊天记录仅本次运行内存;心情日记 / 礼物 / AI Key 只存本机,不上传"),
    ("网络最小化", "跨城市串门只传「来玩啦 / 回家」控制消息,不含聊天、日记等任何隐私内容"),
    ("用户可控", "右键即可「忘记 AI Key」「退出暗号房间」;提示音一键静音"),
    ("安全边界", "串门协议无鉴权、仅限可信局域网;串门暗号与邀请码勿公开分享"),
    ("AI 边界", "AI 辅导不能替代专业心理咨询;危机时刻温柔提示 12356 心理援助热线"),
]
ry = 1.62
for i, (t, d) in enumerate(rows):
    card(s, M, ry, SW - 2 * M, 0.84)
    oval(s, M + 0.24, ry + 0.22, 0.40, 0.40, ACC)
    txt(s, M + 0.24, ry + 0.275, 0.40, 0.28, [(str(i + 1), 12, True, WHITE, PP_ALIGN.CENTER, 0, 1.0)])
    txt(s, M + 0.84, ry + 0.12, 2.4, 0.30, [(t, 12.5, True, INK, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, M + 0.84, ry + 0.44, SW - 2 * M - 1.2, 0.32, [(d, 10, False, BODY, PP_ALIGN.LEFT, 0, 1.0)])
    ry += 0.96
footer(s, 11)

# =====================================================================
# S12 版本历程
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
kicker(s, "11 · 版本历程", "版本历程:从一只猫到一个家族")

hist = [
    ("v1.0–1.1", "本体", "点击弹跳 · 拖动 · 饱食度 · 存档"),
    ("v1.2", "手感", "摸摸呼噜 · 猛拽惊吓 · 连击弹跳 · 小账本"),
    ("v1.3", "AI 聊天", "DeepSeek 人设回复 + 状态上下文,头顶气泡"),
    ("v1.4", "心理辅导", "共情倾听 · 呼吸 / 感官小练习 · 心情日记"),
    ("v1.5", "串门 & 礼物", "局域网串门 · 24 色画板 · 形状识别 · AI 起名"),
    ("v1.6", "跨城市串门", "MQTT 暗号房间,异地点对点互访"),
    ("v1.7", "伙伴家族", "小绿 · 大虎 · 绵绵羊,三只同屏共存"),
]
rect(s, 1.44, 1.78, 0.018, 4.95, RGBColor(0xF0, 0xD9, 0xC3), radius=0.5)
ry = 1.62
for i, (ver, tag, desc) in enumerate(hist):
    if i % 2 == 0:
        rect(s, 2.02, ry, 10.7, 0.62, RGBColor(0xFF, 0xFD, 0xF9), line=BORDER, radius=0.16)
    oval(s, 1.36, ry + 0.185, 0.18, 0.18, ACC)
    rect(s, 0.72, ry + 0.10, 0.70, 0.34, SOFT_ACC, radius=0.5)
    txt(s, 0.72, ry + 0.145, 0.70, 0.26, [(ver, 9.5, True, ACC_D, PP_ALIGN.CENTER, 0, 1.0)])
    txt(s, 2.22, ry + 0.075, 1.55, 0.30, [(tag, 11.5, True, ACC_D, PP_ALIGN.LEFT, 0, 1.0)])
    txt(s, 3.86, ry + 0.085, 8.6, 0.30, [(desc, 11, False, BODY, PP_ALIGN.LEFT, 0, 1.0)])
    ry += 0.72
footer(s, 12)

# =====================================================================
# S13 结束页
# =====================================================================
s = prs.slides.add_slide(BLANK)
bg(s)
oval(s, 2.0, -2.2, 5.0, 5.0, RGBColor(0xFF, 0xEA, 0xD8))
oval(s, 9.8, 5.6, 4.6, 4.6, RGBColor(0xFD, 0xEE, 0xF1))

s.shapes.add_picture(CAT, Inches(5.52), Inches(0.85), width=Inches(2.30))
oval(s, 5.92, 3.24, 1.5, 0.18, RGBColor(0xF5, 0xE4, 0xD2))
txt(s, 1.0, 3.62, SW - 2.0, 0.75, [("让团子住进你的桌面", 36, True, INK, PP_ALIGN.CENTER, 0, 1.0)])
txt(s, 1.0, 4.42, SW - 2.0, 0.40, [("不吵不闹的陪伴,一点就甜的开心", 14, False, BODY, PP_ALIGN.CENTER, 0, 1.0)])

pill_w = sum(text_w(t, 11.5) + 0.30 for t in ["Windows 安装包(MSI)", "macOS 构建脚本 + dmg", "伙伴小屋全家桶"]) + 0.36
px = (SW - pill_w) / 2
for t in ["Windows 安装包(MSI)", "macOS 构建脚本 + dmg", "伙伴小屋全家桶"]:
    w = text_w(t, 11.5) + 0.30
    rect(s, px, 5.12, w, 0.46, SOFT_ACC, radius=0.5)
    txt(s, px, 5.20, w, 0.30, [(t, 11.5, True, ACC_D, PP_ALIGN.CENTER, 0, 1.0)])
    px += w + 0.18

txt(s, 1.0, 6.30, SW - 2.0, 0.40, [("谢谢观看 · 欢迎把团子带回家", 13, True, MUTE, PP_ALIGN.CENTER, 0, 1.0)])

prs.save(OUT)
print("saved:", OUT, "slides:", len(prs.slides._sldIdLst))
