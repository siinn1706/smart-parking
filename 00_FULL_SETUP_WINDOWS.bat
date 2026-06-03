@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
call set_safe_runtime_env.bat

set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "PIP_NO_INPUT=1"
set "PYTHON_INSTALLER_URL=https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"
set "PY_EXE="
set "PY_FLAGS="
set "PY_DESC="

echo ============================================================
echo  SMART PARKING WIFI ONE-CAM RFID LPR - FULL WINDOWS SETUP
echo ============================================================
echo This script installs/downloads what a fresh Windows machine needs:
echo   - Python 3.11 x64 if missing
echo   - Microsoft Visual C++ Redistributable x64
echo   - Python virtual environment
echo   - Torch CPU, Ultralytics YOLO, OpenCV, PaddlePaddle, PaddleOCR
echo   - Stable NumPy 1.26.4 guard
echo   - Sample OCR warm-up to download PaddleOCR weights
echo.
echo Internet is required for first setup.
echo.

call :FIND_PYTHON
if defined PY_EXE goto :PYTHON_READY

echo [PYTHON] Python 3.11 x64 not found. Installing now...
call :INSTALL_PYTHON
if errorlevel 1 goto :ERROR
call :FIND_PYTHON
if not defined PY_EXE (
  echo [ERROR] Python installation finished, but Python 3.11 was still not found.
  echo Try closing this terminal and running 00_FULL_SETUP_WINDOWS.bat again.
  goto :ERROR
)

:PYTHON_READY
echo [PYTHON] Using %PY_DESC%
"%PY_EXE%" %PY_FLAGS% tools\python_compat_check.py
if errorlevel 1 goto :ERROR

echo.
echo [VCREDIST] Installing/checking Microsoft Visual C++ Redistributable x64...
call :INSTALL_VCREDIST

echo.
echo [VENV] Removing old .venv to avoid stale/broken native packages...
if exist .venv rmdir /S /Q .venv

echo [VENV] Creating clean .venv...
"%PY_EXE%" %PY_FLAGS% -m venv .venv
if errorlevel 1 goto :ERROR
set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo [ERROR] Virtual environment not created.
  goto :ERROR
)

echo.
echo [PIP] Upgrading pip/setuptools/wheel...
"%VPY%" -m pip install --upgrade --no-cache-dir pip setuptools wheel
if errorlevel 1 goto :ERROR

echo.
echo [NUMPY] Installing stable NumPy 1.26.4 first...
"%VPY%" -m pip install --no-cache-dir --force-reinstall numpy==1.26.4
if errorlevel 1 goto :ERROR

echo.
echo [TORCH] Installing CPU-only PyTorch stack...
"%VPY%" -m pip install --no-cache-dir torch==2.3.1+cpu torchvision==0.18.1+cpu --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto :ERROR

echo.
echo [PADDLE] Installing PaddlePaddle CPU 3.2.2...
"%VPY%" -m pip install --no-cache-dir paddlepaddle==3.2.2 --index-url https://www.paddlepaddle.org.cn/packages/stable/cpu/ --extra-index-url https://pypi.org/simple
if errorlevel 1 (
  echo [WARN] Official Paddle CPU index failed. Retrying from PyPI...
  "%VPY%" -m pip install --no-cache-dir paddlepaddle==3.2.2
  if errorlevel 1 goto :ERROR
)

echo.
echo [PY PACKAGES] Installing project requirements with Windows constraints...
"%VPY%" -m pip install --no-cache-dir -r requirements_stable_windows.txt -c constraints_windows.txt
if errorlevel 1 goto :ERROR

echo.
echo [GUARD] Forcing NumPy back to 1.26.4 after all packages...
"%VPY%" -m pip install --no-cache-dir --force-reinstall --no-deps numpy==1.26.4
if errorlevel 1 goto :ERROR

echo.
echo [CHECK] Testing isolated imports and Paddle runtime...
"%VPY%" tools\check_install.py
if errorlevel 1 goto :ERROR

echo.
echo [WARMUP] Running sample OCR once. This may download PaddleOCR model weights...
"%VPY%" -m server.main --image samples\original_image.jpg --json
if errorlevel 1 (
  echo.
  echo [WARN] Sample warm-up failed. Setup packages may still be installed.
  echo Try running: fix_numpy2_error.bat, fix_paddle_pir_error.bat, then run_sample.bat
  goto :ERROR
)

echo.
echo ============================================================
echo  SETUP DONE
echo ============================================================
echo Next:
echo   1. Optional: run 01_SETUP_ARDUINO_BOARDS_AND_LIBS.bat
echo   2. Edit firmware\esp32_cam_wifi_capture\wifi_config.h and upload it
echo   3. Edit firmware\board_rfid_servo_esp8266_wifi\wifi_config.h and upload it
echo   4. Edit .env CAMERA_BASE_URL and BOARD_BASE_URL if you changed IPs
echo   5. Run test_wifi_camera.bat and test_wifi_board.bat
echo   6. Run run_wifi_parking.bat
echo.
pause
exit /b 0

:FIND_PYTHON
set "PY_EXE="
set "PY_FLAGS="
set "PY_DESC="
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" tools\python_compat_check.py --quiet >nul 2>nul
  if !errorlevel! equ 0 (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    set "PY_FLAGS="
    set "PY_DESC=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    exit /b 0
  )
)
if exist "%ProgramFiles%\Python311\python.exe" (
  "%ProgramFiles%\Python311\python.exe" tools\python_compat_check.py --quiet >nul 2>nul
  if !errorlevel! equ 0 (
    set "PY_EXE=%ProgramFiles%\Python311\python.exe"
    set "PY_FLAGS="
    set "PY_DESC=%ProgramFiles%\Python311\python.exe"
    exit /b 0
  )
)
py -3.11 tools\python_compat_check.py --quiet >nul 2>nul
if !errorlevel! equ 0 (
  set "PY_EXE=py"
  set "PY_FLAGS=-3.11"
  set "PY_DESC=Python 3.11 via py launcher"
  exit /b 0
)
python tools\python_compat_check.py --quiet >nul 2>nul
if !errorlevel! equ 0 (
  set "PY_EXE=python"
  set "PY_FLAGS="
  set "PY_DESC=python from PATH"
  exit /b 0
)
exit /b 0

:INSTALL_PYTHON
where winget >nul 2>nul
if not errorlevel 1 (
  echo [PYTHON] Trying winget: Python.Python.3.11
  winget install -e --id Python.Python.3.11 --accept-source-agreements --accept-package-agreements
  if !errorlevel! equ 0 exit /b 0
  echo [WARN] winget Python install failed. Trying direct download from python.org...
) else (
  echo [PYTHON] winget not found. Trying direct download from python.org...
)
if not exist .tools mkdir .tools
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $p=Join-Path (Resolve-Path '.tools') 'python-3.11.9-amd64.exe'; Invoke-WebRequest -Uri '%PYTHON_INSTALLER_URL%' -OutFile $p; Start-Process -FilePath $p -ArgumentList '/quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_launcher=1' -Wait"
if errorlevel 1 exit /b 1
exit /b 0

:INSTALL_VCREDIST
where winget >nul 2>nul
if not errorlevel 1 (
  winget install -e --id Microsoft.VCRedist.2015+.x64 --silent --accept-source-agreements --accept-package-agreements
  if !errorlevel! equ 0 exit /b 0
  echo [WARN] winget VC++ install failed. Trying direct Microsoft download...
)
if not exist .tools mkdir .tools
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $p=Join-Path (Resolve-Path '.tools') 'vc_redist.x64.exe'; Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $p; Start-Process -FilePath $p -ArgumentList '/quiet /norestart' -Wait"
exit /b 0

:ERROR
echo.
echo ============================================================
echo  SETUP FAILED
echo ============================================================
echo Read the error above. Common fixes:
echo   - Run CMD/PowerShell as Administrator if VC++ install failed.
echo   - Disable Microsoft Store Python aliases.
echo   - Delete .venv then rerun this file.
echo   - Make sure internet is available.
echo.
pause
exit /b 1
