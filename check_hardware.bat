@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Kiem tra cau hinh may
cd /d "%~dp0"

set "PY="
if exist "backend\.venv\Scripts\python.exe" set "PY="%~dp0backend\.venv\Scripts\python.exe""
if not defined PY (
  py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
)
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo Chua co Python. Cai Python 3.12 tu https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^)
  echo hoac chay setup.bat.
  pause
  exit /b 1
)
cd backend
%PY% -m app.cli.check_hardware
echo.
pause
