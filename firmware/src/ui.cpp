#include "ui.h"

#include <TFT_eSPI.h>

#include "keymap.h"
#include "labels.h"

// 가로 모드 160x128
//  y 0~15   상태 바 (이름, BLE 상태)
//  y 18~97  키 6개 (3열 x 2행)
//  y 102~127 마지막 동작

namespace {

TFT_eSPI tft;

constexpr int16_t W = 160;
constexpr int16_t CELL_W = 51, CELL_H = 38, GRID_X = 2, GRID_Y = 18, GAP = 2;
constexpr uint16_t COL_BG = TFT_BLACK;
constexpr uint16_t COL_CELL = 0x2104;    // 어두운 회색
constexpr uint16_t COL_ACTIVE = 0x03EF;  // 청록
constexpr uint16_t COL_TEXT = TFT_WHITE;
constexpr uint16_t COL_DIM = 0x8410;     // 회색

void drawKey(uint8_t i, bool pressed) {
  int16_t x = GRID_X + (i % 3) * (CELL_W + GAP);
  int16_t y = GRID_Y + (i / 3) * (CELL_H + GAP);
  uint16_t bg = pressed ? COL_ACTIVE : COL_CELL;
  tft.fillRoundRect(x, y, CELL_W, CELL_H, 4, bg);
  tft.setTextColor(COL_TEXT, bg);
  tft.setTextDatum(MC_DATUM);
  tft.drawString(labelGet(i), x + CELL_W / 2, y + CELL_H / 2, 2);
}

// 화면 탭 설정 확인용: 빨강/초록/파랑 순서로 보이지 않으면 platformio.ini의 ST7735_*TAB 변경
void colorTest() {
  tft.fillScreen(COL_BG);
  int16_t h = tft.height() / 3;
  tft.fillRect(0, 0, W, h, TFT_RED);
  tft.fillRect(0, h, W, h, TFT_GREEN);
  tft.fillRect(0, h * 2, W, tft.height() - h * 2, TFT_BLUE);
  tft.drawRect(0, 0, W, tft.height(), TFT_WHITE);  // 가장자리 잘림/쓰레기 픽셀 확인
  delay(1000);
}

}  // namespace

void uiBegin() {
  tft.init();
  tft.setRotation(1);
  colorTest();
  tft.fillScreen(COL_BG);
  tft.setTextColor(COL_TEXT, COL_BG);
  tft.setTextDatum(TL_DATUM);
  tft.drawString("Macropad", 2, 2, 2);
  for (uint8_t i = 0; i < KEY_COUNT; i++) drawKey(i, false);
  uiSetConnected(false);
  uiShowAction("Ready");
}

void uiSetConnected(bool connected) {
  tft.fillRect(96, 0, W - 96, 16, COL_BG);
  tft.setTextDatum(TR_DATUM);
  tft.setTextColor(connected ? TFT_GREEN : TFT_ORANGE, COL_BG);
  tft.drawString(connected ? "BLE" : "USB", W - 2, 2, 2);
}

void uiSetSimMode() {
  tft.fillRect(96, 0, W - 96, 16, COL_BG);
  tft.setTextDatum(TR_DATUM);
  tft.setTextColor(TFT_CYAN, COL_BG);
  tft.drawString("SIM", W - 2, 2, 2);
}

void uiSetKeyPressed(uint8_t key, bool pressed) {
  if (key < KEY_COUNT) drawKey(key, pressed);
}

void uiShowAction(const char *label) {
  tft.fillRect(0, 102, W, 26, COL_BG);
  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(COL_DIM, COL_BG);
  tft.drawString(label, W / 2, 115, 4);
}
