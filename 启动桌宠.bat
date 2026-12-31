@echo off
title 团子桌宠 - 启动器
cd /d "%~dp0"

rem ---------- 1. 优先启动目录版 exe（_internal 必须和它在一起） ----------
if exist "%~dp0团子桌宠.exe" (
    start "" "%~dp0团子桌宠.exe"
    exit /b 0
)
if exist "%~dp0dist\团子桌宠\团子桌宠.exe" (
    start "" "%~dp0dist\团子桌宠\团子桌宠.exe"
    exit /b 0
)

rem ---------- 2. 用 Python 直接运行 pet.py ----------
rem 找一个装了 Pillow / PyQt6 / certifi 的 Python，并拿到同目录下的 pythonw.exe（无控制台窗口）
set "RUN="
for %%V in (3.15 3.14 3.13 3.12 3.11 3.10 3.9 3.8) do (
    if not defined RUN (
        py -%%V -c "import PIL,PyQt6,certifi" >nul 2>nul
        if not errorlevel 1 (
            for /f "delims=" %%P in ('py -%%V -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))" 2^>nul') do (
                if exist "%%P" set "RUN=%%P"
            )
        )
    )
)
if not defined RUN (
    python -c "import PIL,PyQt6,certifi" >nul 2>nul
    if not errorlevel 1 (
        for /f "delims=" %%P in ('python -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))" 2^>nul') do (
            if exist "%%P" set "RUN=%%P"
        )
    )
)
if not defined RUN (
    python -c "import PIL,PyQt6,certifi" >nul 2>nul
    if not errorlevel 1 set "RUN=python"
)

if not defined RUN (
    echo.
    echo  [x] 没有找到装了 Pillow / PyQt6 / certifi 的 Python。
    echo      解决办法：安装 Python 3.10 以上版本，然后执行
    echo          pip install pillow pyqt6 certifi
    echo.
    pause
    exit /b 1
)

start "" "%RUN%" "%~dp0pet.py"
exit /b 0
