@echo off
cd /d "%~dp0"
call set_safe_runtime_env.bat
if not exist .venv\Scripts\python.exe (
  echo .venv not found. Run repair_dll_error.bat first.
  pause
  exit /b 1
)
echo Testing imports in isolated subprocesses...
.venv\Scripts\python.exe tools\check_install.py
if errorlevel 1 (
  echo.
  echo If check still fails, run repair_dll_error.bat once.
  pause
  exit /b 1
)
echo.
echo Testing sample OCR with subprocess isolation...
.venv\Scripts\python.exe -m server.main --image samples\original_image.jpg --json
pause
