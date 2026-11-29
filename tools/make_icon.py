"""从猫图生成应用图标 app.ico"""
from PIL import Image, ImageFilter
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = Image.open(os.path.join(ROOT, "assets", "cat.png")).convert("RGBA")

bbox = src.getbbox()
cat = src.crop(bbox)

# 补成正方形并留边
side = int(max(cat.size) * 1.16)
canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
canvas.alpha_composite(cat, ((side - cat.width) // 2, (side - cat.height) // 2))

big = canvas.resize((512, 512), Image.LANCZOS)
big = big.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
out = os.path.join(ROOT, "app.ico")
big.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                     (128, 128), (256, 256)])
print("saved", out, os.path.getsize(out))
big.save(os.path.join(ROOT, "tools", "icon_preview.png"))
