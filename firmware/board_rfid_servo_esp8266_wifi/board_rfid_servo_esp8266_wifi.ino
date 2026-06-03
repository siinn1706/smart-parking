/*
  ESP8266 NodeMCU WiFi RFID + Servo gate controller for Smart Parking LPR.

  SAFE SERVO BOOT VERSION
  -----------------------
  Important fix:
  - The servo is NOT attached at boot.
  - The firmware does NOT write SERVO_CLOSED_ANGLE during setup.
  - LED_BUILTIN is disabled by default because on NodeMCU it is D4/GPIO2,
    which is also the default servo signal pin in this project. Blinking the
    built-in LED would therefore disturb the servo signal.
  - The servo is attached only when /open or /servo is called, then detached
    after movement so it does not buzz or push against the mechanical stop.

  HTTP endpoints:
    GET /status                         -> JSON status
    GET /pop_card                       -> CARD|<UID>|<seq> once, then NONE
    GET /open?dir=IN&plate=...&conf=... -> starts non-blocking gate open/close sequence
    GET /servo?angle=90&hold=700        -> calibration move, then detach
    GET /relax                          -> detach servo immediately
    GET /deny?reason=...                -> deny response
    GET /busy?msg=...                   -> busy response

  Default static IP in wifi_config.h: http://192.168.1.61
  Edit wifi_config.h before uploading.

  Wiring (NodeMCU labels):
    RC522 SDA/SS -> D2
    RC522 RST    -> D1
    RC522 SCK    -> D5
    RC522 MISO   -> D6
    RC522 MOSI   -> D7
    RC522 3.3V   -> 3V3   (RC522 is 3.3V only)
    RC522 GND    -> GND
    Servo signal -> D4 by default (configurable in wifi_config.h)
    Servo V+     -> external 5V supply/buck
    Servo GND    -> external GND, tied to NodeMCU GND
*/

#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>
#include "wifi_config.h"

#define RFID_SS_PIN D2
#define RFID_RST_PIN D1

#ifndef SERVO_PIN
#define SERVO_PIN D4
#endif

ESP8266WebServer server(80);
MFRC522 rfid(RFID_SS_PIN, RFID_RST_PIN);
Servo gateServo;

String lastUid = "";
unsigned long lastUidMs = 0;
String cardQueueUid[CARD_QUEUE_SIZE];
unsigned long cardQueueSeq[CARD_QUEUE_SIZE];
byte cardQueueHead = 0;
byte cardQueueTail = 0;
byte cardQueueCount = 0;
unsigned long pendingSeq = 0;
unsigned long lastQueuedMs = 0;
unsigned long bootMs = 0;
unsigned long lastRfidPollMs = 0;
bool servoAttached = false;

// Runtime servo calibration values. They can be changed without reflashing via:
//   /set_servo?closed=85&open=125&min=55&max=135
// Defaults are defined in wifi_config.h.
int servoMinAngle = SERVO_MIN_ANGLE;
int servoMaxAngle = SERVO_MAX_ANGLE;
int servoClosedAngle = SERVO_CLOSED_ANGLE;
int servoOpenAngle = SERVO_OPEN_ANGLE;
int currentServoAngle = SERVO_CLOSED_ANGLE;
bool currentServoAngleKnown = false;

enum GateMotionState {
  GATE_IDLE = 0,
  GATE_OPEN_HOLD = 1,
  GATE_CLOSE_SETTLE = 2
};

GateMotionState gateState = GATE_IDLE;
unsigned long gateNextMs = 0;
String gateDirection = "";
String gatePlate = "";
String gateConfidence = "";

static String uidToHex(MFRC522::Uid *uid) {
  String out = "";
  for (byte i = 0; i < uid->size; i++) {
    if (uid->uidByte[i] < 0x10) out += "0";
    out += String(uid->uidByte[i], HEX);
  }
  out.toUpperCase();
  return out;
}

static String urlArg(const char *name, const String &def = "") {
  if (!server.hasArg(name)) return def;
  return server.arg(name);
}

static int intArg(const char *name, int def, int lo, int hi) {
  if (!server.hasArg(name)) return def;
  int value = server.arg(name).toInt();
  if (value < lo) value = lo;
  if (value > hi) value = hi;
  return value;
}

static void blinkLed(int count, int msDelay) {
#if USE_STATUS_LED
  for (int i = 0; i < count; i++) {
    digitalWrite(STATUS_LED_PIN, STATUS_LED_ON_LEVEL);
    delay(msDelay);
    digitalWrite(STATUS_LED_PIN, STATUS_LED_OFF_LEVEL);
    delay(msDelay);
  }
#else
  (void)count;
  (void)msDelay;
#endif
}

static void normalizeServoConfig() {
  servoMinAngle = constrain(servoMinAngle, 0, 180);
  servoMaxAngle = constrain(servoMaxAngle, 0, 180);
  if (servoMinAngle > servoMaxAngle) {
    int t = servoMinAngle;
    servoMinAngle = servoMaxAngle;
    servoMaxAngle = t;
  }
  servoClosedAngle = constrain(servoClosedAngle, servoMinAngle, servoMaxAngle);
  servoOpenAngle = constrain(servoOpenAngle, servoMinAngle, servoMaxAngle);
}

static int clampServoAngle(int angle) {
  normalizeServoConfig();
  angle = constrain(angle, 0, 180);
  return constrain(angle, servoMinAngle, servoMaxAngle);
}

static void servoIdlePin() {
#if SERVO_IDLE_PIN_LOW
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
#else
  pinMode(SERVO_PIN, INPUT);
#endif
}

static void attachServoIfNeeded() {
  if (servoAttached) return;
  gateServo.attach(SERVO_PIN, SERVO_MIN_US, SERVO_MAX_US);
  servoAttached = true;
  delay(SERVO_ATTACH_SETTLE_MS);
}

static void relaxServo() {
  if (servoAttached) {
    delay(SERVO_DETACH_DELAY_MS);
    gateServo.detach();
    servoAttached = false;
  }
  servoIdlePin();
  Serial.println("[SERVO] relaxed/detached");
}

static void writeServoSmooth(int targetAngle) {
  targetAngle = clampServoAngle(targetAngle);
  attachServoIfNeeded();

  if (!currentServoAngleKnown) {
    // First commanded move after boot: do NOT force closed first.
    // Move directly to the requested safe angle.
    gateServo.write(targetAngle);
    currentServoAngle = targetAngle;
    currentServoAngleKnown = true;
    delay(SERVO_ATTACH_SETTLE_MS);
    return;
  }

  int step = SERVO_STEP_DEG;
  if (step < 1) step = 1;
  if (targetAngle < currentServoAngle) step = -step;

  for (int a = currentServoAngle; ; a += step) {
    if ((step > 0 && a >= targetAngle) || (step < 0 && a <= targetAngle)) {
      gateServo.write(targetAngle);
      currentServoAngle = targetAngle;
      break;
    }
    gateServo.write(a);
    delay(SERVO_STEP_DELAY_MS);
    server.handleClient();
    yield();
  }
}

static void moveServoTo(int angle, int holdMs) {
  angle = clampServoAngle(angle);
  if (holdMs < 0) holdMs = 0;
  if (holdMs > 15000) holdMs = 15000;

  Serial.print("[SERVO] safe_angle=");
  Serial.print(angle);
  Serial.print(" hold_ms=");
  Serial.println(holdMs);
  writeServoSmooth(angle);
  delay(holdMs);
}

static String gateStateName() {
  switch (gateState) {
    case GATE_OPEN_HOLD: return "OPEN_HOLD";
    case GATE_CLOSE_SETTLE: return "CLOSE_SETTLE";
    default: return "IDLE";
  }
}

static void queueCard(const String &uid, unsigned long now) {
  pendingSeq++;
  if (cardQueueCount >= CARD_QUEUE_SIZE) {
    // Drop oldest rather than losing the newest physical scan.
    cardQueueHead = (cardQueueHead + 1) % CARD_QUEUE_SIZE;
    cardQueueCount--;
    Serial.println("[CARD_QUEUE] full, dropped oldest event");
  }
  cardQueueUid[cardQueueTail] = uid;
  cardQueueSeq[cardQueueTail] = pendingSeq;
  cardQueueTail = (cardQueueTail + 1) % CARD_QUEUE_SIZE;
  cardQueueCount++;
  lastQueuedMs = now;
}

static bool popQueuedCard(String &uid, unsigned long &seq) {
  if (cardQueueCount == 0) return false;
  uid = cardQueueUid[cardQueueHead];
  seq = cardQueueSeq[cardQueueHead];
  cardQueueUid[cardQueueHead] = "";
  cardQueueSeq[cardQueueHead] = 0;
  cardQueueHead = (cardQueueHead + 1) % CARD_QUEUE_SIZE;
  cardQueueCount--;
  return true;
}

static void startGateMotion(const String &direction, const String &plate, const String &confidence) {
  Serial.print("[GATE] OPEN_NON_BLOCKING ");
  Serial.print(direction);
  Serial.print(" plate=");
  Serial.print(plate);
  Serial.print(" conf=");
  Serial.println(confidence);

  blinkLed(2, 70);

  // SAFE: do not write CLOSED first. Move directly to OPEN only when commanded.
  // Non-blocking: the HTTP server remains responsive while the gate stays open.
  writeServoSmooth(servoOpenAngle);
  gateState = GATE_OPEN_HOLD;
  gateNextMs = millis() + (unsigned long)GATE_OPEN_MS;
  gateDirection = direction;
  gatePlate = plate;
  gateConfidence = confidence;
  Serial.print("[GATE] HOLD_OPEN_MS=");
  Serial.println(GATE_OPEN_MS);
}

static void gateMotionTick() {
  if (gateState == GATE_IDLE) return;
  unsigned long now = millis();
  if ((long)(now - gateNextMs) < 0) return;

  if (gateState == GATE_OPEN_HOLD) {
#if SERVO_AUTO_CLOSE
    Serial.println("[GATE] AUTO_CLOSE");
    writeServoSmooth(servoClosedAngle);
    gateState = GATE_CLOSE_SETTLE;
    gateNextMs = now + (unsigned long)SERVO_CLOSE_SETTLE_MS;
#else
    Serial.println("[GATE] LEFT_OPEN_SERVO_AUTO_CLOSE_DISABLED");
    gateState = GATE_IDLE;
#if SERVO_DETACH_AFTER_MOVE
    relaxServo();
#endif
#endif
    return;
  }

  if (gateState == GATE_CLOSE_SETTLE) {
    Serial.println("[GATE] CLOSED");
    gateState = GATE_IDLE;
#if SERVO_DETACH_AFTER_MOVE
    relaxServo();
#endif
    return;
  }
}

static void connectWiFi() {
#if USE_STATIC_IP
  IPAddress localIp(STATIC_IP_A, STATIC_IP_B, STATIC_IP_C, STATIC_IP_D);
  IPAddress gateway(GATEWAY_A, GATEWAY_B, GATEWAY_C, GATEWAY_D);
  IPAddress subnet(SUBNET_A, SUBNET_B, SUBNET_C, SUBNET_D);
  IPAddress dns(GATEWAY_A, GATEWAY_B, GATEWAY_C, GATEWAY_D);
  if (!WiFi.config(localIp, gateway, subnet, dns)) {
    Serial.println("[WIFI] static IP config failed, continuing with DHCP");
  }
#endif

  WiFi.mode(WIFI_STA);
  WiFi.persistent(false);
  WiFi.setAutoReconnect(true);
  WiFi.setSleepMode(WIFI_NONE_SLEEP);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("[WIFI] connecting");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print('.');
  }
  Serial.println();
  Serial.print("[WIFI] connected. IP=");
  Serial.println(WiFi.localIP());
}

static void handleRoot() {
  String msg = "ESP8266 RFID Servo WiFi Gate OK\n";
  msg += "SAFE_SERVO_BOOT=1\n";
  msg += "Servo is detached at boot and moves only on /open or /servo.\n";
  msg += "Status    : http://" + WiFi.localIP().toString() + "/status\n";
  msg += "Pop card  : http://" + WiFi.localIP().toString() + "/pop_card\n";
  msg += "Open gate : http://" + WiFi.localIP().toString() + "/open?dir=IN&plate=TEST&conf=1.00\n";
  msg += "Calibrate : http://" + WiFi.localIP().toString() + "/servo?angle=90&hold=700\n";
  msg += "Set safe angles: http://" + WiFi.localIP().toString() + "/set_servo?closed=85&open=125&min=55&max=135\n";
  msg += "Relax     : http://" + WiFi.localIP().toString() + "/relax\n";
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "text/plain", msg);
}

static void handleStatus() {
  String body = "{\"device\":\"ESP8266_RFID_SERVO_WIFI\",\"safe_servo_boot\":1,\"ip\":\"" + WiFi.localIP().toString() + "\",";
  body += "\"rssi\":" + String(WiFi.RSSI()) + ",";
  body += "\"uptime_ms\":" + String(millis() - bootMs) + ",";
  body += "\"pending\":" + String(cardQueueCount > 0 ? 1 : 0) + ",";
  body += "\"queue_count\":" + String(cardQueueCount) + ",";
  body += "\"seq\":" + String(pendingSeq) + ",";
  body += "\"servo_attached\":" + String(servoAttached ? 1 : 0) + ",";
  body += "\"servo_pin\":\"" + String(SERVO_PIN) + "\",";
  body += "\"servo_min_angle\":" + String(servoMinAngle) + ",";
  body += "\"servo_max_angle\":" + String(servoMaxAngle) + ",";
  body += "\"servo_closed_angle\":" + String(servoClosedAngle) + ",";
  body += "\"servo_open_angle\":" + String(servoOpenAngle) + ",";
  body += "\"current_servo_angle\":" + String(currentServoAngle) + ",";
  body += "\"gate_state\":\"" + gateStateName() + "\",";
  body += "\"gate_busy\":" + String(gateState == GATE_IDLE ? 0 : 1) + "}";
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "application/json", body);
}

static void handlePopCard() {
  server.sendHeader("Access-Control-Allow-Origin", "*");
  String uid = "";
  unsigned long seq = 0;
  if (!popQueuedCard(uid, seq)) {
    server.send(200, "text/plain", "NONE");
    return;
  }
  String resp = "CARD|" + uid + "|" + String(seq);
  server.send(200, "text/plain", resp);
}

static void handleOpen() {
  String direction = urlArg("dir", "IN");
  String plate = urlArg("plate", "UNKNOWN");
  String conf = urlArg("conf", "0.00");
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "text/plain", "ACK|OPEN|" + direction + "|" + plate + "|" + conf);
  startGateMotion(direction, plate, conf);
}

static void handleServo() {
  int angle = intArg("angle", servoOpenAngle, 0, 180);
  int holdMs = intArg("hold", SERVO_CALIBRATE_HOLD_MS, 0, 15000);
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "text/plain", "ACK|SERVO|" + String(angle) + "|" + String(holdMs));
  moveServoTo(angle, holdMs);
#if SERVO_DETACH_AFTER_MOVE
  relaxServo();
#endif
}

static void handleSetServo() {
  if (server.hasArg("min")) servoMinAngle = server.arg("min").toInt();
  if (server.hasArg("max")) servoMaxAngle = server.arg("max").toInt();
  if (server.hasArg("closed")) servoClosedAngle = server.arg("closed").toInt();
  if (server.hasArg("open")) servoOpenAngle = server.arg("open").toInt();
  normalizeServoConfig();

  String body = "{\"ok\":1";
  body += ",\"min\":" + String(servoMinAngle);
  body += ",\"max\":" + String(servoMaxAngle);
  body += ",\"closed\":" + String(servoClosedAngle);
  body += ",\"open\":" + String(servoOpenAngle);
  body += "}";

  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "application/json", body);
}

static void handleRelax() {
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "text/plain", "ACK|RELAX");
  relaxServo();
}

static void handleDeny() {
  String reason = urlArg("reason", "DENY");
  Serial.print("[DENY] ");
  Serial.println(reason);
  blinkLed(4, 70);
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "text/plain", "ACK|DENY|" + reason);
}

static void handleBusy() {
  String msg = urlArg("msg", "BUSY");
  Serial.print("[BUSY] ");
  Serial.println(msg);
  blinkLed(1, 50);
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "text/plain", "ACK|BUSY|" + msg);
}

static void checkRFID() {
  unsigned long nowPoll = millis();
  if (nowPoll - lastRfidPollMs < RFID_POLL_MS) return;
  lastRfidPollMs = nowPoll;

  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  String uid = uidToHex(&rfid.uid);
  unsigned long now = millis();
  if (uid != lastUid || now - lastUidMs > CARD_DEBOUNCE_MS) {
    queueCard(uid, now);
    lastUid = uid;
    lastUidMs = now;
    Serial.print("[CARD] ");
    Serial.print(uid);
    Serial.print(" seq=");
    Serial.println(pendingSeq);
    blinkLed(1, 60);
  }

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
}

void setup() {
  bootMs = millis();

#if USE_STATUS_LED
  pinMode(STATUS_LED_PIN, OUTPUT);
  digitalWrite(STATUS_LED_PIN, STATUS_LED_OFF_LEVEL);
#endif

  // SAFE SERVO BOOT: leave servo signal pin high-Z at startup.
  // Do not attach servo and do not write SERVO_CLOSED_ANGLE here.
  servoIdlePin();

  Serial.begin(115200);
  delay(500);

  Serial.println();
  Serial.println("[BOOT] ESP8266 WiFi RFID Servo Gate firmware - SAFE SERVO BOOT");
  Serial.println("[SERVO] Detached at boot. It will move only on /open or /servo.");

  SPI.begin();
  rfid.PCD_Init();

#if SERVO_ATTACH_ON_BOOT
  Serial.println("[SERVO] SERVO_ATTACH_ON_BOOT=1, attaching by config");
  attachServoIfNeeded();
#if SERVO_PARK_ON_BOOT
  Serial.println("[SERVO] SERVO_PARK_ON_BOOT=1, parking by config");
  gateServo.write(SERVO_CLOSED_ANGLE);
  delay(SERVO_CLOSE_SETTLE_MS);
#endif
#if SERVO_DETACH_AFTER_MOVE
  relaxServo();
#endif
#endif

  connectWiFi();

  server.on("/", HTTP_GET, handleRoot);
  server.on("/status", HTTP_GET, handleStatus);
  server.on("/pop_card", HTTP_GET, handlePopCard);
  server.on("/open", HTTP_GET, handleOpen);
  server.on("/servo", HTTP_GET, handleServo);
  server.on("/set_servo", HTTP_GET, handleSetServo);
  server.on("/relax", HTTP_GET, handleRelax);
  server.on("/deny", HTTP_GET, handleDeny);
  server.on("/busy", HTTP_GET, handleBusy);
  server.begin();

  Serial.println("[HTTP] server started");
  Serial.print("[READY] BOARD_BASE_URL=http://");
  Serial.println(WiFi.localIP());
}

void loop() {
  server.handleClient();
  checkRFID();
  gateMotionTick();
  server.handleClient();
  yield();
  delay(1);
}
