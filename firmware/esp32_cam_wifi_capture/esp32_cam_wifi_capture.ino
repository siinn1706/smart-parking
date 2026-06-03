/*
  ESP32-CAM AI Thinker WiFi HTTP camera for Smart Parking LPR.

  After upload, the ESP32-CAM can be powered from a power bank.
  It connects to WiFi and serves:
    GET /capture        -> JPEG image
    GET /status         -> plain/json-ish status
    GET /flash?on=1     -> enable flash for captures
    GET /flash?on=0     -> disable flash for captures

  Default static IP in wifi_config.h: http://192.168.1.60
  Edit wifi_config.h before uploading.
*/

#include <WiFi.h>
#include <WebServer.h>
#include "esp_camera.h"
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"

#define CAMERA_MODEL_AI_THINKER
#include "camera_pins.h"
#include "wifi_config.h"

WebServer server(80);
bool flashEnabled = CAMERA_FLASH_DEFAULT;

static void flashWrite(bool on) {
#if defined(LED_GPIO_NUM)
  digitalWrite(LED_GPIO_NUM, on ? HIGH : LOW);
#endif
}

static bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;

  if (psramFound()) {
    config.frame_size = CAMERA_FRAME_SIZE;
    config.jpeg_quality = CAMERA_JPEG_QUALITY;
    config.fb_count = 2;
    config.fb_location = CAMERA_FB_IN_PSRAM;
    config.grab_mode = CAMERA_GRAB_LATEST;
  } else {
    config.frame_size = FRAMESIZE_VGA;
    config.jpeg_quality = 12;
    config.fb_count = 1;
    config.fb_location = CAMERA_FB_IN_DRAM;
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[CAM] init failed: 0x%x\n", err);
    return false;
  }

  sensor_t *s = esp_camera_sensor_get();
  if (s) {
    s->set_brightness(s, 0);
    s->set_contrast(s, 1);
    s->set_saturation(s, 0);
    s->set_whitebal(s, 1);
    s->set_awb_gain(s, 1);
    s->set_exposure_ctrl(s, 1);
    s->set_gain_ctrl(s, 1);
    s->set_hmirror(s, CAM_HMIRROR);
    s->set_vflip(s, CAM_VFLIP);
  }
  return true;
}

static void connectWiFi() {
#if USE_STATIC_IP
  IPAddress localIp(STATIC_IP_A, STATIC_IP_B, STATIC_IP_C, STATIC_IP_D);
  IPAddress gateway(GATEWAY_A, GATEWAY_B, GATEWAY_C, GATEWAY_D);
  IPAddress subnet(SUBNET_A, SUBNET_B, SUBNET_C, SUBNET_D);
  if (!WiFi.config(localIp, gateway, subnet)) {
    Serial.println("[WIFI] static IP config failed, continuing with DHCP");
  }
#endif

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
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
  String html = "ESP32-CAM WiFi LPR Camera OK\n";
  html += "Capture: http://" + WiFi.localIP().toString() + "/capture\n";
  html += "Status : http://" + WiFi.localIP().toString() + "/status\n";
  server.send(200, "text/plain", html);
}

static void handleStatus() {
  String body = "{\"device\":\"ESP32_CAM_WIFI\",\"ip\":\"" + WiFi.localIP().toString() + "\",";
  body += "\"rssi\":" + String(WiFi.RSSI()) + ",";
  body += "\"psram\":" + String(psramFound() ? 1 : 0) + ",";
  body += "\"flash\":" + String(flashEnabled ? 1 : 0) + "}";
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "application/json", body);
}

static void handleFlash() {
  if (server.hasArg("on")) {
    String v = server.arg("on");
    flashEnabled = (v == "1" || v == "true" || v == "on");
  }
  flashWrite(false);
  server.send(200, "text/plain", flashEnabled ? "FLASH|1" : "FLASH|0");
}

static void handleCapture() {
  // Discard one frame so exposure/AGC has fresher data.
  camera_fb_t *oldFb = esp_camera_fb_get();
  if (oldFb) {
    esp_camera_fb_return(oldFb);
    delay(20);
  }

  if (flashEnabled) {
    flashWrite(true);
    delay(120);
  }

  camera_fb_t *fb = esp_camera_fb_get();

  if (flashEnabled) {
    flashWrite(false);
  }

  if (!fb) {
    server.send(500, "text/plain", "ERR|CAPTURE_FAILED");
    return;
  }
  if (fb->format != PIXFORMAT_JPEG || fb->len < 1024) {
    esp_camera_fb_return(fb);
    server.send(500, "text/plain", "ERR|BAD_FRAME");
    return;
  }

  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.sendHeader("Cache-Control", "no-store");
  server.setContentLength(fb->len);
  server.send(200, "image/jpeg", "");
  WiFiClient client = server.client();
  client.write(fb->buf, fb->len);
  esp_camera_fb_return(fb);
}

void setup() {
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);
  Serial.begin(115200);
  Serial.setDebugOutput(false);
  delay(500);

#if defined(LED_GPIO_NUM)
  pinMode(LED_GPIO_NUM, OUTPUT);
  flashWrite(false);
#endif

  Serial.println();
  Serial.println("[BOOT] ESP32-CAM WiFi capture firmware");
  if (!initCamera()) {
    Serial.println("[BOOT] Camera failed. Restarting in 5s.");
    delay(5000);
    ESP.restart();
  }
  connectWiFi();

  server.on("/", HTTP_GET, handleRoot);
  server.on("/status", HTTP_GET, handleStatus);
  server.on("/capture", HTTP_GET, handleCapture);
  server.on("/flash", HTTP_GET, handleFlash);
  server.begin();

  Serial.println("[HTTP] server started");
  Serial.print("[READY] CAMERA_BASE_URL=http://");
  Serial.println(WiFi.localIP());
}

void loop() {
  server.handleClient();
  delay(2);
}
