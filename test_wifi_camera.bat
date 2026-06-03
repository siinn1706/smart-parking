@echo off
setlocal
cd /d "%~dp0"
call set_safe_runtime_env.bat
if not exist .venv\Scripts\python.exe (
  echo [ERROR] .venv not found. Run 00_RUN_ME_FIRST.bat first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe tools\test_wifi_camera.py --lpr
pause
