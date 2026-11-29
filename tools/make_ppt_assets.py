"""生成 PPT 用的桌宠状态图（2x 分辨率、透明背景）

用法：python tools/make_ppt_assets.py <输出目录>
"""
import os
import sys

# pet_mac.py 被收进了 tuanzi_mac.zip，此处从解包目录导入
HERE = r"C:/Users/86136/AppData/Local/Temp/tuanzi_mac"
sys.path.insert(0, HERE)

import pet_mac as pm  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "ppt_assets")
os.makedirs(OUT, exist_ok=True)


def crop_to_content(img, pad=6):
    bbox = img.split()[3].getbbox()
    if not bbox:
        return img
    l, t, r, b = bbox
    return img.crop((max(0, l - pad), max(0, t - pad),
                     min(img.width, r + pad), min(img.height, b + pad)))


def fresh_core(satiety, hover=False):
    pm.S = 2.0                     # 二倍渲染，贴进 PPT 不糊
    core = pm.PetCore(quiet=True)
    core.hint_until = 0.0          # 不要气泡
    core.satiety = satiety
    core.hover = hover
    core._t0 = pm.time.time()      # 从静止相位开始，呼吸幅度最小
    return core


# 1) 正常状态
core = fresh_core(82)
img = core.render()
crop_to_content(img).save(os.path.join(OUT, "pet_normal.png"))
print("pet_normal", img.size)

# 2) 饥饿：变红 + 进度条
core = fresh_core(18, hover=True)
core._t0 = pm.time.time() - 0.46   # 让红色呼吸停在较明显的位置
img = core.render()
crop_to_content(img).save(os.path.join(OUT, "pet_hungry.png"))
print("pet_hungry", img.size)

# 3) 跳到半空：拉长 + 影子变小
core = fresh_core(82)
core.jump()
for _ in range(9):
    core._last_t -= 0.028
    core.tick()
img = core.render()
crop_to_content(img).save(os.path.join(OUT, "pet_jump.png"))
print("pet_jump", img.size, "hop=%.1f" % core.hop)
