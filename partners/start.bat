@echo off
setlocal EnableExtensions
rem »ï°é×À³èÆô¶¯Æ÷£ºstart.bat [xiaolv|dahu]£¬Ä¬ÈÏÐ¡ÂÌ
set "SKIN=%~1"
if "%SKIN%"=="" set "SKIN=xiaolv"
set "APP_DIR=%~dp0"
set "APP=%APP_DIR%main.pyw"
set "PYW="
set "PY="

rem 1) Portable runtime shipped next to the app.
call :try "%APP_DIR%runtime\pythonw.exe" "%APP_DIR%runtime\python.exe"
if not errorlevel 1 goto launch

rem 2) DSH bundled Python (available on this machine).
set "DSH_PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python"
call :try "%DSH_PY%\pythonw.exe" "%DSH_PY%\python.exe"
if not errorlevel 1 goto launch

rem 3) Python on PATH. Verify each candidate, skipping store aliases.
for /f "delims=" %%I in ('where pythonw 2^>nul') do (
  call :try "%%I" "%%~dpIpython.exe"
  if not errorlevel 1 goto launch
)
for /f "delims=" %%I in ('where python 2^>nul') do (
  call :try "%%~dpIpythonw.exe" "%%I"
  if not errorlevel 1 goto launch
)

rem 4) Common Python install locations.
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python*") do (
  call :try "%%~fD\pythonw.exe" "%%~fD\python.exe"
  if not errorlevel 1 goto launch
)
for /d %%D in ("C:\Python*") do (
  call :try "%%~fD\pythonw.exe" "%%~fD\python.exe"
  if not errorlevel 1 goto launch
)

echo.
echo No usable Python found.
echo Install Python 3.10+ (tick "Add Python to PATH"), then run:
echo   python -m pip install pillow
echo.
pause
exit /b 1

:try
if "%~1"=="" exit /b 1
if "%~2"=="" exit /b 1
if not exist "%~1" exit /b 1
if not exist "%~2" exit /b 1
"%~2" -c "import tkinter, PIL" >nul 2>nul
if errorlevel 1 exit /b 1
set "PYW=%~1"
set "PY=%~2"
exit /b 0

:launch
if defined PYW (
  start "" "%PYW%" "%APP%" --skin %SKIN%
) else (
  start "" "%PY%" "%APP%" --skin %SKIN%
)
exit /b 0
