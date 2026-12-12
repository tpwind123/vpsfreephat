@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Cai dat FASHN VTON v1.5
cd /d "%~dp0.."

if not exist "backend\.venv\Scripts\python.exe" (
  echo Hay chay setup.bat truoc.
  pause
  exit /b 1
)
echo Script se kiem tra GPU, hien thong tin giay phep va HOI Y KIEN BAN truoc khi tai gi.
echo.
cd backend
".venv\Scripts\python.exe" -m app.cli.install_fashn_vton %*
echo.
pause
