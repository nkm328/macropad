#include <Arduino.h>
#include <Keyboard.h>
#include <LittleFS.h>

#include "backlight.h"
#include "config.h"
#include "input.h"
#include "keymap.h"
#include "icons.h"
#include "idle.h"
#include "labels.h"
#include "ota.h"
#include "ui.h"


// 프로필 엔코더 이벤트 번호 (0~8은 labels.h의 키/매크로 엔코더)
constexpr uint8_t EV_PROFILE_NEXT = 9;
constexpr uint8_t EV_PROFILE_PREV = 10;
constexpr uint8_t EV_PROFILE_HOME = 11;

// 입력 하나를 처리한다.
// - USB 시리얼로는 항상 "@EV <번호>"를 보낸다. 무슨 동작을 할지는 PC 앱이 프로필을 보고 정한다.
// - keymap의 키(F13~F21)는 USB 키보드(HID)로도 보낸다. PC 앱은 시리얼이 연결되어 있으면
//   이 키 입력을 무시하므로 중복 실행되지 않는다. 앱이 없을 때는 이 키로 다른 프로그램에서 쓸 수 있다.
static void handleInput(const Action &a, uint8_t idx) {
  Serial.printf("@EV %u\n", idx);
  uiShowAction(labelGet(idx));

  // USB 키보드(HID)로도 보낸다. 앱이 연결되어 있으면 앱은 이 키를 무시한다.
  switch (a.type) {
    case ActionType::Combo:
      for (uint8_t m : a.mods)
        if (m) Keyboard.press(m);
      Keyboard.press(a.key);
      delay(10);
      Keyboard.releaseAll();
      break;
    case ActionType::Text:
      Keyboard.print(a.text);
      break;
    case ActionType::Media:  // 기본 키맵에서는 쓰지 않음 (미디어는 PC 앱이 처리)
    case ActionType::None:
      break;
  }
}

// PC 앱에서 오는 줄 처리
//   @LABEL <번호> <이름>   키 이름
//   @PROFILE <이름>        TFT 상단 프로필 이름
//   @OTA <크기> <md5>      펌웨어 업데이트 (ota.cpp, 성공 시 재부팅)
//   @FILE / @CFG / @IDLE   대기화면 (idle.cpp)
//   @ICONSET / @ICON       키 칸 아이콘 (icons.cpp)
static void handleHostLine(char *line) {
  if (idleHandleCommand(line)) return;
  if (iconsHandleCommand(line)) return;
  if (blHandleCommand(line)) return;
  if (strncmp(line, "@OTA ", 5) == 0) {
    otaHandleCommand(line);
  } else if (strncmp(line, "@LABEL ", 7) == 0) {
    char *p = line + 7;
    char *end;
    long idx = strtol(p, &end, 10);
    if (end == p || idx < 0 || idx >= LABEL_COUNT) return;
    while (*end == ' ') end++;
    if (labelSet(idx, end) && idx < KEY_COUNT) uiRedrawKey(idx);  // 키 칸 다시 그리기
  } else if (strncmp(line, "@PROFILE ", 9) == 0) {
    uiSetProfile(line + 9);
  } else if (strncmp(line, "@PROFPAGE ", 10) == 0) {
    unsigned active = 0, total = 1;
    if (sscanf(line + 10, "%u %u", &active, &total) == 2) {
      uiSetProfilePage((uint8_t)active, (uint8_t)total);
    }
  } else if (strncmp(line, "@TIME ", 6) == 0) {
    unsigned hh = 0, mm = 0, ss = 0;
    if (sscanf(line + 6, "%u:%u:%u", &hh, &mm, &ss) == 3) {
      uiSetTime((uint8_t)hh, (uint8_t)mm, (uint8_t)ss);
    }
  }
}

static void pollHostSerial() {
  static char buf[128];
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
  Serial.ignoreFlowControl(true);  // 앱이 DTR을 끈 채 포트를 열어도 보내기 (ESP32 자동 리셋 대비로 끔)
  Keyboard.begin();
  Serial.println("Macropad boot");
  LittleFS.begin();  // 설정 저장(platform.h Preferences)이 파일을 쓰므로 가장 먼저 마운트

  labelsBegin();
  blBegin();  // 화면 초기화 전에 백라이트를 켜야 부팅 화면이 보인다
  uiBegin();
  inputBegin();
  idleBegin();
  iconsBegin();
  uiRedraw();  // 저장된 아이콘 반영
  uiSetConnected(false);  // 상태 표시: USB
  Serial.printf("@HELLO %s %s\n", FW_VERSION, FW_PLATFORM);  // PC 앱이 프로필/키 이름을 다시 보낸다
  Serial.println("@CAPS up");  // 이 펌웨어는 키 뗌(@UP)을 보낸다
}

void loop() {
  pollHostSerial();

  InputEvent ev;
  while (inputPoll(ev)) {
    // 대기화면 중 첫 입력은 깨우기에만 쓴다 (설정에 따라). 떼는 이벤트는 깨우기 대상이 아님.
    bool consumed = ev.type != InputType::KeyUp && idleNoteInput();
    switch (ev.type) {
      case InputType::KeyDown:
        uiSetKeyPressed(ev.key, true);
        if (!consumed) handleInput(KEYMAP[ev.key], ev.key);
        break;
      case InputType::KeyUp:
        uiSetKeyPressed(ev.key, false);
        Serial.printf("@UP %u\n", ev.key);  // 키 뗌: 앱의 '누르고 있는 동안' 매크로를 멈춘다
        break;
      case InputType::EncoderTurn:
        if (consumed) break;
        if (ev.key == ENC_PROFILE) {
          // 프로필 전환은 PC 앱이 처리 (앱이 @PROFILE / @LABEL로 화면을 갱신)
          Serial.printf("@EV %u\n", ev.delta > 0 ? EV_PROFILE_NEXT : EV_PROFILE_PREV);
        } else if (ev.delta > 0) {
          handleInput(ENC_CW, LABEL_ENC_CW);
        } else {
          handleInput(ENC_CCW, LABEL_ENC_CCW);
        }
        break;
      case InputType::EncoderPress:
        if (ev.key == ENC_PROFILE) {
          if (!consumed) Serial.printf("@EV %u\n", EV_PROFILE_HOME);
        } else if (!consumed) {
          handleInput(ENC_PRESS, LABEL_ENC_PRESS);
        }
        break;
      case InputType::None:
        break;
    }
  }

  idleTick();
  uiTick();
  delay(1);
}
