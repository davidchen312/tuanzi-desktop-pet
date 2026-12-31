# ---------------------------------------------------------------
#  Windows 构建脚本（单一真相源）
#
#  为什么抽成脚本而不是把步骤写在 workflow 里：
#
#  1) **本地能跑** —— macOS 版的 build_mac.sh 就是这个思路，
#     改构建流程时不用先推上去再等 CI。
#  2) **workflow 变短** —— build-windows.yml 里那一大段 pwsh
#     挪到这里，YAML 只剩下「调脚本」和「发布」两件事。
#  3) **跨仓库调用不受影响** —— macOS 仓库通过 workflow_call
#     调用本仓库的 build-windows.yml，两边的构建逻辑仍是这一份。
#
#  用法（必须在 Windows 上跑）：
#     pwsh -File tools\build_windows.ps1
#
#  环境变量：
#     APP_VERSION          版本号（一般由 workflow 注入）
#     WIN_CERT_P12_BASE64  签名证书 .pfx 的 base64（可选，不给就跳过签名）
#     WIN_CERT_PASSWORD    证书密码
# ---------------------------------------------------------------

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function info($m) { Write-Host "==> $m" -ForegroundColor Cyan }
function ok($m)   { Write-Host "    [OK] $m" -ForegroundColor Green }
function warn($m) { Write-Host "    [!] $m" -ForegroundColor Yellow }
function die($m)  { Write-Host "[x] $m" -ForegroundColor Red; exit 1 }

if (-not $env:APP_VERSION) {
    $env:APP_VERSION = (Get-Content version.json -Raw | ConvertFrom-Json).version
}
info "构建 Windows 版 v$env:APP_VERSION"

# ---------------------------------------------------------------
#  1. 打包团子 exe（onedir）
# ---------------------------------------------------------------
info "打包团子 exe"
# v2.7.4：把 assets 目录打进包，里世界五场景的背景图（assets/scenes/*.jpg）才能显示。
# 运行时 scene_bg_candidates() 会找 _internal/assets/scenes —— PyInstaller 的
# --add-data 会把 assets 放到 _internal/assets，正好对上。Windows 下源/目标用分号分隔。
& python -m PyInstaller --noconfirm --clean --onedir --windowed --name 团子桌宠 --icon app.ico --add-data "assets;assets" pet.py
if ($LASTEXITCODE -ne 0) { die "打包团子 exe 失败" }
ok "团子桌宠.exe"

# ---------------------------------------------------------------
#  2. 打包伙伴 exe（一套换肤，三个名字）
# ---------------------------------------------------------------
info "打包伙伴 exe"
& python -m PyInstaller --noconfirm --clean --onedir --windowed --name 伙伴 partners/main.pyw
if ($LASTEXITCODE -ne 0) { die "打包伙伴 exe 失败" }
Copy-Item "dist\伙伴\伙伴.exe" "小绿.exe" -Force
Copy-Item "小绿.exe" "大虎.exe" -Force
Copy-Item "小绿.exe" "小耄.exe" -Force
Copy-Item "小绿.exe" "小雪.exe" -Force
Copy-Item "小绿.exe" "小橘.exe" -Force
Copy-Item "小绿.exe" "小紫.exe" -Force
if (Test-Path "伙伴_internal") { Remove-Item "伙伴_internal" -Recurse -Force }
Move-Item "dist\伙伴\_internal" "伙伴_internal"
ok "小绿 / 大虎 / 小耄 / 小雪 / 小橘 / 小紫.exe"

# ---------------------------------------------------------------
#  3. 签名工具
#
#  签名可选：没给证书就跳过（本地构建、自用可以不签）。
#  CI 上必须给 —— 否则装 msix 会因为没签名而失败。
# ---------------------------------------------------------------
function Get-SignTool {
    $t = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe" `
         -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $t) { return $null }
    return $t.FullName
}

function Import-Cert {
    if (-not $env:WIN_CERT_P12_BASE64 -or -not $env:WIN_CERT_PASSWORD) {
        return $false
    }
    [IO.File]::WriteAllBytes("$pwd\cert.pfx", [Convert]::FromBase64String($env:WIN_CERT_P12_BASE64))
    return $true
}

function Remove-Cert {
    if (Test-Path "cert.pfx") { Remove-Item "cert.pfx" -Force }
}

function Sign-Files([string[]]$files, [string]$signtool) {
    foreach ($f in $files) {
        & $signtool sign /fd SHA256 /f cert.pfx /p $env:WIN_CERT_PASSWORD /t http://timestamp.digicert.com $f
        if ($LASTEXITCODE -ne 0) {
            warn "带时间戳签名失败，改为不带时间戳重试: $f"
            & $signtool sign /fd SHA256 /f cert.pfx /p $env:WIN_CERT_PASSWORD $f
            if ($LASTEXITCODE -ne 0) { die "签名失败: $f" }
        }
    }
}

# ---------------------------------------------------------------
#  4. 导入证书并签名 exe
# ---------------------------------------------------------------
$signtool = Get-SignTool
if (-not $signtool) { die "找不到 signtool.exe（需要装 Windows SDK）" }

if (Import-Cert) {
    info "签名 exe"
    Sign-Files @("dist\团子桌宠\团子桌宠.exe", "小绿.exe", "大虎.exe", "小耄.exe") $signtool
    Remove-Cert
    ok "exe 已签名"
} else {
    warn "没给证书，跳过 exe 签名（CI 上必须提供）"
}

# ---------------------------------------------------------------
#  5. 生成绿色版 zip（展平已签名 exe）
# ---------------------------------------------------------------
info "生成绿色版 zip"
& python tools\make_dist.py
if ($LASTEXITCODE -ne 0) { die "生成绿色版 zip 失败" }
ok "团子桌宠_安装包.zip"

# ---------------------------------------------------------------
#  6. 构建 MSI
#
#  单次 heat：把 _internal 和 伙伴_internal 放进同一个中转目录一起扫描，
#  避免两次扫描时同名子目录（PIL/tkinter）生成重复 GUID。
# ---------------------------------------------------------------
info "构建 MSI"
& choco install wixtoolset -y --no-progress | Out-Null
$wix = "C:\Program Files (x86)\WiX Toolset v3.14\bin"
if (-not (Test-Path "$wix\light.exe")) { die "WiX 没装上（light.exe 不存在）" }

New-Item -ItemType Directory -Force -Path msi_stage | Out-Null
Copy-Item "_internal" "msi_stage\_internal" -Recurse -Force
Copy-Item "伙伴_internal" "msi_stage\伙伴_internal" -Recurse -Force
& "$wix\heat.exe" dir "msi_stage" -gg -srd -dr INSTALLFOLDER -cg AppFilesGroup -out tools\msi\appfiles.wxs

# heat 生成的 SourceFile 带 "SourceDir" 前缀，统一改回 msi_stage 相对路径
@"
import pathlib
p = pathlib.Path(r'tools\msi\appfiles.wxs')
s = p.read_text(encoding='utf-8')
s = s.replace('Source="SourceDir/', 'Source="msi_stage/')
s = s.replace('Source="SourceDir\\', 'Source="msi_stage\\')
p.write_text(s, encoding='utf-8')
print('paths fixed')
"@ | Set-Content fix_paths.py -Encoding UTF8
& python fix_paths.py
Remove-Item fix_paths.py -Force

& "$wix\candle.exe" tools\msi\main.wxs tools\msi\appfiles.wxs -o tools\msi\
if ($LASTEXITCODE -ne 0) { die "candle 失败" }
# 两个对象都要传给 light：
#   main.wixobj    —— 主产品定义
#   appfiles.wixobj —— heat 扫出来的文件清单
# 少一个都会链接失败。
& "$wix\light.exe" tools\msi\main.wixobj tools\msi\appfiles.wixobj -sval -o "TuanziDeskPet-Setup-$env:APP_VERSION.msi"
if ($LASTEXITCODE -ne 0) { die "light 失败" }
ok "TuanziDeskPet-Setup-$env:APP_VERSION.msi"

# ---------------------------------------------------------------
#  7. 生成 MSIX
# ---------------------------------------------------------------
info "构建 MSIX"
& python -c "from PIL import Image; import os; im=Image.open('assets/icon_1024.png'); os.makedirs('msix_stage/Assets', exist_ok=True); [im.resize((s,s)).save(f'msix_stage/Assets/{n}.png') for s,n in [(50,'StoreLogo'),(150,'Square150x150Logo'),(44,'Square44x44Logo')]]"
New-Item -ItemType Directory -Force -Path msix_stage | Out-Null
Copy-Item "团子桌宠.exe" "msix_stage\pet.exe" -Force
Copy-Item "_internal" "msix_stage\_internal" -Recurse -Force
Copy-Item "tools\msix\AppxManifest.xml" "msix_stage\AppxManifest.xml" -Force
$makeappx = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin\*\x64\makeappx.exe" `
            -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeappx) { die "找不到 makeappx.exe（需要装 Windows SDK）" }
& $makeappx.FullName pack /d msix_stage /p "TuanziPet-$env:APP_VERSION-x64.msix" /o
if ($LASTEXITCODE -ne 0) { die "makeappx 失败" }
ok "TuanziPet-$env:APP_VERSION-x64.msix"

# ---------------------------------------------------------------
#  8. 签名 MSI / MSIX
# ---------------------------------------------------------------
if (Import-Cert) {
    info "签名 MSI / MSIX"
    Sign-Files @("TuanziDeskPet-Setup-$env:APP_VERSION.msi", "TuanziPet-$env:APP_VERSION-x64.msix") $signtool
    Remove-Cert
    ok "安装包已签名"
} else {
    warn "没给证书，跳过安装包签名"
}

# ---------------------------------------------------------------
#  9. 收集产物到干净的目录
#
#  只放本次构建出来的文件，名字对不上的直接跳过。
#  为什么要「干净目录」：
#  仓库里曾经躺着 v1.8.1 时期的旧安装包，checkout 之后就在工作目录里，
#  用 glob 上传（`TuanziPet-*.msix`）会把**旧版本**的包一起传进 Release ——
#  实测统一 Release 里就出现过 1.8.1 的 msi/msix。
# ---------------------------------------------------------------
info "收集产物"
New-Item -ItemType Directory -Force -Path dist_release | Out-Null
Get-ChildItem dist_release -File | Remove-Item -Force -ErrorAction SilentlyContinue

$wanted = @(
    "TuanziPet-$env:APP_VERSION-x64.msix",
    "TuanziDeskPet-Setup-$env:APP_VERSION.msi",
    "团子桌宠_安装包.zip",
    "TuanziPet-Cert.cer"
)
foreach ($f in $wanted) {
    if (Test-Path $f) {
        Copy-Item $f "dist_release\$f" -Force
        ok "  + $f"
    } else {
        warn "  ! 缺少 $f"
    }
}

# 绿版 zip 改名成统一的发布名
$green = "dist_release\TuanziPet-$env:APP_VERSION-green.zip"
if (Test-Path "dist_release\团子桌宠_安装包.zip") {
    Move-Item "dist_release\团子桌宠_安装包.zip" $green -Force
    ok "  + TuanziPet-$env:APP_VERSION-green.zip"
}

$n = (Get-ChildItem dist_release -File).Count
info "产物 $n 个"
if ($n -lt 3) { die "产物不足（$n 个），中止" }

Write-Host ""
Write-Host "构建完成。产物在 dist_release\："
Get-ChildItem dist_release -File | ForEach-Object {
    Write-Host ("    {0,-52} {1,8:N1} MB" -f $_.Name, ($_.Length / 1MB))
}
