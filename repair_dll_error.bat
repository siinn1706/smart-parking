@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
call set_safe_runtime_env.bat

echo ============================================================
echo Smart Parking LPR - Hard repair for WinError 127 / DLL / OMP
echo ============================================================
echo This will delete and recreate .venv using Python 3.11 x64.
echo.

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python launcher py.exe not found.
  echo Install Python 3.11 x64, tick "Add python.exe to PATH", then run again.
  pause
  exit /b 1
)

py -3.11 -c "import sys,platform; assert sys.version_info[:2]==(3,11); assert platform.architecture()[0]=='64bit'; print(sys.executable)" > .py311.tmp 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.11 x64 was not found.
  echo Try installing it with:
  echo   winget install -e --id Python.Python.3.11
  echo Then close this terminal, open a new CMD, and run this file again.
  del .py311.tmp >nul 2>nul
  pause
  exit /b 1
)
set /p PY311=<.py311.tmp
del .py311.tmp >nul 2>nul

echo [1/8] Using Python 3.11: %PY311%

where winget >nul 2>nul
if not errorlevel 1 (
  echo [2/8] Installing/updating Microsoft Visual C++ Redistributable x64 ...
  winget install -e --id Microsoft.VCRedist.2015+.x64 --silent --accept-package-agreements --accept-source-agreements
  echo      If winget says it is already installed, that is OK.
) else (
  echo [2/8] winget not found. Manually install Microsoft Visual C++ Redistributable 2015-2022 x64 if DLL errors continue.
)

if exist .venv (
  echo [3/8] Removing old/broken .venv ...
  rmdir /S /Q .venv
)

echo [4/8] Creating clean .venv ...
py -3.11 -m venv .venv
if errorlevel 1 goto :ERROR
set "VPY=.venv\Scripts\python.exe"

if not exist "%VPY%" (
  echo [ERROR] %VPY% not found after venv creation.
  goto :ERROR
)

echo [5/8] Upgrading pip/setuptools/wheel ...
"%VPY%" -m pip install --upgrade --no-cache-dir pip setuptools wheel
if errorlevel 1 goto :ERROR

echo [6/8] Installing stable CPU PyTorch stack ...
"%VPY%" -m pip install --no-cache-dir torch==2.3.1+cpu torchvision==0.18.1+cpu torchaudio==2.3.1+cpu --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto :ERROR

echo [7/8] Installing PaddlePaddle CPU from official Paddle index ...
"%VPY%" -m pip install --no-cache-dir paddlepaddle==3.2.2 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
if errorlevel 1 goto :ERROR

echo [8/8] Installing project packages ...
"%VPY%" -m pip install --no-cache-dir -c constraints_windows.txt -r requirements_stable_windows.txt
if errorlevel 1 goto :ERROR

echo [8b/8] Final NumPy downgrade guard ...
"%VPY%" -m pip install --no-cache-dir --force-reinstall numpy==1.26.4
if errorlevel 1 goto :ERROR

echo.
echo [CHECK] Importing native libraries in isolated subprocesses ...
"%VPY%" tools\check_install.py
if errorlevel 1 goto :DLL_ERROR

echo.
echo REPAIR DONE.
echo Next commands:
echo   run_sample.bat
echo   test_camera_com9.bat
echo   run_parking.bat
echo.
pause
exit /b 0

:DLL_ERROR
echo.
echo DLL/native import still failed.
echo Most common remaining causes:
echo   1. Microsoft Visual C++ Redistributable x64 not installed/restarted.
echo   2. CPU does not support AVX/MKL required by PaddlePaddle.
echo   3. Another Python/venv is being used accidentally.
echo.
echo Try restarting Windows once, then run repair_dll_error.bat again.
pause
exit /b 1

:ERROR
echo.
echo REPAIR FAILED. Read the error above.
pause
exit /b 1
