# Wiring Checklist

## ESP32-CAM

- ESP32-CAM AI Thinker powered from 5V power bank or stable 5V supply.
- For upload only: IO0 -> GND, then remove IO0-GND and reset after upload.

## NodeMCU + RC522

| RC522 | NodeMCU |
|---|---|
| SDA / SS | D2 |
| RST | D1 |
| SCK | D5 |
| MISO | D6 |
| MOSI | D7 |
| 3.3V | 3V3 |
| GND | GND |

RC522 must use 3.3V.

## Servo

| Servo | Connection |
|---|---|
| Signal | D4 by default |
| V+ | External 5V buck/supply |
| GND | External GND + NodeMCU GND |

Do not power servo from NodeMCU 3V3/5V pin during real operation. Use an external 5V buck and common GND.
