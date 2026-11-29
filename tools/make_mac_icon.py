"""生成 macOS 应用图标 assets/icon_1024.png
macOS 的 App 图标不是裸图，而是一个「圆角方块(squircle) + 内容」的图形。
这里画一个浅色圆角底 + 猫咪，落在 Dock / Finder 里才像原生应用。
"""
import os
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE = 1024
# macOS Big Sur+ 图标网格：1024 画布里内容约 824px，圆角半径约 185
INSET = int(SIZE * 0.098)
RADIUS = int(SIZE * 0.225)
SS = 4  # 超采样倍率，让圆角和阴影平滑


def rounded_mask(size, radius):
    m = Image.new("L", (size * SS, size * SS), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, size * SS - 1, size * SS - 1],
                        radius=radius * SS, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def main():
    src = Image.open(os.path.join(ROOT, "assets", "cat.png")).convert("RGBA")
    cat = src.crop(src.getbbox())

    body = SIZE - INSET * 2          # 内容方块边长

    # 1) 背景：暖白渐变
    bg = Image.new("RGBA", (body, body), (255, 255, 255, 255))
    px = bg.load()
    for y in range(body):
        t = y / max(1, body - 1)
        c = (int(255 - 10 * t), int(253 - 12 * t), int(248 - 14 * t), 255)
        for x in range(body):
            px[x, y] = c

    # 2) 猫咪：占内容区约 74% 高，略偏下，留出上方呼吸空间
    target_h = int(body * 0.74)
    ratio = target_h / cat.height
    cat = cat.resize((max(8, int(cat.width * ratio)), target_h), Image.LANCZOS)
    cat = cat.filter(ImageFilter.UnsharpMask(radius=2, percent=55, threshold=2))
    cx = (body - cat.width) // 2
    cy = body - target_h - int(body * 0.10)

    # 2b) 柔和投影
    shadow = Image.new("RGBA", (body, body), (0, 0, 0, 0))
    sh = Image.new("RGBA", cat.size, (60, 50, 42, 90))
    mask = cat.split()[3].point(lambda v: int(v * 0.35))
    shadow.paste(sh, (cx, cy + int(body * 0.02)), mask)
    shadow = shadow.filter(ImageFilter.GaussianBlur(body * 0.018))
    bg.alpha_composite(shadow)
    bg.alpha_composite(cat, (cx, cy))

    # 3) 圆角裁切
    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon.paste(bg, (INSET, INSET), rounded_mask(body, RADIUS))

    out = os.path.join(ROOT, "assets", "icon_1024.png")
    icon.save(out)
    print("saved", out, icon.size, os.path.getsize(out), "bytes")

    # 附带一张小图方便预览
    icon.resize((256, 256), Image.LANCZOS).save(
        os.path.join(ROOT, "tools", "icon_mac_preview.png"))


if __name__ == "__main__":
    main()
