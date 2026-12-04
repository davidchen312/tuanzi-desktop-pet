# -*- mode: python ; coding: utf-8 -*-
# 伙伴桌宠（小绿 / 大虎）打包配置：--onedir 目录版。
# 构建产出 dist\伙伴桌宠\伙伴桌宠.exe + dist\伙伴桌宠\伙伴_internal\。
# 把 exe 复制为 小绿.exe / 大虎.exe（内容相同，皮肤由 --skin 或 exe 名决定），
# 与 伙伴_internal 一起放进团子安装目录，团子右键「伙伴」即可召唤。
# 构建命令：python -m PyInstaller --noconfirm --clean 伙伴桌宠.spec

a = Analysis(
    ['partners/main.pyw'],
    pathex=['partners'],
    binaries=[],
    datas=[('partners/assets/xiaomao.png', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='伙伴桌宠',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    contents_directory='伙伴_internal',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='伙伴桌宠',
)
