// Healix home alarm: ESP32-S3 + 16x2 screen + buzzer + button.
//
// Every 10 seconds it asks the Healix server for the doses of the next 24 hours. When one is due the screen shows
// it and the buzzer rings. Short press: taken. Hold for 1.2 seconds: remind me again in 10 minutes.
// If the connection drops, doses it already knows still ring, and presses are sent when it is back.
//
// Arduino IDE: board "ESP32S3 Dev Module". No extra library is needed except LiquidCrystal.

#include <HTTPClient.h>
#include <LiquidCrystal.h>
#include <WiFi.h>
#if __has_include("config.h")
#include "config.h"
#else
#error "Copy config.example.h to config.h and fill it in"
#endif

const int MAX_DOSES = 12, MAX_ANSWERS = 8;
const uint32_t POLL_MS = 10000, LOUD_MS = 120000, HOLD_MS = 1200, SNOOZE_S = 600, GIVE_UP_S = 1800;
const int BOOT_BUTTON = 0;

struct Dose { char id[21]; uint32_t at; char planned[6]; char name[61]; char amount[31]; };
struct Answer { char id[21]; bool taken; uint32_t pressedAt; };
enum Link { CONNECTING, ONLINE, NO_WIFI, NO_SERVER, BAD_KEY };

LiquidCrystal lcd(PIN_LCD_RS, PIN_LCD_E, PIN_LCD_D4, PIN_LCD_D5, PIN_LCD_D6, PIN_LCD_D7);

// Shared by the network task and loop(); only touched while holding `lock`.
SemaphoreHandle_t lock;
Dose doses[MAX_DOSES];
int doseCount = 0;
Answer answers[MAX_ANSWERS];
int answerCount = 0;
uint32_t serverTime = 0, syncedAt = 0;       // serverTime 0: the time is not known yet
int32_t zoneOffset = 0;
Link state = CONNECTING;

void take() { xSemaphoreTake(lock, portMAX_DELAY); }
void give() { xSemaphoreGive(lock); }
uint32_t timeNow() { return serverTime ? serverTime + (millis() - syncedAt) / 1000 : 0; }

// ------------------------------------------------------------------ network (runs on its own, so the alarm never waits)

// Cuts the next field, up to `end`, out of `p`.
char *field(char *&p, char end) {
  char *start = p;
  while (*p && *p != end) p++;
  if (*p) *p++ = 0;
  return start;
}

bool readDoses(char *text) {
  char *p = text;
  char *head = field(p, '\n');
  if (strcmp(field(head, '|'), "HEALIX") != 0) return false;
  uint32_t now = strtoul(field(head, '|'), nullptr, 10);
  if (!now) return false;
  take();
  serverTime = now;
  syncedAt = millis();
  zoneOffset = strtol(head, nullptr, 10);
  doseCount = 0;
  while (*p && doseCount < MAX_DOSES) {
    char *line = field(p, '\n');
    Dose d = {};
    strlcpy(d.id, field(line, '|'), sizeof d.id);
    d.at = strtoul(field(line, '|'), nullptr, 10);
    strlcpy(d.planned, field(line, '|'), sizeof d.planned);
    strlcpy(d.name, field(line, '|'), sizeof d.name);
    strlcpy(d.amount, line, sizeof d.amount);
    if (!d.id[0] || !d.at) continue;
    // A button pressed a moment ago counts, even if the server has not heard of it yet.
    bool taken = false;
    for (int i = 0; i < answerCount; i++) {
      if (strcmp(answers[i].id, d.id) != 0) continue;
      if (answers[i].taken) taken = true;
      else d.at = max(d.at, now - (millis() - answers[i].pressedAt) / 1000 + SNOOZE_S);
    }
    if (!taken) doses[doseCount++] = d;
  }
  give();
  return true;
}

int call(const char *method, const String &path, String *body) {
  HTTPClient http;
  http.setConnectTimeout(4000);
  http.setTimeout(6000);
  String url = String(SERVER) + "/api/device/doses" + path;
  bool secure = url.startsWith("https://");
  if (secure && !ROOT_CA[0]) {
    Serial.println("An https server needs ROOT_CA in config.h");
    return -1;
  }
  if (!(secure ? http.begin(url, ROOT_CA) : http.begin(url))) return -1;
  http.addHeader("Authorization", "Bearer " DEVICE_KEY);
  int code = http.sendRequest(method);
  if (body && code == 200) *body = http.getString();
  http.end();
  return code;
}

Link stateFor(int code) { return code == 401 ? BAD_KEY : code >= 200 && code < 500 ? ONLINE : NO_SERVER; }

// Sends button presses in order. Returns false when one has to wait for a better connection.
bool sendAnswers() {
  while (true) {
    take();
    bool any = answerCount > 0;
    Answer a = any ? answers[0] : Answer{};
    give();
    if (!any) return true;
    bool stale = !a.taken && millis() - a.pressedAt > SNOOZE_S * 1000;      // that snooze is already over
    if (!stale) {
      int code = call("POST", String("/") + a.id + (a.taken ? "/taken" : "/snooze"), nullptr);
      Serial.printf("Dose %s %s: %d\n", a.id, a.taken ? "taken" : "snoozed", code);
      if (code != 200 && code != 404 && code != 409) {
        take();
        state = stateFor(code);
        if (state == ONLINE) state = NO_SERVER;
        if (state == BAD_KEY) doseCount = 0;
        give();
        return false;
      }
    }
    take();
    for (int i = 1; i < answerCount; i++) answers[i - 1] = answers[i];
    answerCount--;
    give();
  }
}

void networkTask(void *) {
  Link shown = CONNECTING;
  while (true) {
    if (WiFi.status() != WL_CONNECTED) {
      take();
      if (state != CONNECTING || millis() > 20000) state = NO_WIFI;
      give();
    } else if (sendAnswers()) {
      String body;
      int code = call("GET", "", &body);
      bool ok = code == 200 && readDoses(&body[0]);
      take();
      state = ok ? ONLINE : code == 401 ? BAD_KEY : NO_SERVER;
      if (state == BAD_KEY) doseCount = 0;       // removed on the website: stop showing this person's medicines
      give();
      if (!ok) Serial.printf("Server answered %d\n", code);
    }
    if (state != shown) {
      shown = state;
      Serial.printf("State %d, address %s\n", shown, WiFi.localIP().toString().c_str());
    }
    ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(POLL_MS));       // a button press wakes it early
  }
}
TaskHandle_t network;

// ------------------------------------------------------------------ screen, buzzer, button

void show(int row, const String &text) {
  static String now[2];
  String line = text;
  if (line.length() > 16) {                                  // slide long text, with a pause at the start
    int extra = line.length() - 16, step = (millis() / 350) % (extra + 8);
    line = line.substring(constrain(step - 4, 0, extra));
  }
  line = line.substring(0, 16);
  while (line.length() < 16) line += ' ';
  if (line == now[row]) return;
  now[row] = line;
  lcd.setCursor(0, row);
  lcd.print(line);
}

void buzz(bool on) {
  static bool was = false;
  if (on == was) return;
  was = on;
#if BUZZER_ACTIVE
  digitalWrite(PIN_BUZZER, on);
#else
  if (on) tone(PIN_BUZZER, 2700);
  else noTone(PIN_BUZZER);
#endif
}

String clockText() {
  uint32_t t = timeNow();
  if (!t) return "--:--";
  t = (t + zoneOffset) % 86400;
  char s[6];
  snprintf(s, sizeof s, "%02u:%02u", (unsigned)(t / 3600), (unsigned)(t / 60 % 60));
  return s;
}

void answer(const char *id, bool taken) {
  take();
  if (answerCount < MAX_ANSWERS) {
    Answer &a = answers[answerCount++];
    strlcpy(a.id, id, sizeof a.id);
    a.taken = taken;
    a.pressedAt = millis();
    for (int i = 0; i < doseCount; i++) {
      if (strcmp(doses[i].id, id) != 0) continue;
      if (taken) {
        for (int j = i + 1; j < doseCount; j++) doses[j - 1] = doses[j];
        doseCount--;
      } else {
        doses[i].at = timeNow() + SNOOZE_S;
      }
      break;
    }
  }
  give();
  xTaskNotifyGive(network);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(BOOT_BUTTON, INPUT_PULLUP);
  lcd.begin(16, 2);
  show(0, "Healix");
  show(1, "Starting...");
  buzz(true);                                                // a short beep: the buzzer works
  delay(150);
  buzz(false);
  lock = xSemaphoreCreateMutex();
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_NAME, WIFI_PASSWORD);
  xTaskCreatePinnedToCore(networkTask, "network", 12288, nullptr, 1, &network, 0);
}

void loop() {
  static char ringing[33] = "", pressedId[21] = "";
  static uint32_t ringStart = 0, pressStart = 0, noteUntil = 0;
  static bool pressed = false, held = false;
  static String note;

  // What is due now, and what comes next?
  take();
  uint32_t now = timeNow();
  Link link = state;
  Dose due = {}, next = {};
  for (int i = 0; i < doseCount; i++) {
    const Dose &d = doses[i];
    if (d.at > now) {
      if (!next.at || d.at < next.at) next = d;
    } else if (now - d.at < GIVE_UP_S && (!due.at || d.at < due.at)) {
      due = d;
    }
  }
  give();

  // Button. The dose is remembered when the press starts, so a dose that appears meanwhile is never confirmed.
  bool down = !digitalRead(PIN_BUTTON) || !digitalRead(BOOT_BUTTON);
  if (down && !pressed) {
    pressed = true;
    held = false;
    pressStart = millis();
    strlcpy(pressedId, due.id, sizeof pressedId);
  } else if (pressed) {
    uint32_t length = millis() - pressStart;
    bool hold = down && !held && length >= HOLD_MS, tap = !down && !held && length >= 40;
    if ((hold || tap) && pressedId[0]) {
      answer(pressedId, tap);
      note = tap ? "Taken. Well done" : "Again in 10 min";
      noteUntil = millis() + 2500;
      due = {};
    }
    if (hold) held = true;
    if (!down) pressed = false;
  }

  if ((int32_t)(noteUntil - millis()) > 0) {
    buzz(false);
    show(0, note);
    show(1, "");
  } else if (due.at) {
    char key[33];
    snprintf(key, sizeof key, "%s:%lu", due.id, (unsigned long)due.at);
    if (strcmp(key, ringing) != 0) {
      strlcpy(ringing, key, sizeof ringing);
      ringStart = millis();
      Serial.printf("Ringing for dose %s\n", due.id);
    }
    uint32_t t = millis() - ringStart;                       // two loud minutes, then a reminder every 15 seconds
    bool sound = t < LOUD_MS ? t % 1000 < 600 && t % 200 < 120 : t % 15000 < 300;
    buzz(sound && !pressed);
    show(0, String("Medicine   ") + due.planned);
    show(1, String(due.name) + ", " + due.amount);
  } else {
    buzz(pressed && !pressedId[0] && !held && millis() - pressStart > 40);     // press with nothing due: sound test
    const char *title[] = {"Connecting", "Healix", "No Wi-Fi", "No server", "Key refused"};
    show(0, String(title[link]) + String("           ").substring(strlen(title[link])) + clockText());
    show(1, link == BAD_KEY ? String("Add device again")
            : next.at       ? String("Next ") + next.planned + " " + next.name
            : now           ? String("No doses today")
                            : String("Please wait"));
  }
  delay(20);
}
