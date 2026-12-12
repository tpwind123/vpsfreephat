@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title AI Affiliate Video Studio Pro - Cai dat
cd /d "%~dp0"

echo ================================================================
echo   AI AFFILIATE VIDEO STUDIO PRO - CAI DAT LAN DAU
echo ================================================================
echo Script nay se:
echo   1. Kiem tra Python va Node.js
echo   2. Tao moi truong Python rieng (backend\.venv) va cai thu vien
echo   3. Cai va build giao dien (frontend)
echo   4. Kiem tra FFmpeg (dung de dung video)
echo   5. Tao file cau hinh .env va kiem tra cau hinh may
echo KHONG tai model AI nao. Model AI chi tai trong Model Manager khi ban dong y.
echo.

rem ---------------------------------------------------------------- Python
set "PY="
for %%V in (3.12 3.11 3.13 3.10) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo [THIEU] Chua co Python 3.10 - 3.13.
  call :offer_winget "Python.Python.3.12" "Python 3.12"
  goto :end_fail
)
for /f "delims=" %%v in ('%PY% -c "import sys; print(sys.version.split()[0])"') do set "PYVER=%%v"
echo [OK] Python !PYVER!  ^(%PY%^)

rem ---------------------------------------------------------------- Node.js
set "NODE_OK="
node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit(a>20||(a===20&&b>=9)?0:1)" >nul 2>&1 && set "NODE_OK=1"
if not defined NODE_OK (
  if exist "frontend\out\index.html" (
    echo [CANH BAO] Khong co Node.js 20.9+ nhung giao dien da duoc build san - bo qua buoc build.
  ) else (
    echo [THIEU] Chua co Node.js 20.9 tro len ^(can de build giao dien^).
    call :offer_winget "OpenJS.NodeJS.LTS" "Node.js LTS"
    goto :end_fail
  )
) else (
  for /f "delims=" %%v in ('node --version') do echo [OK] Node.js %%v
)

rem ---------------------------------------------------------------- backend
echo.
echo [1/4] Cai thu vien Python cho backend...
if not exist "backend\.venv\Scripts\python.exe" (
  %PY% -m venv backend\.venv || goto :fail_step
)
"backend\.venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q || goto :fail_step
"backend\.venv\Scripts\python.exe" -m pip install -r backend\requirements.txt --disable-pip-version-check || goto :fail_step
echo [OK] Backend da cai xong.

rem ---------------------------------------------------------------- frontend
echo.
echo [2/4] Cai va build giao dien...
if defined NODE_OK (
  pushd frontend
  if exist package-lock.json (
    call npm ci --no-audit --no-fund || (popd & goto :fail_step)
  ) else (
    call npm install --no-audit --no-fund || (popd & goto :fail_step)
  )
  call npm run build || (popd & goto :fail_step)
  popd
  echo [OK] Giao dien da build xong.
)

rem ---------------------------------------------------------------- FFmpeg
echo.
echo [3/4] Kiem tra FFmpeg...
set "FF_OK="
if exist "tools\ffmpeg\bin\ffmpeg.exe" set "FF_OK=1"
where ffmpeg >nul 2>&1 && set "FF_OK=1"
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" set "FF_OK=1"
if defined FF_OK (
  echo [OK] Da co FFmpeg.
) else (
  echo [THIEU] Chua co FFmpeg - can de dung Photo Motion Video.
  call :offer_winget "Gyan.FFmpeg" "FFmpeg"
  echo Hoac tai ban "release essentials" tai https://www.gyan.dev/ffmpeg/builds/
  echo roi giai nen sao cho co file tools\ffmpeg\bin\ffmpeg.exe trong thu muc ung dung.
)

rem ---------------------------------------------------------------- .env + data
echo.
echo [4/4] Tao cau hinh va kiem tra may...
if not exist ".env" (
  copy /y ".env.example" ".env" >nul && echo [OK] Da tao file .env tu .env.example
) else (
  echo [OK] Da co file .env ^(giu nguyen^)
)
if not exist "data" mkdir "data"
pushd backend
"..\backend\.venv\Scripts\python.exe" -m app.cli.check_hardware
popd

echo.
echo ================================================================
echo   CAI DAT XONG. Nhap dup START.bat de mo ung dung.
echo ================================================================
pause
exit /b 0

:fail_step
echo.
echo [LOI] Buoc cai dat tren that bai. Xem thong bao loi phia tren.
echo Xem them: docs\TROUBLESHOOTING.md
:end_fail
echo.
pause
exit /b 1

rem ---- offer to install a package with winget, then ask to re-run setup
:offer_winget
where winget >nul 2>&1
if errorlevel 1 (
  echo Hay cai %~2 thu cong roi chay lai setup.bat. Xem docs\INSTALL_WINDOWS.md
  exit /b 0
)
choice /C YN /M "Tu dong cai %~2 bang winget (cua Microsoft)?"
if errorlevel 2 (
  echo Hay cai %~2 thu cong roi chay lai setup.bat. Xem docs\INSTALL_WINDOWS.md
  exit /b 0
)
winget install -e --id %~1 --accept-package-agreements --accept-source-agreements
echo.
echo Da chay winget. HAY DONG cua so nay va nhap dup setup.bat lan nua
echo ^(Windows can mo cua so moi de nhan %~2^).
exit /b 0
