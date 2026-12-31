@echo off
title 团子桌宠 - 安装
setlocal
cd /d "%~dp0"

echo.
echo  ================================================
echo      团子桌宠 . 桌面猫猫     安装程序
echo  ================================================
echo.

if not exist "%~dp0团子桌宠.exe" (
    echo  [x] 找不到 团子桌宠.exe
    echo      请把 安装.bat 和 团子桌宠.exe、_internal 文件夹放在一起。
    echo.
    pause
    exit /b 1
)
if not exist "%~dp0_internal" (
    echo  [x] 找不到 _internal 文件夹
    echo      _internal 是程序的一部分，请把它和 团子桌宠.exe 放在一起。
    echo.
    pause
    exit /b 1
)

set "DEST=%LOCALAPPDATA%\DeskCatPet"
if not exist "%DEST%" mkdir "%DEST%" >nul 2>nul

echo  正在关闭旧版本...
taskkill /f /im "团子桌宠.exe" >nul 2>nul
timeout /t 1 >nul 2>nul

echo  正在复制文件...
copy /y "%~dp0团子桌宠.exe" "%DEST%\团子桌宠.exe" >nul
rd /s /q "%DEST%\_internal" >nul 2>nul
xcopy /e /i /y /q "%~dp0_internal" "%DEST%\_internal" >nul
if exist "%~dp0小绿.exe" copy /y "%~dp0小绿.exe" "%DEST%\小绿.exe" >nul
if exist "%~dp0大虎.exe" copy /y "%~dp0大虎.exe" "%DEST%\大虎.exe" >nul
if exist "%~dp0伙伴_internal" (
    rd /s /q "%DEST%\伙伴_internal" >nul 2>nul
    xcopy /e /i /y /q "%~dp0伙伴_internal" "%DEST%\伙伴_internal" >nul
)
if not exist "%DEST%\团子桌宠.exe" (
    echo  [x] 复制失败，请检查磁盘权限。
    echo.
    pause
    exit /b 1
)
echo  [OK] 安装目录：%DEST%
echo.

set "AUTO=1"
set /p ANS=  要开机自动启动吗？[Y/n]（回车=是）:
if /i "%ANS%"=="n" set "AUTO=0"
if /i "%ANS%"=="no" set "AUTO=0"

echo.
cscript //nologo "%~dp0create_shortcut.vbs" "%DEST%\团子桌宠.exe" "%AUTO%"
echo  [OK] 桌面 / 开始菜单 快捷方式已创建
echo.

echo  安装完成，马上带你去见它 ~
start "" "%DEST%\团子桌宠.exe"
timeout /t 2 >nul 2>nul
echo.
echo  小提示：右键点猫可以喂食、和它聊天，左键点它会开心地跳一下。
echo.
pause
exit /b 0
if exist "%~dp0小耄.exe" copy /y "%~dp0小耄.exe" "%DEST%\小耄.exe" >nul
if exist "%~dp0小雪.exe" copy /y "%~dp0小雪.exe" "%DEST%\小雪.exe" >nul
if exist "%~dp0小橘.exe" copy /y "%~dp0小橘.exe" "%DEST%\小橘.exe" >nul
if exist "%~dp0小紫.exe" copy /y "%~dp0小紫.exe" "%DEST%\小紫.exe" >nul
