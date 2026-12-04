# -*- coding: utf-8 -*-
"""校验生成的 PPTX:形状边界、文本溢出启发式、图片存在性。"""


def units(text):
    """按全角=1、拉丁≈0.56 估算宽度单位。"""
    u = 0.0
    for ch in text:
        if ord(ch) > 0x2E80:
            u += 1.0
        elif ch == ' ':
            u += 0.28
        else:
            u += 0.56
    return u


from pptx import Presentation
from pptx.util import Emu

PATH = r"C:\Users\86136\WorkBuddy\desktop-pet\团子桌宠_产品介绍.pptx"
prs = Presentation(PATH)
SW, SH = prs.slide_width, prs.slide_height
EPS = Emu(91440)  # 0.1in 容差

issues = []
for si, slide in enumerate(prs.slides, 1):
    for shp in slide.shapes:
        try:
            l, t, w, h = shp.left, shp.top, shp.width, shp.height
        except Exception:
            continue
        if l is None:
            continue
        if l < -EPS or t < -EPS or l + w > SW + EPS or t + h > SH + EPS:
            # 封面与结束页的装饰圆允许出血
            if si in (1, 13):
                continue
            issues.append("S%d %s out of bounds: L=%.2f T=%.2f R=%.2f B=%.2f"
                          % (si, shp.shape_type, l / 914400, t / 914400,
                             (l + w) / 914400, (t + h) / 914400))
        if shp.has_text_frame and w and h:
            text = shp.text_frame.text
            if not text.strip():
                continue
            # 估算所需高度
            tf = shp.text_frame
            mh = (tf.margin_top + tf.margin_bottom) / 914400
            mw = (tf.margin_left + tf.margin_right) / 914400
            need = mh
            for p in tf.paragraphs:
                size = max((r.font.size.pt if r.font.size else 12) for r in p.runs) if p.runs else 12
                ls = p.line_spacing if isinstance(p.line_spacing, float) else 1.15
                cpl = max(4, int((w / 914400 - mw) * 72 / size))
                # 按字符宽度单位折行
                lines = 1
                acc = 0.0
                for ch in p.text:
                    u = 1.0 if ord(ch) > 0x2E80 else (0.28 if ch == ' ' else 0.56)
                    if acc + u > cpl:
                        lines += 1
                        acc = u
                    else:
                        acc += u
                need += lines * size * 1.25 * ls / 72 + (p.space_after.pt if p.space_after else 0) / 72
            if need > h / 914400 + 0.06:
                issues.append("S%d possible overflow: box H=%.2f need~%.2f text=%r"
                              % (si, h / 914400, need, text[:24]))

print("slides:", len(prs.slides._sldIdLst))
if issues:
    print("ISSUES:")
    for it in issues:
        print(" -", it)
else:
    print("no issues")

# 图片检查
pics = 0
for si, slide in enumerate(prs.slides, 1):
    for shp in slide.shapes:
        if shp.shape_type == 13:  # PICTURE
            pics += 1
            print("S%d picture: %s" % (si, shp.image.filename))
print("pictures:", pics)
