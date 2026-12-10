#include <Arduino.h>
#include <BleKeyboard.h>
#include <NimBLEDevice.h>

#include "config.h"
#include "input.h"
#include "keymap.h"
#include "icons.h"
#include "idle.h"
#include "labels.h"
#include "ota.h"
#include "ui.h"

BleKeyboard bleKeyboard(BLE_DEVICE_NAME, BLE_MANUFACTURER, 100);

static bool bleConnected = false;

// PC 앱이 USB로 연결되어 있으면 BLE는 쓰지 않으므로 광고(주변에 알리는 신호)를 멈춘다.
// 광고할 때마다 순간 전류가 커져 3V3에 직결된 TFT 백라이트가 떨릴 수 있다.
// 앱은 10분마다 @TIME을 보내므로, 그보다 오래 조용하면 앱이 꺼진 것으로 보고 다시 켠다.
static bool hostSeen = false;
static uint32_t hostMs = 0;
constexpr uint32_t HOST_TIMEOUT_MS = 11UL * 60UL * 1000UL;

static void bleTick() {
  static bool advStopped = false;
  if (hostSeen && millis() - hostMs > HOST_TIMEOUT_MS) hostSeen = false;
  if (hostSeen && !advStopped && !bleConnected) {
    NimBLEDevice::stopAdvertising();
    advStopped = true;
  } else if (!hostSeen && advStopped) {
    NimBLEDevice::startAdvertising();
    advStopped = false;
  }
}

// 프로필 엔코더 이벤트 번호 (0~8은 labels.h의 키/매크로 엔코더)
constexpr uint8_t EV_PROFILE_NEXT = 9;
constexpr uint8_t EV_PROFILE_PREV = 10;
constexpr uint8_t EV_PROFILE_HOME = 11;

// 입력 하나를 처리한다.
// - USB 시리얼로는 항상 "@EV <번호>"를 보낸다. 무슨 동작을 할지는 PC 앱이 프로필을 보고 정한다.
// - BLE가 연결되어 있으면 keymap의 키(F13~F21)도 BLE로 보낸다. PC 앱은 시리얼이 연결되어 있으면
//   BLE 입력을 무시하므로 중복 실행되지 않는다.
static void handleInput(const Action &a, uint8_t idx) {
  Serial.printf("@EV %u\n", idx);
  if (!bleConnected) return;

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

static void sayHello() {
  Serial.printf("@HELLO %s\n", FW_VERSION);  // PC 앱이 프로필/키 이름을 다시 보낸다
  Serial.println("@CAPS up");  // 이 펌웨어는 키 뗌(@UP)을 보낸다
}

// PC 앱에서 오는 줄 처리
//   @MEM                   남은 메모리 (점검용: 지금 / 최저 / 가장 큰 덩어리)
//   @HELLO?                버전 묻기 (보드는 켜져 있고 앱만 다시 시작했을 때)
//   @LABEL <번호> <이름>   키 이름
//   @PROFILE <이름>        TFT 상단 프로필 이름
//   @VOL <0~100> <음소거> <비트>  PC 볼륨. 비트 0/1/2 = 왼쪽 엔코더 시계/반시계/누르기가 볼륨 동작
//   @ACCENT <RRGGBB>       프로필 강조색
//   @GLYPH <키> <번호>     키의 기본 아이콘 (-1 = 없음)
//   @VOLUI <0|1> [미리보기]  볼륨 화면 모양 (0 = 막대, 1 = 다이얼)
//   @OTA <크기> <md5>      펌웨어 업데이트 (ota.cpp, 성공 시 재부팅)
//   @FILE / @CFG / @IDLE   대기화면 (idle.cpp)
//   @ICONSET / @ICON       키 칸 아이콘 (icons.cpp)
static void handleHostLine(char *line) {
  if (line[0] == '@') {
    hostSeen = true;
    hostMs = millis();
  }
  if (strcmp(line, "@HELLO?") == 0) return sayHello();
  if (strcmp(line, "@MEM") == 0) {
    Serial.printf("@MEM free %u min %u block %u\n", ESP.getFreeHeap(), ESP.getMinFreeHeap(), ESP.getMaxAllocHeap());
    return;
  }
  if (idleHandleCommand(line)) return;
  if (iconsHandleCommand(line)) return;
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
  } else if (strncmp(line, "@VOL ", 5) == 0) {
    unsigned pct = 0, mute = 0, mask = 0;
    if (sscanf(line + 5, "%u %u %u", &pct, &mute, &mask) == 3) uiSetVolume(min(pct, 100u), mute != 0, mask);
  } else if (strncmp(line, "@ACCENT ", 8) == 0) {
    char *end;
    unsigned long rgb = strtoul(line + 8, &end, 16);
    if (end != line + 8) {
      uint16_t c = (uint16_t)((rgb >> 8 & 0xF800) | (rgb >> 5 & 0x07E0) | (rgb >> 3 & 0x001F));
      accentSet(c);
      uiSetAccent(c);
    }
  } else if (strncmp(line, "@GLYPH ", 7) == 0) {
    int key = -1, id = -1;
    if (sscanf(line + 7, "%d %d", &key, &id) == 2 && key >= 0 && key < KEY_COUNT) {
      if (keyGlyphSet(key, id < 0 || id > 254 ? GLYPH_NONE : (uint8_t)id)) uiRedrawKey(key);
    }
  } else if (strncmp(line, "@VOLUI ", 7) == 0) {
    unsigned style = 1, preview = 0;
    if (sscanf(line + 7, "%u %u", &style, &preview) >= 1) uiSetVolumeStyle(style, preview != 0);
  } else if (strncmp(line, "@TIME ", 6) == 0) {
    unsigned hh = 0, mm = 0, ss = 0, y = 0, mo = 0, d = 0, w = 0;
    if (sscanf(line + 6, "%u:%u:%u %u-%u-%u %u", &hh, &mm, &ss, &y, &mo, &d, &w) >= 3) {
      uiSetTime((uint8_t)hh, (uint8_t)mm, (uint8_t)ss, (uint16_t)y, (uint8_t)mo, (uint8_t)d, (uint8_t)w);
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
  Serial.setRxBufferSize(4096);  // OTA 청크(1KB)와 플래시 쓰기 지연을 감안해 수신 버퍼 확대
  Serial.begin(115200);
  Serial.println("Macropad boot");

  labelsBegin();
  uiBegin();
  uiSetAccent(accentGet());
  inputBegin();
  idleBegin();
  iconsBegin();
  uiRedraw();  // 저장된 아이콘 반영
#ifdef MACROPAD_SIM
  // Wokwi는 블루투스를 시뮬레이션하지 않으므로 BLE를 시작하지 않는다
  Serial.println("SIM mode: BLE disabled");
  uiSetSimMode();
#else
  bleKeyboard.begin();
#endif
  sayHello();
}

void loop() {
#ifdef MACROPAD_SIM
  bool now = false;
#else
  bool now = bleKeyboard.isConnected();
#endif
  if (now != bleConnected) {
    bleConnected = now;
    Serial.println(bleConnected ? "BLE connected" : "BLE disconnected");
    uiSetConnected(bleConnected);
  }
#ifndef MACROPAD_SIM
  bleTick();
#endif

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
          uiProfileTurn(ev.delta > 0 ? 1 : -1);
          Serial.printf("@EV %u\n", ev.delta > 0 ? EV_PROFILE_NEXT : EV_PROFILE_PREV);
        } else if (ev.delta > 0) {
          uiShowEncoder(LABEL_ENC_CW, 1);
          handleInput(ENC_CW, LABEL_ENC_CW);
        } else {
          uiShowEncoder(LABEL_ENC_CCW, -1);
          handleInput(ENC_CCW, LABEL_ENC_CCW);
        }
        break;
      case InputType::EncoderPress:
        if (ev.key == ENC_PROFILE) {
          if (!consumed) Serial.printf("@EV %u\n", EV_PROFILE_HOME);
        } else if (!consumed) {
          uiShowEncoder(LABEL_ENC_PRESS, 0);
          handleInput(ENC_PRESS, LABEL_ENC_PRESS);
        }
        break;
      case InputType::None:
        break;
    }
  }

  idleTick();
  labelsTick();
  uiTick();
  delay(1);
}
