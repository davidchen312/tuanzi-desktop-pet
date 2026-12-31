@echo off
title 团子桌宠 - 伙伴
setlocal
cd /d "%~dp0"
echo.
echo   v2.8.17 起，伙伴已统一并入团子桌宠的「伙伴」面板，
echo   不再单独启动 小绿 / 大虎 等旧版独立伙伴窗口。
echo.
if exist "%~dp0团子桌宠.exe" (
    start "" "%~dp0团子桌宠.exe"
    echo   已启动团子桌宠，右键点猫 →「伙伴」即可召唤。
) else (
    echo   请双击「团子桌宠.exe」或「启动桌宠.bat」，右键 →「伙伴」。
)
echo.
pause
