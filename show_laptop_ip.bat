@echo off
echo Laptop IPv4 addresses:
echo.
ipconfig | findstr /i "IPv4"
echo.
echo Use the same network range for ESP32-CAM and NodeMCU static IPs.
pause
