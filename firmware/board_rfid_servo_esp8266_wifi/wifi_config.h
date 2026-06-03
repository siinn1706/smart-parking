#pragma once

// ============================================================
// WiFi configuration for NodeMCU/ESP8266 RFID + Servo board
// Edit before uploading. Keep real passwords out of public GitHub commits.
// ============================================================
#define WIFI_SSID "YOUR_WIFI_SSID"
#define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"

// Recommended: static IP, so the laptop app always knows the board URL.
#define USE_STATIC_IP 1
#define STATIC_IP_A 192
#define STATIC_IP_B 168
#define STATIC_IP_C 1
#define STATIC_IP_D 61
#define GATEWAY_A 192
#define GATEWAY_B 168
#define GATEWAY_C 1
#define GATEWAY_D 1
#define SUBNET_A 255
#define SUBNET_B 255
#define SUBNET_C 255
#define SUBNET_D 0

// ============================================================
// Servo behavior - calibrated safe range
// ============================================================
// NodeMCU LED_BUILTIN is usually D4/GPIO2. If the servo signal is also D4,
// never blink LED_BUILTIN because it will disturb the servo signal.
#define USE_STATUS_LED 0
#define STATUS_LED_PIN LED_BUILTIN
#define STATUS_LED_ON_LEVEL LOW
#define STATUS_LED_OFF_LEVEL HIGH

// Current wiring: Servo signal -> D4.
// If the servo jitters at boot, move signal to D0/D3 and update this macro.
// Avoid D8 unless you understand ESP8266 boot strap pins.
#define SERVO_PIN D4

// Safe boot: do not attach/write servo at startup.
#define SERVO_ATTACH_ON_BOOT 0
#define SERVO_PARK_ON_BOOT 0

// Detach after each movement so servo does not buzz/push against hard stop.
#define SERVO_DETACH_AFTER_MOVE 1

// Hold idle signal LOW after detach. If your hardware behaves better floating, set 0.
#define SERVO_IDLE_PIN_LOW 1

// Narrow pulse limits help avoid over-travel on SG90/MG90S clones.
#define SERVO_MIN_US 700
#define SERVO_MAX_US 2300

// Safe default angles. Calibrate by opening:
//   http://<BOARD_IP>/servo?angle=90&hold=1000
//   http://<BOARD_IP>/set_servo?closed=40&open=135&min=35&max=135
#define SERVO_MIN_ANGLE 35
#define SERVO_MAX_ANGLE 135
#define SERVO_CLOSED_ANGLE 40
#define SERVO_OPEN_ANGLE 135

// Smooth movement reduces violent jumps.
#define SERVO_STEP_DEG 2
#define SERVO_STEP_DELAY_MS 12

#define SERVO_AUTO_CLOSE 1
#define GATE_OPEN_MS 10000
#define SERVO_CLOSE_SETTLE_MS 1200
#define SERVO_ATTACH_SETTLE_MS 120
#define SERVO_DETACH_DELAY_MS 350
#define SERVO_CALIBRATE_HOLD_MS 900

#define CARD_DEBOUNCE_MS 1800
#define CARD_QUEUE_SIZE 8
#define RFID_POLL_MS 50
