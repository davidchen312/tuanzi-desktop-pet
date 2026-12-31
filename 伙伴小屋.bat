@echo off
setlocal EnableExtensions
title 伙伴小屋 · 原版伙伴家族
set "ROOT=%~dp0"
set "PYW="
set "PY="

rem ============ 找 Python（仅源码运行 / 关闭伙伴时需要）============
call :find 0

:menu
cls
echo.
echo    ============ 伙伴小屋 · 原版伙伴家族 ============
echo.
echo       [1] 叫团子出来    （糯米团子小猫）
echo       [2] 叫小绿出来    （绿色小恐龙）
echo       [3] 叫大虎出来    （虎式坦克）
echo       [4] 叫小耄出来    （橘猫团子）
echo       [5] 叫小雪出来    （雪白小恐龙）
echo       [6] 叫小橘出来    （橘猫）
echo       [7] 叫小紫出来    （紫色小坦克）
echo       [8] 全家都出来    （团子 + 六只原版伙伴）
echo       [9] 伙伴们都回家
echo       [0] 退出
echo.
echo   提示：原版伙伴是独立窗口，也可以在右键「伙伴」面板召唤
echo         Mac 同款皮肤 / 人格面具伙伴，两套存档互不干扰。
echo.
set /p choice=   请选择 [0-9]: 
if not defined choice goto end

if "%choice%"=="1" goto tuanzi
if "%choice%"=="2" goto xiaolv
if "%choice%"=="3" goto dahu
if "%choice%"=="4" goto xiaomao
if "%choice%"=="5" goto xiaoxue
if "%choice%"=="6" goto xiaoju
if "%choice%"=="7" goto xiaozi
if "%choice%"=="8" goto family
if "%choice%"=="9" goto home
if "%choice%"=="0" goto end
echo    无效选择，重新来～
timeout /t 1 >nul
goto menu

:tuanzi
if exist "%ROOT%团子桌宠.exe" (start "" "%ROOT%团子桌宠.exe" & goto menu)
call :need_pil || goto nopil
start "" "%PYW%" "%ROOT%pet.py"
goto menu

:xiaolv
call :launch xiaolv 小绿
goto menu

:dahu
call :launch dahu 大虎
goto menu

:xiaomao
call :launch xiaomao 小耄
goto menu

:xiaoxue
call :launch xiaoxue 小雪
goto menu

:xiaoju
call :launch xiaoju 小橘
goto menu

:xiaozi
call :launch xiaozi 小紫
goto menu

:family
call :launch xiaolv 小绿
call :launch dahu 大虎
call :launch xiaomao 小耄
call :launch xiaoxue 小雪
call :launch xiaoju 小橘
call :launch xiaozi 小紫
echo    六只原版伙伴都出来啦～
timeout /t 1 >nul
goto menu

:home
if defined PY if exist "%ROOT%partners\tools\close_partners.py" (
    "%PY%" "%ROOT%partners\tools\close_partners.py"
) else (
    for %%P in ("小绿.exe" "大虎.exe" "小耄.exe" "小雪.exe" "小橘.exe" "小紫.exe") do taskkill /f /im %%~P >nul 2>nul
)
timeout /t 1 >nul
goto menu

rem ============ 启动一只原版伙伴：优先打包 exe，回退源码 ============
:launch
set "SKIN=%~1"
set "NAME=%~2"
if exist "%ROOT%%NAME%.exe" (
    start "" "%ROOT%%NAME%.exe"
    exit /b 0
)
call :need_partner || goto nopartner
start "" "%PYW%" "%ROOT%partners\main.pyw" --skin %SKIN%
exit /b 0

:nopil
echo    这台电脑的 Python 缺 Pillow：运行  python -m pip install pillow
timeout /t 2 >nul
goto menu

:nopartner
echo    这台电脑的 Python 缺 tkinter / Pillow，伙伴们出不来。
echo    换一个带 tkinter 的 Python 3.10+ 再试；或直接使用安装包里的 exe。
timeout /t 2 >nul
goto menu

:nopy
echo.
echo 没找到可用的 Python（打包版可直接双击 exe，无需 Python）。
echo 若要从源码运行，请安装 Python 3.10+ 并勾选 "Add Python to PATH"：
echo   python -m pip install pillow
echo.
pause
exit /b 1

:end
exit /b 0

rem ============ 查找逻辑 ============
:find
set "need_tk=%~1"
set "PYW="
set "PY="
call :try "%ROOT%runtime\pythonw.exe" "%ROOT%runtime\python.exe"
if not errorlevel 1 exit /b 0
call :try "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe" "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not errorlevel 1 exit /b 0
for /f "delims=" %%I in ('where pythonw 2^>nul') do (
  call :try "%%I" "%%~dpIpython.exe"
  if not errorlevel 1 exit /b 0
)
for /f "delims=" %%I in ('where python 2^>nul') do (
  call :try "%%~dpIpythonw.exe" "%%I"
  if not errorlevel 1 exit /b 0
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python*") do (
  call :try "%%~fD\pythonw.exe" "%%~fD\python.exe"
  if not errorlevel 1 exit /b 0
)
for /d %%D in ("C:\Python*") do (
  call :try "%%~fD\pythonw.exe" "%%~fD\python.exe"
  if not errorlevel 1 exit /b 0
)
exit /b 1

:try
if "%~1"=="" exit /b 1
if "%~2"=="" exit /b 1
if not exist "%~1" exit /b 1
if not exist "%~2" exit /b 1
if "%need_tk%"=="1" (
  "%~2" -c "import tkinter, PIL" >nul 2>nul
) else (
  "%~2" -c "import PIL" >nul 2>nul
)
if errorlevel 1 exit /b 1
set "PYW=%~1"
set "PY=%~2"
exit /b 0

:need_pil
"%PY%" -c "import PIL" >nul 2>nul
exit /b %errorlevel%

:need_partner
"%PY%" -c "import tkinter, PIL" >nul 2>nul
exit /b %errorlevel%
