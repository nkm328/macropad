#include <Arduino.h>
#include <BleKeyboard.h>

#include "config.h"
#include "input.h"
#include "keymap.h"
#include "ui.h"

BleKeyboard bleKeyboard(BLE_DEVICE_NAME, BLE_MANUFACTURER, 100);

static bool connected = false;

static void runAction(const Action &a) {
#ifdef MACROPAD_SIM
  Serial.printf("action: %s (sim)\n", a.label);
#else
  Serial.printf("action: %s%s\n", a.label, connected ? "" : " (BLE not connected, not sent)");
#endif
  uiShowAction(a.label);
  if (!connected) return;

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

void setup() {
  Serial.begin(115200);
  Serial.println("Macropad boot");

  uiBegin();
  inputBegin();
#ifdef MACROPAD_SIM
  // Wokwi는 블루투스를 시뮬레이션하지 않으므로 BLE를 시작하지 않는다
  Serial.println("SIM mode: BLE disabled, actions are logged only");
  uiSetSimMode();
#else
  bleKeyboard.begin();
#endif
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

  InputEvent ev;
  while (inputPoll(ev)) {
    switch (ev.type) {
      case InputType::KeyDown:
        uiSetKeyPressed(ev.key, true);
        runAction(KEYMAP[ev.key]);
        break;
      case InputType::KeyUp:
        uiSetKeyPressed(ev.key, false);
        break;
      case InputType::EncoderTurn:
        runAction(ev.delta > 0 ? ENC_CW : ENC_CCW);
        break;
      case InputType::EncoderPress:
        runAction(ENC_PRESS);
        break;
      case InputType::None:
        break;
    }
  }

  delay(1);
}
