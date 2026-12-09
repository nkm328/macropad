#include "ui.h"

#include <Arduino.h>
#include <TFT_eSPI.h>
#include <stdio.h>
#include <string.h>

#include "config.h"
#include "icons.h"
#include "keymap.h"
#include "labels.h"

// 가로 모드 160x128 (추가 프레임버퍼 RAM 0바이트)
//  y 0~15    상태 바 (시안 도트 + 프로필 이름, HH:MM 시계, USB/BLE 배지)
//  y 16      1px 구분선
//  y 19~116  키 6개 (3열 x 2행, 51x48)
//  y 120~127 프로필 페이지 도트 (프로필이 2개 이상일 때)
//
// 대기화면(GIF) 중에는 화면 갱신을 멈추고 상태만 기억했다가, 복귀할 때 uiRedraw()로 전부 다시 그린다.

namespace {

TFT_eSPI tft;

constexpr int16_t W = 160;
constexpr int16_t H = 128;
constexpr int16_t CELL_W = 51, CELL_H = 48, GRID_X = 2, GRID_Y = 19, GAP = 2;
constexpr uint32_t KEY_HOLD_MS = 100;  // 아주 짧은 키 입력도 눈에 보이도록 최소 100ms 잔상 유지

// RGB565 색상 팔레트 (PC 앱 테마 + Tactile Pad 브랜드 컬러와 통일)
constexpr uint16_t COL_BG = TFT_BLACK;
constexpr uint16_t COL_CELL = 0x18E3;     // #181C20
constexpr uint16_t COL_BORDER = 0x2966;   // #282C34
constexpr uint16_t COL_ACTIVE = 0x061C;   // #00C2E0
constexpr uint16_t COL_AQUA = 0x5F5C;     // #5CEAE4
constexpr uint16_t COL_SKY = 0x557E;      // #56AEF7
constexpr uint16_t COL_VIOLET = 0x83DE;   // #847BF6
constexpr uint16_t COL_TEXT = 0xF7BE;     // #F2F4F7
constexpr uint16_t COL_DIM = 0x9CF3;      // #9CA3AF
constexpr uint16_t COL_USB_BG = 0x0249;   // 어두운 시안 배지 배경
constexpr uint16_t COL_USB_FG = 0x269D;   // #22D3EE
constexpr uint16_t COL_BLE_BG = 0x0B44;   // 어두운 초록 배지 배경
constexpr uint16_t COL_BLE_FG = 0x4EE8;   // #4ADE80

// 화면 상태 (대기화면/OTA 복귀 시 다시 그리기용 — 총 ~60바이트)
bool suspended = false;
bool simMode = false;
bool connected = false;
char profile[12] = "Macropad";
uint8_t profActive = 0;
uint8_t profTotal = 1;

bool keyPhys[KEY_COUNT] = {};
bool keyShown[KEY_COUNT] = {};
uint32_t keyHoldUntil[KEY_COUNT] = {};

// 경량 로컬 시계 (PC에서 @TIME으로 동기화 후 millis()로 유지 — RAM 12바이트)
bool clockSynced = false;
uint32_t clockBaseSec = 0;  // 0..86399
uint32_t clockSyncMs = 0;
int16_t lastClockMin = -1;

// 전체 화면 진행(부팅/OTA) 상태
bool progressActive = false;
int lastProgressPct = -1;
char lastProgressTitle[20] = "";

uint16_t lerp565(uint16_t c1, uint16_t c2, uint8_t t) {
  uint8_t r1 = (c1 >> 11) & 0x1F, g1 = (c1 >> 5) & 0x3F, b1 = c1 & 0x1F;
  uint8_t r2 = (c2 >> 11) & 0x1F, g2 = (c2 >> 5) & 0x3F, b2 = c2 & 0x1F;
  uint8_t r = r1 + ((int)(r2 - r1) * t) / 255;
  uint8_t g = g1 + ((int)(g2 - g1) * t) / 255;
  uint8_t b = b1 + ((int)(b2 - b1) * t) / 255;
  return (r << 11) | (g << 5) | b;
}

// Tactile Pad 제품 심볼 (34x34, 기본 도형만으로 그려 추가 이미지 RAM 0바이트)
void drawBrandIcon(int16_t cx, int16_t cy) {
  const int16_t x0 = cx - 17;
  const int16_t y0 = cy - 17;
  // 좌상단 키 (Aqua), 좌하단 키 (Sky), 우하단 키 (Violet)
  tft.fillRoundRect(x0, y0, 15, 15, 5, COL_AQUA);
  tft.fillRoundRect(x0, y0 + 19, 15, 15, 5, COL_SKY);
  tft.fillRoundRect(x0 + 19, y0 + 19, 15, 15, 5, COL_VIOLET);
  // 우상단 로터리 다이얼 (오픈 C링 + 중심 도트)
  const int16_t dx = x0 + 26;
  const int16_t dy = y0 + 7;
  tft.fillCircle(dx, dy, 7, COL_SKY);
  tft.fillCircle(dx, dy, 4, COL_BG);
  tft.fillTriangle(dx, dy, dx + 8, dy - 2, dx + 2, dy - 8, COL_BG);  // 1시 30분 개구부
  tft.fillCircle(dx, dy, 2, COL_SKY);
}

void drawProgressBar(int pct) {
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  constexpr int16_t bx = 20, by = 86, bw = 120, bh = 10;
  tft.fillRoundRect(bx, by, bw, bh, 5, COL_CELL);
  tft.drawRoundRect(bx, by, bw, bh, 5, COL_BORDER);
  int16_t fillW = (int16_t)(((bw - 4) * pct) / 100);
  if (fillW > 0) {
    const int16_t innerW = bw - 4;
    for (int16_t i = 0; i < fillW; i++) {
      // Aqua -> Sky -> Violet 가로 그라데이션
      uint16_t col;
      if (i * 2 < innerW) {
        col = lerp565(COL_AQUA, COL_SKY, (uint8_t)((i * 2 * 255) / innerW));
      } else {
        col = lerp565(COL_SKY, COL_VIOLET, (uint8_t)(((i * 2 - innerW) * 255) / innerW));
      }
      int16_t yOff = (i == 0 || i == fillW - 1) ? 1 : 0;
      tft.drawFastVLine(bx + 2 + i, by + 2 + yOff, bh - 4 - yOff * 2, col);
    }
  }
}

void drawKey(uint8_t i) {
  int16_t x = GRID_X + (i % 3) * (CELL_W + GAP);
  int16_t y = GRID_Y + (i / 3) * (CELL_H + GAP);
  if (const uint16_t *icon = iconGet(i)) {  // PC가 그린 사용자 지정 아이콘 (모서리 포함)
    tft.pushImage(x, y, ICON_W, ICON_H, const_cast<uint16_t *>(icon));
    if (keyShown[i]) {  // 눌림: 시안 테두리 2px
      tft.drawRoundRect(x, y, CELL_W, CELL_H, 4, COL_ACTIVE);
      tft.drawRoundRect(x + 1, y + 1, CELL_W - 2, CELL_H - 2, 3, COL_ACTIVE);
    }
    return;
  }
  uint16_t bg = keyShown[i] ? COL_ACTIVE : COL_CELL;
  tft.fillRoundRect(x, y, CELL_W, CELL_H, 4, bg);
  if (!keyShown[i]) tft.drawRoundRect(x, y, CELL_W, CELL_H, 4, COL_BORDER);
  tft.setTextColor(keyShown[i] ? COL_BG : COL_TEXT, bg);
  tft.setTextDatum(MC_DATUM);
  const char *text = labelGet(i);
  tft.setFreeFont(&FreeSansBold9pt7b);
  if (tft.textWidth(text) <= CELL_W - 4) {
    tft.drawString(text, x + CELL_W / 2, y + CELL_H / 2);
    tft.setTextFont(2);
  } else {
    tft.setTextFont(2);
    tft.drawString(text, x + CELL_W / 2, y + CELL_H / 2, 2);
  }
}

void drawStatus() {
  tft.fillRect(124, 0, W - 124, 16, COL_BG);
  constexpr int16_t px = 127, py = 2, pw = 31, ph = 12;
  uint16_t bg, fg;
  const char *tag;
  if (simMode) {
    bg = COL_USB_BG;
    fg = COL_USB_FG;
    tag = "SIM";
  } else if (connected) {
    bg = COL_BLE_BG;
    fg = COL_BLE_FG;
    tag = "BLE";
  } else {
    bg = COL_USB_BG;
    fg = COL_USB_FG;
    tag = "USB";
  }
  tft.fillRoundRect(px, py, pw, ph, 3, bg);
  tft.setTextDatum(MC_DATUM);
  tft.setTextColor(fg, bg);
  tft.drawString(tag, px + pw / 2 + 1, py + ph / 2, 1);
}

int16_t currentClockMinute() {
  uint32_t elapsed = (millis() - clockSyncMs) / 1000UL;
  uint32_t secOfDay = (clockBaseSec + elapsed) % 86400UL;
  return (int16_t)(secOfDay / 60UL);
}

void drawClock() {
  tft.fillRect(86, 0, 38, 16, COL_BG);
  if (!clockSynced) return;
  int16_t curMin = currentClockMinute();
  lastClockMin = curMin;
  char buf[6];
  snprintf(buf, sizeof(buf), "%02d:%02d", curMin / 60, curMin % 60);
  tft.setTextDatum(MR_DATUM);
  tft.setTextColor(COL_DIM, COL_BG);
  tft.drawString(buf, 123, 8, 2);
}

void drawProfile() {
  int16_t clearW = clockSynced ? 85 : 122;
  tft.fillRect(0, 0, clearW, 16, COL_BG);
  tft.fillCircle(5, 8, 2, COL_ACTIVE);
  tft.setTextDatum(ML_DATUM);
  tft.setTextColor(COL_TEXT, COL_BG);
  char shortName[12];
  size_t maxChars = clockSynced ? 8 : 11;
  strlcpy(shortName, profile, min(sizeof(shortName), maxChars + 1));
  tft.drawString(shortName, 11, 8, 2);
}

void drawProfileDots() {
  tft.fillRect(0, 120, W, 8, COL_BG);
  if (profTotal <= 1) return;
  // 최대 8개만 그린다. 9개 이상이면 현재 프로필이 보이도록 8칸 창을 옮긴다
  uint8_t count = profTotal > 8 ? 8 : profTotal;
  int first = (int)profActive - count / 2;
  if (first > (int)profTotal - count) first = profTotal - count;
  if (first < 0) first = 0;
  constexpr int16_t spacing = 8;
  int16_t totalW = (count - 1) * spacing;
  int16_t startX = (W - totalW) / 2;
  for (uint8_t i = 0; i < count; i++) {
    int16_t x = startX + i * spacing;
    if (first + i == profActive) {
      tft.fillCircle(x, 124, 2, COL_ACTIVE);
    } else {
      tft.fillCircle(x, 124, 1, COL_BORDER);
    }
  }
}

void showBootSplash() {
  char ver[12];
  snprintf(ver, sizeof(ver), "v%s", FW_VERSION);
  for (int pct = 0; pct <= 100; pct += 10) {
    uiShowProgress("MACROPAD", pct, ver);
    delay(45);
  }
  delay(80);
  progressActive = false;
}

}  // namespace

void uiBegin() {
  tft.init();
  tft.setRotation(1);
  showBootSplash();
  uiRedraw();
}

void uiRedraw() {
  progressActive = false;
  tft.fillScreen(COL_BG);
  drawProfile();
  drawClock();
  drawStatus();
  tft.drawFastHLine(0, 16, W, COL_BORDER);
  for (uint8_t i = 0; i < KEY_COUNT; i++) drawKey(i);
  drawProfileDots();
}

void uiTick() {
  if (suspended || progressActive) return;
  uint32_t now = millis();
  // 1) 짧은 키 눌림 잔상 해제
  for (uint8_t i = 0; i < KEY_COUNT; i++) {
    if (keyShown[i] && !keyPhys[i] && (int32_t)(now - keyHoldUntil[i]) >= 0) {
      keyShown[i] = false;
      drawKey(i);
    }
  }
  // 2) 분이 바뀔 때만 시계 갱신 (SPI 부하 거의 0)
  if (clockSynced) {
    int16_t curMin = currentClockMinute();
    if (curMin != lastClockMin) drawClock();
  }
}

void uiSuspend(bool on) {
  if (suspended == on) return;
  suspended = on;
  if (on) {
    progressActive = false;
    tft.fillScreen(COL_BG);
  } else {
    for (uint8_t i = 0; i < KEY_COUNT; i++) {
      keyPhys[i] = false;
      keyShown[i] = false;
    }
    uiRedraw();
  }
}

void uiSetConnected(bool c) {
  connected = c;
  if (!suspended && !progressActive) drawStatus();
}

void uiSetProfile(const char *name) {
  strlcpy(profile, name, sizeof(profile));
  if (!suspended && !progressActive) drawProfile();
}

void uiSetProfilePage(uint8_t active, uint8_t total) {
  if (total < 1) total = 1;
  if (active >= total) active = total - 1;
  profActive = active;
  profTotal = total;
  if (!suspended && !progressActive) drawProfileDots();
}

void uiSetTime(uint8_t hour, uint8_t minute, uint8_t second) {
  if (hour >= 24 || minute >= 60 || second >= 60) return;
  bool wasSynced = clockSynced;
  clockSynced = true;
  clockBaseSec = (uint32_t)hour * 3600UL + (uint32_t)minute * 60UL + (uint32_t)second;
  clockSyncMs = millis();
  lastClockMin = -1;
  if (!suspended && !progressActive) {
    if (!wasSynced) drawProfile();  // 시계 영역 확보를 위해 프로필 폭 재조정
    drawClock();
  }
}

void uiSetSimMode() {
  simMode = true;
  if (!suspended && !progressActive) drawStatus();
}

void uiSetKeyPressed(uint8_t key, bool pressed) {
  if (key >= KEY_COUNT) return;
  keyPhys[key] = pressed;
  if (pressed) {
    keyHoldUntil[key] = millis() + KEY_HOLD_MS;
    if (!keyShown[key]) {
      keyShown[key] = true;
      if (!suspended && !progressActive) drawKey(key);
    }
  } else {
    if (keyShown[key] && (int32_t)(millis() - keyHoldUntil[key]) >= 0) {
      keyShown[key] = false;
      if (!suspended && !progressActive) drawKey(key);
    }
  }
}

void uiShowAction(const char *) {}  // 하단 동작 표시줄은 없앴다 (키 칸을 키우려고). 호출부 호환용

void uiRedrawKey(uint8_t key) {
  if (key >= KEY_COUNT) return;
  if (!suspended && !progressActive) drawKey(key);
}

void uiShowProgress(const char *title, int pct, const char *sub) {
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  bool redrawFrame = !progressActive || strcmp(lastProgressTitle, title) != 0;
  if (redrawFrame) {
    progressActive = true;
    lastProgressPct = -1;
    strlcpy(lastProgressTitle, title, sizeof(lastProgressTitle));
    tft.fillScreen(COL_BG);
    drawBrandIcon(W / 2, 36);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(COL_TEXT, COL_BG);
    tft.drawString(title, W / 2, 68, 2);
  }
  if (redrawFrame || pct != lastProgressPct) {
    lastProgressPct = pct;
    drawProgressBar(pct);
    tft.fillRect(0, 102, W, 20, COL_BG);
    tft.setTextDatum(MC_DATUM);
    tft.setTextColor(COL_DIM, COL_BG);
    if (sub && sub[0]) {
      tft.drawString(sub, W / 2, 110, 2);
    } else {
      char buf[8];
      snprintf(buf, sizeof(buf), "%d%%", pct);
      tft.drawString(buf, W / 2, 110, 2);
    }
  }
}

void uiEndProgress() {
  if (!progressActive) return;
  progressActive = false;
  if (!suspended) uiRedraw();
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
