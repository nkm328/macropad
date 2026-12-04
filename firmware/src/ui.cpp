#include "ui.h"

#include <TFT_eSPI.h>

#include "keymap.h"
#include "icons.h"
#include "labels.h"

// 가로 모드 160x128
//  y 0~15   상태 바 (프로필 이름, 연결 상태)
//  y 18~97  키 6개 (3열 x 2행)
//  y 102~127 마지막 동작
//
// 대기화면(GIF) 중에는 화면 갱신을 멈추고 상태만 기억했다가, 복귀할 때 uiRedraw()로 전부 다시 그린다.

namespace {

TFT_eSPI tft;

constexpr int16_t W = 160;
constexpr int16_t H = 128;
constexpr int16_t CELL_W = 51, CELL_H = 38, GRID_X = 2, GRID_Y = 18, GAP = 2;
constexpr uint16_t COL_BG = TFT_BLACK;
constexpr uint16_t COL_CELL = 0x2104;    // 어두운 회색
constexpr uint16_t COL_ACTIVE = 0x03EF;  // 청록
constexpr uint16_t COL_TEXT = TFT_WHITE;
constexpr uint16_t COL_DIM = 0x8410;     // 회색

// 화면 상태 (대기화면 복귀 시 다시 그리기용)
bool suspended = false;
bool simMode = false;
bool connected = false;
char profile[12] = "Macropad";
char action[16] = "Ready";
bool keyDown[KEY_COUNT] = {};

void drawKey(uint8_t i) {
  int16_t x = GRID_X + (i % 3) * (CELL_W + GAP);
  int16_t y = GRID_Y + (i / 3) * (CELL_H + GAP);
  if (const uint16_t *icon = iconGet(i)) {  // PC가 그린 사용자 지정 아이콘 (모서리 포함)
    tft.pushImage(x, y, ICON_W, ICON_H, const_cast<uint16_t *>(icon));
    if (keyDown[i]) {  // 눌림: 청록 테두리 2px
      tft.drawRoundRect(x, y, CELL_W, CELL_H, 4, COL_ACTIVE);
      tft.drawRoundRect(x + 1, y + 1, CELL_W - 2, CELL_H - 2, 3, COL_ACTIVE);
    }
    return;
  }
  uint16_t bg = keyDown[i] ? COL_ACTIVE : COL_CELL;
  tft.fillRoundRect(x, y, CELL_W, CELL_H, 4, bg);
  tft.setTextColor(COL_TEXT, bg);
  tft.setTextDatum(MC_DATUM);
  tft.drawString(labelGet(i), x + CELL_W / 2, y + CELL_H / 2, 2);
}

void drawStatus() {
  tft.fillRect(96, 0, W - 96, 16, COL_BG);
  tft.setTextDatum(TR_DATUM);
  if (simMode) {
    tft.setTextColor(TFT_CYAN, COL_BG);
    tft.drawString("SIM", W - 2, 2, 2);
  } else {
    tft.setTextColor(connected ? TFT_GREEN : TFT_ORANGE, COL_BG);
    tft.drawString(connected ? "BLE" : "USB", W - 2, 2, 2);
  }
}

void drawProfile() {
  tft.fillRect(0, 0, 94, 16, COL_BG);
  tft.setTextDatum(TL_DATUM);
  tft.setTextColor(COL_TEXT, COL_BG);
  tft.drawString(profile, 2, 2, 2);
}

void drawAction() {
  tft.fillRect(0, 102, W, 26, COL_BG);
  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(COL_DIM, COL_BG);
  tft.drawString(action, W / 2, 115, 4);
}

// 화면 탭 설정 확인용: 빨강/초록/파랑 순서로 보이지 않으면 platformio.ini의 ST7735_*TAB 변경
void colorTest() {
  tft.fillScreen(COL_BG);
  int16_t h = H / 3;
  tft.fillRect(0, 0, W, h, TFT_RED);
  tft.fillRect(0, h, W, h, TFT_GREEN);
  tft.fillRect(0, h * 2, W, H - h * 2, TFT_BLUE);
  tft.drawRect(0, 0, W, H, TFT_WHITE);  // 가장자리 잘림/쓰레기 픽셀 확인
  delay(1000);
}

}  // namespace

void uiBegin() {
  tft.init();
  tft.setRotation(1);
  colorTest();
  uiRedraw();
}

void uiRedraw() {
  tft.fillScreen(COL_BG);
  drawProfile();
  drawStatus();
  for (uint8_t i = 0; i < KEY_COUNT; i++) drawKey(i);
  drawAction();
}

void uiSuspend(bool on) {
  if (suspended == on) return;
  suspended = on;
  if (on) {
    tft.fillScreen(COL_BG);
  } else {
    for (bool &k : keyDown) k = false;
    uiRedraw();
  }
}

void uiSetConnected(bool c) {
  connected = c;
  if (!suspended) drawStatus();
}

void uiSetProfile(const char *name) {
  strlcpy(profile, name, sizeof(profile));  // 상태 표시(오른쪽)와 겹치지 않도록 11자까지
  if (!suspended) drawProfile();
}

void uiSetSimMode() {
  simMode = true;
  if (!suspended) drawStatus();
}

void uiSetKeyPressed(uint8_t key, bool pressed) {
  if (key >= KEY_COUNT) return;
  keyDown[key] = pressed;
  if (!suspended) drawKey(key);
}

void uiShowAction(const char *label) {
  strlcpy(action, label, sizeof(action));
  if (!suspended) drawAction();
}

void uiDrawLine(int16_t x, int16_t y, int16_t w, const uint16_t *pixels) {
  if (y < 0 || y >= H || x >= W) return;
  if (x < 0) {
    pixels -= x;
    w += x;
    x = 0;
  }
  if (x + w > W) w = W - x;
  if (w <= 0) return;
  tft.pushImage(x, y, w, 1, const_cast<uint16_t *>(pixels));
}

void uiFill(uint16_t color) { tft.fillScreen(color); }

static_assert(CELL_W == ICON_W && CELL_H == ICON_H, "icon size must match key cell");
