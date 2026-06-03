@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo  Arduino board cores/libraries setup helper
echo ============================================================
echo This script tries to use arduino-cli from Arduino IDE 2.x or winget.
echo It installs:
echo   - ESP8266 board core
echo   - ESP32 board core
echo   - MFRC522 library
echo   - Servo library
echo.

set "CLI="
call :FIND_CLI
if defined CLI goto :CLI_READY

echo [arduino-cli] Not found. Trying winget install...
where winget >nul 2>nul
if errorlevel 1 goto :NO_CLI
winget install -e --id ArduinoSA.CLI --accept-source-agreements --accept-package-agreements
call :FIND_CLI
if not defined CLI goto :NO_CLI

:CLI_READY
echo [arduino-cli] Using: %CLI%
"%CLI%" version

echo.
echo [config] Initializing/updating arduino-cli config...
"%CLI%" config init --overwrite
"%CLI%" config add board_manager.additional_urls https://arduino.esp8266.com/stable/package_esp8266com_index.json
"%CLI%" config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json

echo.
echo [core] Updating indexes...
"%CLI%" core update-index
if errorlevel 1 goto :ERROR

echo.
echo [core] Installing ESP8266 core...
"%CLI%" core install esp8266:esp8266
if errorlevel 1 goto :ERROR

echo.
echo [core] Installing ESP32 core...
"%CLI%" core install esp32:esp32
if errorlevel 1 goto :ERROR

echo.
echo [library] Installing MFRC522 and Servo...
"%CLI%" lib install MFRC522
"%CLI%" lib install Servo

echo.
echo DONE. Open Arduino IDE and select:
echo   ESP32-CAM: AI Thinker ESP32-CAM / ESP32 Wrover settings if needed
echo   Board: NodeMCU 1.0 (ESP-12E Module) for the ESP8266 gate board
echo.
pause
exit /b 0

:FIND_CLI
set "CLI="
where arduino-cli >nul 2>nul
if !errorlevel! equ 0 (
  for /f "delims=" %%P in ('where arduino-cli 2^>nul') do (
    set "CLI=%%P"
    exit /b 0
  )
)
if exist "%LOCALAPPDATA%\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe" (
  set "CLI=%LOCALAPPDATA%\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
  exit /b 0
)
if exist "%ProgramFiles%\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe" (
  set "CLI=%ProgramFiles%\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
  exit /b 0
)
exit /b 0

:NO_CLI
echo.
echo Could not find/install arduino-cli automatically.
echo Manual Arduino IDE setup:
echo   1. File ^> Preferences ^> Additional Boards Manager URLs:
echo      https://arduino.esp8266.com/stable/package_esp8266com_index.json
echo      https://espressif.github.io/arduino-esp32/package_esp32_index.json
echo   2. Tools ^> Board ^> Boards Manager:
echo      install esp8266, install esp32
echo   3. Sketch ^> Include Library ^> Manage Libraries:
echo      install MFRC522 and Servo
echo.
pause
exit /b 1

:ERROR
echo.
echo Arduino setup failed. You can still install board cores/libraries manually in Arduino IDE.
pause
exit /b 1
