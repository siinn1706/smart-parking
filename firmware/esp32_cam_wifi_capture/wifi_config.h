#pragma once

// ============================================================
// WiFi configuration for ESP32-CAM
// Edit before uploading. Keep real passwords out of public GitHub commits.
// ============================================================
#define WIFI_SSID "YOUR_WIFI_SSID"
#define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"

// Recommended: static IP, so the laptop app always knows the camera URL.
// If your router is 192.168.0.1, change STATIC_IP_C/GATEWAY_C accordingly.
#define USE_STATIC_IP 1
#define STATIC_IP_A 192
#define STATIC_IP_B 168
#define STATIC_IP_C 1
#define STATIC_IP_D 60
#define GATEWAY_A 192
#define GATEWAY_B 168
#define GATEWAY_C 1
#define GATEWAY_D 1
#define SUBNET_A 255
#define SUBNET_B 255
#define SUBNET_C 255
#define SUBNET_D 0

// Camera orientation. Set to 0/1 to match your mounting direction.
#define CAM_HMIRROR 1
#define CAM_VFLIP 1

// Capture settings.
#define CAMERA_FRAME_SIZE FRAMESIZE_SVGA
#define CAMERA_JPEG_QUALITY 10
#define CAMERA_FLASH_DEFAULT 0
