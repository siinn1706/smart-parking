@echo off
setlocal EnableExtensions
cd /d "%~dp0"
call set_safe_runtime_env.bat

echo ============================================================
echo Smart Parking LPR - Fix NumPy 2.x / Torch YOLO error
echo ============================================================
echo This fixes:
echo   A module compiled using NumPy 1.x cannot be run in NumPy 2.x
echo   Failed to initialize NumPy: _ARRAY_API not found
echo   YOLO detection failed: Numpy is not available
echo.

set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo [ERROR] .venv not found. Run repair_dll_error.bat first.
  pause
  exit /b 1
)

echo [1/4] Current NumPy version:
"%VPY%" -c "import numpy; print(numpy.__version__)" 2>nul

echo [2/4] Removing NumPy 2.x if present ...
"%VPY%" -m pip uninstall -y numpy >nul 2>nul

echo [3/4] Installing NumPy 1.26.4 ...
"%VPY%" -m pip install --no-cache-dir --force-reinstall numpy==1.26.4
if errorlevel 1 goto :ERROR

echo [4/4] Checking isolated imports ...
"%VPY%" tools\check_install.py
if errorlevel 1 goto :ERROR

echo.
echo FIX DONE. Now run:
echo   run_sample.bat
echo   test_camera_com9.bat
echo   run_parking.bat
echo.
pause
exit /b 0

:ERROR
echo.
echo NumPy repair failed. Run repair_dll_error.bat to rebuild the environment cleanly.
pause
exit /b 1
