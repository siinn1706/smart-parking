@echo off
setlocal EnableExtensions
cd /d "%~dp0"
call set_safe_runtime_env.bat

echo ============================================================
echo Smart Parking LPR - Fix PaddleOCR CPU PIR/oneDNN error
echo ============================================================
echo This fixes:
echo   ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute...]
echo by downgrading PaddlePaddle from 3.3.x to 3.2.2.
echo.

set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo [ERROR] .venv not found. Run install_windows.bat or repair_dll_error.bat first.
  pause
  exit /b 1
)

echo [1/5] Current versions:
"%VPY%" -c "import sys; print(sys.version); import paddle; print('paddle', paddle.__version__)" 2>nul

echo.
echo [2/5] Removing known-bad Paddle/PaddleOCR stack ...
"%VPY%" -m pip uninstall -y paddlepaddle paddlepaddle-gpu paddleocr paddlex paddleclas >nul 2>nul

echo [3/5] Installing PaddlePaddle 3.2.2 CPU from official Paddle index ...
"%VPY%" -m pip install --no-cache-dir --force-reinstall paddlepaddle==3.2.2 numpy==1.26.4 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
if errorlevel 1 (
  echo [WARN] Paddle official index failed. Retrying with PyPI ...
  "%VPY%" -m pip install --no-cache-dir --force-reinstall paddlepaddle==3.2.2 numpy==1.26.4
  if errorlevel 1 goto :ERROR
)

echo [4/5] Installing PaddleOCR 3.6.0 and project OCR dependencies ...
echo      Important: keep numpy pinned to 1.26.4 for Torch/YOLO compatibility.
"%VPY%" -m pip install --no-cache-dir --force-reinstall -c constraints_windows.txt paddleocr==3.6.0 numpy==1.26.4
if errorlevel 1 goto :ERROR

echo [4b/5] Re-pinning PaddlePaddle 3.2.2 and NumPy 1.26.4 after dependency resolution ...
"%VPY%" -m pip install --no-cache-dir --force-reinstall paddlepaddle==3.2.2 numpy==1.26.4 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
if errorlevel 1 (
  "%VPY%" -m pip install --no-cache-dir --force-reinstall paddlepaddle==3.2.2 numpy==1.26.4
  if errorlevel 1 goto :ERROR
)

echo [4c/5] Final NumPy downgrade guard ...
"%VPY%" -m pip install --no-cache-dir --force-reinstall numpy==1.26.4
if errorlevel 1 goto :ERROR

echo [5/5] Checking install ...
"%VPY%" tools\check_install.py
if errorlevel 1 goto :ERROR

echo.
echo FIX DONE. Now run:
echo   run_sample.bat
echo   run_parking.bat
echo.
pause
exit /b 0

:ERROR
echo.
echo FIX FAILED. If this still fails, run repair_dll_error.bat to rebuild .venv cleanly.
pause
exit /b 1
