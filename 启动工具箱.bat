@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

set "PYCMD="

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=py -3"
    goto run
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=python"
    goto run
)

echo [Toolbox] Python 3.10 or newer was not found.
echo [Toolbox] Please install Python 3 from https://www.python.org/downloads/
echo [Toolbox] and enable "Add python.exe to PATH" during installation.
pause
exit /b 1

:run
%PYCMD% -B -m toolbox %*
if errorlevel 1 pause
endlocal
