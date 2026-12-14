@echo off
REM AutoClip - nhap dup file nay de mo giao dien tren Windows
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title AutoClip

REM ---- 1. Tim Python 3.10+
set "PY="
where py >nul 2>&1 && (py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=py -3")
if not defined PY (
  where python >nul 2>&1 && (python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=python")
)
if not defined PY (
  echo.
  echo [LOI] Chua cai Python 3.10 tro len.
  echo  1. Vao https://www.python.org/downloads/ tai ban Python moi nhat cho Windows.
  echo  2. Khi cai, NHO TICK o "Add python.exe to PATH".
  echo  3. Cai xong, nhap dup lai file run.bat nay.
  echo.
  pause
  exit /b 1
)

REM ---- 2. Kiem tra ffmpeg
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo.
  echo [LOI] Chua cai ffmpeg. Mo PowerShell va chay lenh:
  echo        winget install --id Gyan.FFmpeg -e
  echo   Hoac tai tai https://www.gyan.dev/ffmpeg/builds/ va them thu muc bin vao PATH.
  echo   Cai xong, DONG cua so nay roi nhap dup lai run.bat.
  echo   ^(Xem huong dan chi tiet trong README.md^)
  echo.
  pause
  exit /b 1
)

REM ---- 3. Tao moi truong ao + cai thu vien (chi lan dau, hoac khi requirements.txt thay doi)
if not exist ".venv\Scripts\python.exe" (
  echo Dang tao moi truong Python rieng cho AutoClip...
  %PY% -m venv .venv || (echo [LOI] Khong tao duoc moi truong ao. & pause & exit /b 1)
)
fc /b requirements.txt .venv\installed.txt >nul 2>&1
if errorlevel 1 (
  echo Dang cai thu vien ^(lan dau co the mat 5-10 phut^)...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo [LOI] Cai thu vien that bai. Kiem tra mang Internet roi thu lai. & pause & exit /b 1)
  copy /y requirements.txt .venv\installed.txt >nul
)

REM ---- 4. Chay giao dien
echo.
echo Dang mo AutoClip tren trinh duyet (http://127.0.0.1:7860) ...
echo Giu cua so nay mo trong khi su dung. Dong cua so de thoat.
".venv\Scripts\python.exe" app.py
pause
