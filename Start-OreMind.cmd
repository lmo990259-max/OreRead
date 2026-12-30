@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if not exist ".venv\Scripts\oremind.exe" (
  echo Install OreMind in .venv first. See README.md.
  pause
  exit /b 1
)
".venv\Scripts\oremind.exe" %*
if errorlevel 1 pause
