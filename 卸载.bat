@echo off
title 团子桌宠 - 卸载
setlocal
set "DEST=%LOCALAPPDATA%\DeskCatPet"

echo.
echo  ================================================
echo      团子桌宠 . 卸载
echo  ================================================
echo.

taskkill /f /im "团子桌宠.exe" >nul 2>nul
for %%P in ("小绿.exe" "大虎.exe" "小耄.exe" "小雪.exe" "小橘.exe" "小紫.exe") do taskkill /f /im %%~P >nul 2>nul
timeout /t 1 >nul 2>nul

rem 桌面可能被重定向到 OneDrive，交给 VBS 用系统 API 取真实路径
if exist "%~dp0create_shortcut.vbs" (
    cscript //nologo "%~dp0create_shortcut.vbs" "" 0 remove
) else (
    del /f /q "%USERPROFILE%\Desktop\团子桌宠.lnk" >nul 2>nul
    del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\团子桌宠.lnk" >nul 2>nul
    del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\团子桌宠.lnk" >nul 2>nul
    echo  [OK] 快捷方式已删除
)

if exist "%DEST%\团子桌宠.exe" (
    del /f /q "%DEST%\团子桌宠.exe" >nul 2>nul
    rd /s /q "%DEST%\_internal" >nul 2>nul
    echo  [OK] 程序已删除
)
if exist "%DEST%\小绿.exe" del /f /q "%DEST%\小绿.exe" >nul 2>nul
if exist "%DEST%\大虎.exe" del /f /q "%DEST%\大虎.exe" >nul 2>nul
if exist "%DEST%\伙伴_internal" rd /s /q "%DEST%\伙伴_internal" >nul 2>nul

echo.
set /p ANS=  连存档（饱食度记录）一起删掉吗？[y/N]:
if /i "%ANS%"=="y" (
    if exist "%APPDATA%\DeskCatPet\state.json" del /f /q "%APPDATA%\DeskCatPet\state.json" >nul 2>nul
    if exist "%APPDATA%\DeskCatPet\ai.json" del /f /q "%APPDATA%\DeskCatPet\ai.json" >nul 2>nul
    if exist "%APPDATA%\DeskCatPet\journal.json" del /f /q "%APPDATA%\DeskCatPet\journal.json" >nul 2>nul
    if exist "%APPDATA%\DeskCatPet\gifts" rd /s /q "%APPDATA%\DeskCatPet\gifts" >nul 2>nul
    rmdir "%APPDATA%\DeskCatPet" >nul 2>nul
    echo  [OK] 存档已清除（含 AI Key、心情日记和礼物舱）
) else (
    echo  [OK] 存档保留，下次装回来它还记得你
)
if exist "%DEST%" rmdir "%DEST%" >nul 2>nul

echo.
echo  卸载完成，再见啦 ~
echo.
pause
exit /b 0
if exist "%DEST%\小耄.exe" del /f /q "%DEST%\小耄.exe" >nul
if exist "%DEST%\小雪.exe" del /f /q "%DEST%\小雪.exe" >nul
if exist "%DEST%\小橘.exe" del /f /q "%DEST%\小橘.exe" >nul
if exist "%DEST%\小紫.exe" del /f /q "%DEST%\小紫.exe" >nul
