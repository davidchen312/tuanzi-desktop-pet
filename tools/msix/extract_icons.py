# -*- coding: utf-8 -*-
"""从旧版 MSIX 提取商店图标到 tools/msix/assets（一次性准备）。

用法：
    python tools/msix/extract_icons.py <旧版.msix>
"""
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
ICONS = ("Assets/StoreLogo.png", "Assets/Square44x44Logo.png",
         "Assets/Square150x150Logo.png")


def main(argv):
    src = argv[0] if argv else r"C:\Users\86136\WorkBuddy\web\desktop-pet_设定扩展\TuanziPet-1.6.4-x64.msix"
    if not os.path.isfile(src):
        raise SystemExit("找不到旧包: %s" % src)
    os.makedirs(ASSETS, exist_ok=True)
    with zipfile.ZipFile(src) as z:
        for name in ICONS:
            data = z.read(name)
            out = os.path.join(ASSETS, os.path.basename(name))
            with open(out, "wb") as f:
                f.write(data)
            print("  -> %s (%d bytes)" % (out, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
