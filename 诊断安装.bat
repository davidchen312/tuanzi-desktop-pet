@echo off
cd /d "%~dp0"
echo 正在带日志安装团子桌宠...
set LOG=%TEMP%\tuanzi_install.log
del /f /q "%LOG%" >nul 2>nul
msiexec /i "%~dp0TuanziDeskPet-Setup-1.6.4.msi" /l*v "%LOG%"
echo.
echo 安装结束。日志已保存到：
echo   %LOG%
echo.
echo 正在用记事本打开日志，把最后 30 行发给我即可。
notepad "%LOG%"
pause
