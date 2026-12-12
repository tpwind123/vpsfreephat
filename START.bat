@echo off
setlocal EnableExtensions
chcp 65001 >nul
title AI Affiliate Video Studio Pro
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
  echo Ung dung chua duoc cai dat. Hay nhap dup setup.bat truoc.
  pause
  exit /b 1
)
if not exist "frontend\out\index.html" (
  echo [CANH BAO] Giao dien chua duoc build. Hay chay setup.bat.
)

set "HOST=127.0.0.1"
set "PORT=8000"
if exist ".env" (
  for /f "usebackq tokens=1,* delims==" %%a in (`findstr /b /c:"AAVS_PORT=" ".env"`) do set "PORT=%%b"
)
set "URL=http://%HOST%:%PORT%"

echo ================================================================
echo   AI AFFILIATE VIDEO STUDIO PRO
echo   Dia chi: %URL%
echo   Trinh duyet se tu mo khi ung dung san sang.
echo   GIU cua so nay mo khi dung ung dung. Dong cua so = tat ung dung.
echo ================================================================

rem open the browser once /api/health answers (max ~90 s)
start "" /b powershell -NoProfile -ExecutionPolicy Bypass -Command "for($i=0;$i -lt 90;$i++){try{Invoke-WebRequest -UseBasicParsing '%URL%/api/health' -TimeoutSec 2 | Out-Null; Start-Process '%URL%'; break}catch{Start-Sleep -Seconds 1}}"

cd backend
".venv\Scripts\python.exe" -m app.main
echo.
echo Ung dung da dung.
pause
