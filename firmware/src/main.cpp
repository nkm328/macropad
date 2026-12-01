#include <Arduino.h>
#include <BleKeyboard.h>

#include "config.h"
#include "input.h"
#include "keymap.h"
#include "labels.h"
#include "serial_link.h"
#include "ui.h"

BleKeyboard bleKeyboard(BLE_DEVICE_NAME, BLE_MANUFACTURER, 100);

static bool connected = false;

// BLE가 연결되어 있으면 BLE로, 아니면 USB 시리얼(@ 프로토콜)로 보낸다. 중복 입력을 막기 위해 둘 중 하나만 사용.
static void runAction(const Action &a, uint8_t labelIdx) {
  Serial.printf("action: %s via %s\n", labelGet(labelIdx), connected ? "BLE" : "serial");
  uiShowAction(labelGet(labelIdx));
  if (!connected) {
    serialSendAction(a);
    return;
  }

  switch (a.type) {
    case ActionType::Combo:
      for (uint8_t m : a.mods)
        if (m) bleKeyboard.press(m);
      bleKeyboard.press(a.key);
      delay(10);
      bleKeyboard.releaseAll();
      break;
    case ActionType::Media:
      bleKeyboard.write(a.media);
      break;
    case ActionType::Text:
      bleKeyboard.print(a.text);
      break;
    case ActionType::None:
      break;
  }
}

// PC(브리지)에서 오는 줄 처리. 현재는 "@LABEL <번호> <이름>"만 지원
static void handleHostLine(char *line) {
  if (strncmp(line, "@LABEL ", 7) != 0) return;
  char *p = line + 7;
  char *end;
  long idx = strtol(p, &end, 10);
  if (end == p || idx < 0 || idx >= LABEL_COUNT) return;
  while (*end == ' ') end++;
  if (labelSet(idx, end) && idx < KEY_COUNT) uiSetKeyPressed(idx, false);  // 키 칸 다시 그리기
}

static void pollHostSerial() {
  static char buf[64];
  static size_t len = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      buf[len] = '\0';
      if (len) handleHostLine(buf);
      len = 0;
    } else if (len < sizeof(buf) - 1) {
      buf[len++] = c;
    }
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println("Macropad boot");

  labelsBegin();
  uiBegin();
  inputBegin();
#ifdef MACROPAD_SIM
  // Wokwi는 블루투스를 시뮬레이션하지 않으므로 BLE를 시작하지 않는다
  Serial.println("SIM mode: BLE disabled, actions are sent over serial");
  uiSetSimMode();
#else
  bleKeyboard.begin();
#endif
  Serial.println("@HELLO");  // 브리지에 키 이름 요청
}

void loop() {
#ifdef MACROPAD_SIM
  bool now = false;
#else
  bool now = bleKeyboard.isConnected();
#endif
  if (now != connected) {
    connected = now;
    Serial.println(connected ? "BLE connected" : "BLE disconnected");
    uiSetConnected(connected);
  }

  pollHostSerial();

  InputEvent ev;
  while (inputPoll(ev)) {
    switch (ev.type) {
      case InputType::KeyDown:
        uiSetKeyPressed(ev.key, true);
        runAction(KEYMAP[ev.key], ev.key);
        break;
      case InputType::KeyUp:
        uiSetKeyPressed(ev.key, false);
        break;
      case InputType::EncoderTurn:
        if (ev.delta > 0)
          runAction(ENC_CW, LABEL_ENC_CW);
        else
          runAction(ENC_CCW, LABEL_ENC_CCW);
        break;
      case InputType::EncoderPress:
        runAction(ENC_PRESS, LABEL_ENC_PRESS);
        break;
      case InputType::None:
        break;
    }
  }

  delay(1);
}
