/*
 * Simulacija pametne brave — NodeMCU ESP8266
 *
 * Namena: laboratorijski IoT uređaj za diplomski rad
 * (analiza mrežnog saobraćaja, sniffing, replay).
 *
 * Ponašanje namerno podseća na jeftine komercijalne brave:
 *  - HTTP bez TLS
 *  - statički API token u zaglavlju / query parametru
 *  - komande bez nonce/timestamp zaštite (podložne replay-u)
 *
 * Arduino IDE:
 *  - Board: NodeMCU 1.0 (ESP-12E Module)
 *  - Dodatne biblioteke nisu potrebne (ESP8266WebServer je u core-u)
 */

#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include "config.h"

ESP8266WebServer server(80);

enum LockState { LOCKED, UNLOCKED };
LockState lockState = LOCKED;

unsigned long commandCount = 0;
String lastAction = "boot";

// --- STATIČKA MREŽNA PODEŠAVANJA ---
// Da bi ARP spoofing radio, brava mora da misli da joj je ruter (Gateway) zapravo Jetson Nano!
IPAddress local_IP(192, 168, 50, 102);   // Fiksna adresa brave
IPAddress gateway(192, 168, 50, 1);      // Jetson Nano IP (ovuda mora da prođe saobraćaj)
IPAddress subnet(255, 255, 255, 0);
IPAddress primaryDNS(8, 8, 8, 8);        // Opcioni DNS

void beep(unsigned int durationMs = 80) {
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, HIGH);
  delay(durationMs);
  digitalWrite(PIN_BUZZER, LOW);
}

void applyOutputs() {
  // Ugrađena LED: LOW = upaljena na većini NodeMCU ploča
  digitalWrite(PIN_STATUS_LED, lockState == LOCKED ? LOW : HIGH);
  digitalWrite(PIN_LOCK_LED, lockState == LOCKED ? HIGH : LOW);
  digitalWrite(PIN_UNLOCK_LED, lockState == UNLOCKED ? HIGH : LOW);
}

bool tokenOk() {
  String headerToken = server.header("X-API-Token");
  if (headerToken.length() == 0) {
    headerToken = server.header("x-api-token");
  }
  String queryToken = server.hasArg("token") ? server.arg("token") : "";
  return headerToken == API_TOKEN || queryToken == API_TOKEN;
}

String stateJson(bool ok, const char *error = nullptr) {
  String body = "{";
  body += "\"ok\":";
  body += ok ? "true" : "false";
  if (!ok && error != nullptr) {
    body += ",\"error\":\"";
    body += error;
    body += "\"";
    body += "}";
    return body;
  }
  body += ",\"device\":\"esp8266-smart-lock\"";
  body += ",\"state\":\"";
  body += (lockState == LOCKED) ? "locked" : "unlocked";
  body += "\"";
  body += ",\"locked\":";
  body += (lockState == LOCKED) ? "true" : "false";
  body += ",\"commands\":";
  body += String(commandCount);
  body += ",\"last_action\":\"";
  body += lastAction;
  body += "\"";
  body += ",\"uptime_s\":";
  body += String(millis() / 1000);
  body += "}";
  return body;
}

void sendUnauthorized() {
  server.send(401, "application/json", stateJson(false, "unauthorized"));
}

void sendState(int httpCode = 200) {
  server.send(httpCode, "application/json", stateJson(true));
}

void setLock(LockState next, const char *actionName) {
  lockState = next;
  commandCount++;
  lastAction = actionName;
  applyOutputs();
  beep(60);
  Serial.printf("[LOCK] action=%s state=%s from=%s\n",
                actionName,
                (lockState == LOCKED) ? "locked" : "unlocked",
                server.client().remoteIP().toString().c_str());
}

void handleRoot() {
  String html =
      "<!DOCTYPE html><html><head><meta charset='utf-8'>"
      "<meta name='viewport' content='width=device-width,initial-scale=1'>"
      "<title>Smart Lock Lab</title>"
      "<style>"
      "body{font-family:system-ui,sans-serif;max-width:420px;margin:2rem auto;padding:0 1rem;}"
      "h1{font-size:1.25rem;} .state{font-size:1.5rem;font-weight:700;margin:1rem 0;}"
      "button{display:block;width:100%;margin:.5rem 0;padding:.9rem;font-size:1rem;border:0;border-radius:8px;}"
      ".lock{background:#b91c1c;color:#fff;} .unlock{background:#15803d;color:#fff;}"
      "code{background:#f3f4f6;padding:.1rem .3rem;border-radius:4px;}"
      "</style></head><body>"
      "<h1>Simulacija pametne brave</h1>"
      "<p>ESP8266 laboratorijski uređaj</p>"
      "<div class='state' id='st'>...</div>"
      "<button class='lock' onclick=\"cmd('lock')\">Zaklju&#269;aj</button>"
      "<button class='unlock' onclick=\"cmd('unlock')\">Otklju&#269;aj</button>"
      "<p>Token (demo): <code id='tok'></code></p>"
      "<script>"
      "const TOKEN='" + String(API_TOKEN) + "';"
      "document.getElementById('tok').textContent=TOKEN;"
      "async function refresh(){"
      " const r=await fetch('/status'); const j=await r.json();"
      " document.getElementById('st').textContent=j.state;"
      "}"
      "async function cmd(a){"
      " await fetch('/'+a,{method:'POST',headers:{'X-API-Token':TOKEN}});"
      " refresh();"
      "}"
      "refresh(); setInterval(refresh,2000);"
      "</script></body></html>";
  server.send(200, "text/html", html);
}

void handleStatus() {
  sendState(200);
}

void handleLock() {
  if (!tokenOk()) {
    sendUnauthorized();
    return;
  }
  setLock(LOCKED, "lock");
  sendState(200);
}

void handleUnlock() {
  if (!tokenOk()) {
    sendUnauthorized();
    return;
  }
  setLock(UNLOCKED, "unlock");
  sendState(200);
}

void handleNotFound() {
  server.send(404, "application/json", stateJson(false, "not_found"));
}

void setupPins() {
  pinMode(PIN_STATUS_LED, OUTPUT);
  pinMode(PIN_LOCK_LED, OUTPUT);
  pinMode(PIN_UNLOCK_LED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  applyOutputs();
}

void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.hostname("esp-smart-lock");
  
  // Forsiramo statičku IP konfiguraciju pre povezivanja!
  if (!WiFi.config(local_IP, gateway, subnet, primaryDNS)) {
    Serial.println("Greška: Nije uspelo postavljanje statičke IP adrese!");
  }

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Povezivanje na WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(400);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("IP adresa brave: ");
  Serial.println(WiFi.localIP());
  Serial.print("Gateway (rutiranje ide preko): ");
  Serial.println(WiFi.gatewayIP());
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("=== ESP8266 Smart Lock (lab) ===");

  setupPins();
  connectWifi();

  // ESP8266 core 3.x: variadic API (ne niz + count)
  server.collectHeaders("X-API-Token", "x-api-token");

  server.on("/", HTTP_GET, handleRoot);
  server.on("/status", HTTP_GET, handleStatus);
  server.on("/lock", HTTP_POST, handleLock);
  server.on("/unlock", HTTP_POST, handleUnlock);
  // GET olakšava ručni test i kasniji replay (curl / browser)
  server.on("/lock", HTTP_GET, handleLock);
  server.on("/unlock", HTTP_GET, handleUnlock);
  server.onNotFound(handleNotFound);

  server.begin();
  Serial.println("HTTP server na portu 80");
  Serial.println("API: GET /status | POST|GET /lock | POST|GET /unlock");
  Serial.println("Auth: header X-API-Token ili ?token=");
}

void loop() {
  server.handleClient();
}