# -*- coding: utf-8 -*-
"""build_msix.py —— 用 Windows SDK 工具打包并签名 MSIX（团子桌宠）。

工具来源：NuGet 包 Microsoft.Windows.SDK.BuildTools（无需安装完整 SDK、
无需管理员），已解压到本目录 sdktools/。流程：

  1. 暂存 payload：pet.exe（=团子桌宠.exe）、_internal、小绿.exe、大虎.exe、
     伙伴_internal、Readme.txt（=使用说明.txt）、Assets 图标、AppxManifest.xml
  2. makeappx pack /d 暂存目录 /p 输出.msix   → 自动生成 Content_Types / BlockMap
  3. signtool  sign /fd SHA256 /sha1 证书指纹 /s My  → 生成规范的 AppxSignature.p7x
  4. （可选）Add-AppxPackage 安装验证

用法：
    python tools/msix/build_msix.py [输出.msix]
    环境变量 TUANZIPET_CERT_THUMB 可覆盖签名证书指纹（默认 CN=TuanziPet）。
"""

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))  # 项目根目录
SDK = os.path.join(HERE, "sdktools")
ASSETS = os.path.join(HERE, "assets")
KEYS = os.path.join(HERE, "keys")
MAKEAPPX = os.path.join(SDK, "makeappx.exe")
JSIGN_JAR = os.path.join(HERE, "jsign-7.6.jar")
JSIGN_JAVA = os.environ.get("TUANZIPET_JAVA", "java")
KEY_PFX = os.path.join(KEYS, "TuanziPet.pfx")
KEY_PASS = os.environ.get("TUANZIPET_KEY_PASS", "temp123")
KEY_ALIAS = os.environ.get(
    "TUANZIPET_KEY_ALIAS", "te-6d2ec007-6ae9-4e52-b79a-53865f09c1b7")
CERT_THUMB = os.environ.get("TUANZIPET_CERT_THUMB",
                            "E5B796A37A2405AD2CF1B81C4F55BA00EEA0F591")
VERSION = "1.7.5"
ARCH = "x64"
OUT_DEFAULT = os.path.join(ROOT, "TuanziPet-%s-%s.msix" % (VERSION, ARCH))

MANIFEST = r"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
         xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
         xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
         IgnorableNamespaces="rescap">
  <Identity Name="David312.TuanziPet" Publisher="CN=TuanziPet" Version="{ver}.0" ProcessorArchitecture="{arch}" />
  <Properties>
    <DisplayName>团子桌宠</DisplayName>
    <PublisherDisplayName>TuanziPet</PublisherDisplayName>
    <Description>团子 · 桌面猫猫桌宠 v{ver}：AI 聊天 / 心理辅导 / 串门 / 画礼物 / 伙伴家族（小绿 + 大虎）</Description>
    <Logo>Assets\StoreLogo.png</Logo>
  </Properties>
  <Resources>
    <Resource Language="zh-CN" />
  </Resources>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Applications>
    <Application Id="TuanziPet" Executable="pet.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="团子桌宠" Description="桌面猫猫桌宠"
                          Square150x150Logo="Assets\Square150x150Logo.png"
                          Square44x44Logo="Assets\Square44x44Logo.png"
                          BackgroundColor="transparent" />
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
    <Capability Name="internetClient" />
    <Capability Name="privateNetworkClientServer" />
  </Capabilities>
</Package>
"""


def log(msg):
    print("[build_msix] " + msg)


def run(cmd, cwd=None):
    log("  > " + " ".join(cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=600)
    if r.returncode != 0:
        out = (r.stdout or b"") + (r.stderr or b"")
        raise RuntimeError("命令失败(%d): %s" %
                           (r.returncode, out.decode("mbcs", "replace")[:600]))
    return r.stdout.decode("mbcs", "replace")


def main(argv):
    out = argv[0] if len(argv) > 0 else OUT_DEFAULT
    if not os.path.isfile(MAKEAPPX):
        raise SystemExit(
            "缺少 %s。请先从 NuGet 下载 Microsoft.Windows.SDK.BuildTools "
            "并把 x64 目录解压到 tools/msix/sdktools/。" % SDK)
    if not os.path.isfile(JSIGN_JAR):
        raise SystemExit("缺少 jsign，请从 github.com/ebourg/jsign/releases "
                         "下载 jsign-7.6.jar 放到 tools/msix/。")
    if not os.path.isfile(KEY_PFX):
        raise SystemExit(
            "缺少签名证书 %s。请先在 PowerShell 里导出：\n"
            "  $c = Get-ChildItem Cert:\\CurrentUser\\My\\%s\n"
            "  [IO.File]::WriteAllBytes('tools/msix/keys/TuanziPet.pfx', "
            "$c.Export('Pfx', '%s'))" % (KEY_PFX, CERT_THUMB, KEY_PASS))

    stage = os.path.join(os.environ.get("TEMP", "."), "tuanzipet_msix_stage")
    if os.path.isdir(stage):
        shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)

    log("项目根目录: %s" % ROOT)
    log("签名证书指纹: %s" % CERT_THUMB)

    # ---- 1. payload ----
    def put(rel, src):
        dst = os.path.join(stage, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)

    put("pet.exe", os.path.join(ROOT, "团子桌宠.exe"))
    put("小绿.exe", os.path.join(ROOT, "小绿.exe"))
    put("大虎.exe", os.path.join(ROOT, "大虎.exe"))
    put("小耄.exe", os.path.join(ROOT, "小耄.exe"))
    put("Readme.txt", os.path.join(ROOT, "使用说明.txt"))
    for icon in ("StoreLogo.png", "Square44x44Logo.png", "Square150x150Logo.png"):
        put("Assets/" + icon, os.path.join(ASSETS, icon))
    for base in ("_internal", "伙伴_internal"):
        root_dir = os.path.join(ROOT, base)
        for dirpath, _dirnames, filenames in os.walk(root_dir):
            for fn in filenames:
                src = os.path.join(dirpath, fn)
                rel = os.path.relpath(src, os.path.join(ROOT))
                put(rel, src)
    with open(os.path.join(stage, "AppxManifest.xml"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write(MANIFEST.format(ver=VERSION, arch=ARCH))

    # ---- 2. makeappx pack ----
    log("makeappx pack …")
    run([MAKEAPPX, "pack", "/d", stage, "/p", out, "/o"])

    # ---- 3. jsign 签名（AppxSignature.p7x）----
    log("jsign sign …")
    run([JSIGN_JAVA, "-jar", JSIGN_JAR,
         "--storetype", "PKCS12",
         "--keystore", KEY_PFX,
         "--storepass", KEY_PASS,
         "--alias", KEY_ALIAS,
         "--alg", "SHA-256",
         out])

    shutil.rmtree(stage, ignore_errors=True)
    log("完成: %s (%.1f MB)" % (out, os.path.getsize(out) / 1048576))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
