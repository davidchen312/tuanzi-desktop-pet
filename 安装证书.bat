@echo off
cd /d "%~dp0"
echo 正在安装团子桌宠的信任证书（需要一次管理员确认）...
for %%F in ("%~dp0TuanziPet*.cer") do set "CER=%%F"
powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath powershell -ArgumentList '-NoProfile -Command certutil -addstore -f TrustedPeople \"%CER%\"; Write-Host \"证书安装完成，按回车关闭窗口\"; Read-Host'"
echo.
echo 证书安装完成后，双击 TuanziPet-1.6.4-x64.msix 即可安装。
pause
