@echo off
cd /d "%~dp0"
call set_safe_runtime_env.bat
if not exist .venv\Scripts\python.exe (
  echo .venv not found. Run install_windows.bat first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m server.main --image samples\original_image.jpg --json
pause
