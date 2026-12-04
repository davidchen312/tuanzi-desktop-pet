@echo off
setlocal EnableExtensions
title 伙伴小屋 · 桌宠家族
set "ROOT=%~dp0"
set "PYW="
set "PY="

rem ============ 找 Python（团子只需 PIL，伙伴需要 tkinter + PIL）============
call :find 0
if not defined PY goto nopy

:menu
cls
echo.
echo    ============ 伙伴小屋 · 桌宠家族 ============
echo.
echo       [1] 叫团子出来        （糯米团子小猫）
echo       [2] 叫小绿出来        （绿色小恐龙）
echo       [3] 叫大虎出来        （虎式坦克）
echo       [4] 全家都出来        （团子 + 小绿 + 大虎）
echo.
echo       [5] 伙伴们都回家      （小绿 / 大虎）
echo       [6] 退出
echo.
set /p choice=   请选择 [1-6]: 
if not defined choice goto end

if "%choice%"=="1" goto tuanzi
if "%choice%"=="2" goto xiaolv
if "%choice%"=="3" goto dahu
if "%choice%"=="4" goto family
if "%choice%"=="5" goto home
if "%choice%"=="6" goto end
echo    无效选择，重新来～
timeout /t 1 >nul
goto menu

:tuanzi
call :need_pil || goto nopil
start "" "%PYW%" "%ROOT%pet.py"
goto menu

:xiaolv
call :need_partner || goto nopartner
start "" "%PYW%" "%ROOT%partners\main.pyw" --skin xiaolv
goto menu

:dahu
call :need_partner || goto nopartner
start "" "%PYW%" "%ROOT%partners\main.pyw" --skin dahu
goto menu

:family
call :need_partner || goto nopartner
start "" "%PYW%" "%ROOT%pet.py"
start "" "%PYW%" "%ROOT%partners\main.pyw" --skin xiaolv
start "" "%PYW%" "%ROOT%partners\main.pyw" --skin dahu
echo    团子、小绿、大虎都出来啦～
timeout /t 1 >nul
goto menu

:home
"%PY%" "%ROOT%partners\tools\close_partners.py"
timeout /t 1 >nul
goto menu

:nopil
echo    这台电脑的 Python 缺 Pillow：运行  python -m pip install pillow
timeout /t 2 >nul
goto menu

:nopartner
echo    这台电脑的 Python 缺 tkinter / Pillow，伙伴们出不来。
echo    换一个带 tkinter 的 Python 3.10+ 再试。
timeout /t 2 >nul
goto menu

:nopy
echo.
echo 没找到可用的 Python。
echo 安装 Python 3.10+（勾选 "Add Python to PATH"），然后运行：
echo   python -m pip install pillow
echo.
pause
exit /b 1

:end
exit /b 0

rem ============ 查找逻辑 ============
:find
rem 参数 %1=1 表示要求 tkinter（伙伴）
set "need_tk=%~1"
set "PYW="
set "PY="
rem 1) 便携 runtime
call :try "%ROOT%runtime\pythonw.exe" "%ROOT%runtime\python.exe"
if not errorlevel 1 exit /b 0
rem 2) DSH 自带 Python
call :try "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe" "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not errorlevel 1 exit /b 0
rem 3) PATH
for /f "delims=" %%I in ('where pythonw 2^>nul') do (
  call :try "%%I" "%%~dpIpython.exe"
  if not errorlevel 1 exit /b 0
)
for /f "delims=" %%I in ('where python 2^>nul') do (
  call :try "%%~dpIpythonw.exe" "%%I"
  if not errorlevel 1 exit /b 0
)
rem 4) 常见安装目录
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

rem ============ 单项依赖复查 ============
:need_pil
"%PY%" -c "import PIL" >nul 2>nul
exit /b %errorlevel%

:need_partner
"%PY%" -c "import tkinter, PIL" >nul 2>nul
exit /b %errorlevel%
