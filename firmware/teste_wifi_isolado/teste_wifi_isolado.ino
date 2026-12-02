#include <Arduino.h>
#include <WiFi.h>
#include <Preferences.h>
#include <atomic>
#include <cstring>

// Read only the existing Laylay provisioning record. Never print credentials.
struct ConfigWifi {
  uint32_t versao;
  char ssid[33], senha[64], token[65];
};
ConfigWifi cfg = {};
std::atomic<unsigned> disconnectReason{0}, disconnectCount{0}, assocCount{0}, ipCount{0};
unsigned lastDisconnect = 0, lastAssoc = 0, lastIp = 0;
uint32_t startAt = 0, lastReport = 0;
bool started = false;
unsigned attempt = 0;

void safePins() {
  // DRV8833 sleep LOW; all bridge inputs LOW. No PWM or motor commands.
  digitalWrite(7, LOW); pinMode(7, OUTPUT);
  for (int p : {1,2,3,4}) { digitalWrite(p, LOW); pinMode(p, OUTPUT); }
}
bool loadConfig() {
  Preferences prefs;
  if (!prefs.begin("laylay-wifi", true)) return false;
  bool ok = prefs.getBytesLength("rede") == sizeof(cfg)
    && prefs.getBytes("rede", &cfg, sizeof(cfg)) == sizeof(cfg);
  prefs.end();
  return ok && cfg.versao == 1 && cfg.ssid[0]
    && memchr(cfg.ssid, 0, sizeof(cfg.ssid))
    && memchr(cfg.senha, 0, sizeof(cfg.senha));
}
void onEvent(WiFiEvent_t event, WiFiEventInfo_t info) {
  if (event == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) {
    disconnectReason.store(info.wifi_sta_disconnected.reason);
    disconnectCount.fetch_add(1);
  } else if (event == ARDUINO_EVENT_WIFI_STA_CONNECTED) {
    assocCount.fetch_add(1);
  } else if (event == ARDUINO_EVENT_WIFI_STA_GOT_IP) {
    ipCount.fetch_add(1);
  }
}
void beginAttempt() {
  ++attempt;
  Serial.printf("DIAG ATTEMPT %u MS %lu\n", attempt, (unsigned long)millis());
  wl_status_t status = WiFi.begin(cfg.ssid, cfg.senha);
  Serial.printf("DIAG BEGIN_STATUS %d\n", (int)status);
  startAt = millis();
}
void setup() {
  safePins();
  Serial.begin(115200);
  delay(1200);
  Serial.println("DIAG WIFI_ONLY_V1");
  if (!loadConfig()) { Serial.println("DIAG NVS_INVALID_OR_ABSENT"); return; }
  Serial.printf("DIAG NVS_OK SSID_LEN %u PASSWORD_PRESENT %u\n",
    (unsigned)strlen(cfg.ssid), cfg.senha[0] ? 1 : 0);
  WiFi.persistent(false);
  WiFi.onEvent(onEvent);
  if (!WiFi.mode(WIFI_STA)) { Serial.println("DIAG MODE_FAILED"); return; }
  WiFi.setAutoReconnect(false);
  Serial.printf("DIAG SLEEP_DISABLED %u\n", WiFi.setSleep(false) ? 1 : 0);
  WiFi.setHostname("laylay-wifi-diag");
  started = true;
  beginAttempt();
}
void loop() {
  if (!started) { delay(250); return; }
  unsigned d = disconnectCount.load(), a = assocCount.load(), i = ipCount.load();
  if (d != lastDisconnect) { lastDisconnect = d; Serial.printf("DIAG DISCONNECTED COUNT %u REASON %u MS %lu\n", d, disconnectReason.load(), (unsigned long)millis()); }
  if (a != lastAssoc) { lastAssoc = a; Serial.printf("DIAG ASSOCIATED COUNT %u MS %lu\n", a, (unsigned long)millis()); }
  if (i != lastIp) { lastIp = i; Serial.printf("DIAG GOT_IP COUNT %u MS %lu\n", i, (unsigned long)millis()); }
  if (millis() - lastReport >= 2000) {
    lastReport = millis();
    Serial.printf("DIAG STATUS %d ATTEMPT %u REASON %u ASSOC %u IP %u\n", (int)WiFi.status(), attempt, disconnectReason.load(), a, i);
    if (WiFi.status() == WL_CONNECTED) Serial.printf("DIAG CONNECTED IP %s RSSI %ld CHANNEL %ld\n", WiFi.localIP().toString().c_str(), (long)WiFi.RSSI(), (long)WiFi.channel());
  }
  if (WiFi.status() != WL_CONNECTED && attempt < 3 && millis() - startAt >= 30000) beginAttempt();
  delay(20);
}
