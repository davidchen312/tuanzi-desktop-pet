$cer = Join-Path $PSScriptRoot 'TuanziPet-Cert.cer'
if (-not (Test-Path $cer)) {
    Write-Host '找不到 TuanziPet-Cert.cer，请把它和本脚本放在同一目录。' -ForegroundColor Red
    Read-Host '按回车退出'
    exit 1
}
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    # 自提权：弹出 UAC，点「是」后以管理员重新运行本脚本
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
} else {
    certutil -addstore -f TrustedPeople $cer | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host ''
        Write-Host '证书已安装到【本地计算机 -> 受信任人】。' -ForegroundColor Green
        Write-Host '现在双击 TuanziPet-1.7.6-x64.msix 即可安装团子桌宠（v1.7.6，换皮肤 / 社交模式 / 心理咨询 / 学习模式 / 伙伴家族）。'
    } else {
        Write-Host '证书安装失败，请截图本窗口发给我。' -ForegroundColor Red
    }
    Read-Host '按回车关闭窗口'
}
