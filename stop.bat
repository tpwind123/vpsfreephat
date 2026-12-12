@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

set "PORT=8000"
if exist ".env" (
  for /f "usebackq tokens=1,* delims==" %%a in (`findstr /b /c:"AAVS_PORT=" ".env"`) do set "PORT=%%b"
)

rem Only stop a python.exe process that listens on the app port
rem (never a random process, never ComfyUI which uses another port).
set "STOPPED="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%PORT% .*LISTENING"') do (
  tasklist /FI "PID eq %%p" 2>nul | find /i "python" >nul
  if not errorlevel 1 (
    taskkill /PID %%p /T /F >nul 2>&1 && set "STOPPED=1"
  )
)
if exist ".app.pid" del /q ".app.pid" >nul 2>&1

if defined STOPPED (
  echo Da dung AI Affiliate Video Studio Pro ^(cong %PORT%^).
) else (
  echo Khong thay ung dung dang chay tren cong %PORT%.
)
echo Luu y: ComfyUI ^(neu ban tu mo^) khong bi tat boi script nay.
timeout /t 3 >nul
