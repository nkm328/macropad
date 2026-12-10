#include "ui.h"

#include <Arduino.h>
#include <TFT_eSPI.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "assets.h"
#include "config.h"
#include "icons.h"
#include "keymap.h"
#include "labels.h"

// 가로 모드 160x128. 화면 전체를 RAM(fb, 40KB)에 그린 뒤 바뀐 부분만 TFT로 보낸다 (깜빡임 없음).
// RAM이 모자라면 TFT에 바로 그리고 전환 효과만 생략한다.
//  y 0~15    상태 바 (시안 도트 + 프로필 이름, HH:MM 시계, USB/BLE 배지)
//  y 16      1px 구분선
//  y 19~116  키 6개 (3열 x 2행, 51x48)
//  y 120~127 프로필 페이지 도트 (프로필이 2개 이상일 때)
//
// 상태 바 아래(y 17~127, "무대")에는 잠깐 떴다 사라지는 패널을 겹친다.
//  - 엔코더: 키 화면 위에 작은 팝업. 볼륨이면 막대/다이얼, 그 밖에는 동작 이름과 눈금.
//    막대와 이름 팝업은 위아래 키 이름 사이에 놓여 이름을 가리지 않는다
//  - 프로필: 돌린 방향으로 밀려 들어옴. 이름을 크게 보여 준 뒤 새 키 칸으로 이어짐
// 움직이는 동안에는 한 프레임을 몇 줄씩 나눠 보내 키 입력 처리가 밀리지 않게 한다 (stageTick).
//
// 대기화면(GIF) 중에는 화면 갱신을 멈추고 상태만 기억했다가, 복귀할 때 uiRedraw()로 전부 다시 그린다.

namespace {

TFT_eSPI tft;
TFT_eSprite fb(&tft);
TFT_eSPI *g = &tft;  // 그리는 대상: fb (할당 실패 시 tft)

constexpr int16_t W = 160;
constexpr int16_t H = 128;
constexpr int16_t CELL_W = 51, CELL_H = 48, GRID_X = 2, GRID_Y = 19, GAP = 2;
constexpr int16_t STAGE_Y = 17, STAGE_H = H - STAGE_Y;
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
constexpr uint16_t COL_POPUP = 0x0883;       // #0C1018
constexpr uint16_t COL_POPUP_EDGE = 0x3A0B;  // #384058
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

// fb의 일부를 TFT로 보낸다 (fb가 없으면 이미 TFT에 그려져 있다)
void flush(int16_t x, int16_t y, int16_t w, int16_t h) {
  if (g != &tft) fb.pushSprite(x, y, x, y, w, h);
}

// Tactile Pad 제품 심볼 (34x34, 기본 도형만으로 그려 추가 이미지 RAM 0바이트)
void drawBrandIcon(int16_t cx, int16_t cy) {
  const int16_t x0 = cx - 17;
  const int16_t y0 = cy - 17;
  // 좌상단 키 (Aqua), 좌하단 키 (Sky), 우하단 키 (Violet)
  g->fillRoundRect(x0, y0, 15, 15, 5, COL_AQUA);
  g->fillRoundRect(x0, y0 + 19, 15, 15, 5, COL_SKY);
  g->fillRoundRect(x0 + 19, y0 + 19, 15, 15, 5, COL_VIOLET);
  // 우상단 로터리 다이얼 (오픈 C링 + 중심 도트)
  const int16_t dx = x0 + 26;
  const int16_t dy = y0 + 7;
  g->fillCircle(dx, dy, 7, COL_SKY);
  g->fillCircle(dx, dy, 4, COL_BG);
  g->fillTriangle(dx, dy, dx + 8, dy - 2, dx + 2, dy - 8, COL_BG);  // 1시 30분 개구부
  g->fillCircle(dx, dy, 2, COL_SKY);
}

void drawProgressBar(int pct) {
  if (pct < 0) pct = 0;
  if (pct > 100) pct = 100;
  constexpr int16_t bx = 20, by = 86, bw = 120, bh = 10;
  g->fillRoundRect(bx, by, bw, bh, 5, COL_CELL);
  g->drawRoundRect(bx, by, bw, bh, 5, COL_BORDER);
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
      g->drawFastVLine(bx + 2 + i, by + 2 + yOff, bh - 4 - yOff * 2, col);
    }
  }
}

// 칸에 들어가는 글꼴로 이름을 가운데에 그린다
void drawFitted(const char *text, int16_t cx, int16_t cy, int16_t maxW, const GFXfont *const *fonts, uint8_t n) {
  g->setTextDatum(MC_DATUM);
  for (uint8_t f = 0; f < n; f++) {
    g->setFreeFont(fonts[f]);
    if (g->textWidth(text) <= maxW) {
      g->drawString(text, cx, cy);
      g->setTextFont(2);
      return;
    }
  }
  g->setTextFont(2);
  g->drawString(text, cx, cy, 2);
}

// 키 이름: 굵은 글꼴로 쓰되, 칸을 조금 넘으면 글자 사이를 1px씩 좁힌다. 그래도 넘치면 작은 글꼴
void drawKeyLabel(const char *text, int16_t cx, int16_t cy) {
  constexpr int16_t maxW = CELL_W - 4;
  int16_t n = strlen(text);
  g->setFreeFont(&FreeSansBold9pt7b);
  int16_t w = g->textWidth(text);
  if (n > 1 && w > maxW && w - (n - 1) <= maxW) {
    int16_t x = cx - (w - (n - 1)) / 2;
    g->setTextDatum(ML_DATUM);
    for (int16_t i = 0; i < n; i++) {
      const char one[2] = {text[i], 0};
      g->drawString(one, x, cy);
      x += g->textWidth(one) - 1;
    }
    g->setTextFont(2);
    return;
  }
  g->setTextDatum(MC_DATUM);
  if (w > maxW) g->setTextFont(2);
  g->drawString(text, cx, cy);
  g->setTextFont(2);
}

constexpr const GFXfont *POPUP_FONTS[] = {&FreeSansBold12pt7b, &FreeSansBold9pt7b};
constexpr const GFXfont *BIG_FONTS[] = {&FreeSansBold18pt7b, &FreeSansBold12pt7b, &FreeSansBold9pt7b};

void paintKey(uint8_t i, int16_t xOff = 0) {
  int16_t x = GRID_X + (i % 3) * (CELL_W + GAP) + xOff;
  int16_t y = GRID_Y + (i / 3) * (CELL_H + GAP);
  if (x >= W || x + CELL_W <= 0) return;
  if (const uint16_t *icon = iconGet(i)) {  // PC가 그린 사용자 지정 아이콘 (모서리 포함)
    if (g == &tft) {
      tft.pushImage(x, y, ICON_W, ICON_H, const_cast<uint16_t *>(icon));
    } else {
      fb.pushImage(x, y, ICON_W, ICON_H, const_cast<uint16_t *>(icon));
    }
    if (keyShown[i]) {  // 눌림: 시안 테두리 2px
      g->drawRoundRect(x, y, CELL_W, CELL_H, 4, COL_ACTIVE);
      g->drawRoundRect(x + 1, y + 1, CELL_W - 2, CELL_H - 2, 3, COL_ACTIVE);
    }
    return;
  }
  uint16_t bg = keyShown[i] ? COL_ACTIVE : COL_CELL;
  g->fillRoundRect(x, y, CELL_W, CELL_H, 4, bg);
  if (!keyShown[i]) g->drawRoundRect(x, y, CELL_W, CELL_H, 4, COL_BORDER);
  g->setTextColor(keyShown[i] ? COL_BG : COL_TEXT, bg);
  drawKeyLabel(labelGet(i), x + CELL_W / 2, y + CELL_H / 2);
}

void drawStatus() {
  g->fillRect(124, 0, W - 124, 16, COL_BG);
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
  g->fillRoundRect(px, py, pw, ph, 3, bg);
  g->setTextDatum(MC_DATUM);
  g->setTextColor(fg, bg);
  g->drawString(tag, px + pw / 2 + 1, py + ph / 2, 1);
  flush(124, 0, W - 124, 16);
}

int16_t currentClockMinute() {
  uint32_t elapsed = (millis() - clockSyncMs) / 1000UL;
  uint32_t secOfDay = (clockBaseSec + elapsed) % 86400UL;
  return (int16_t)(secOfDay / 60UL);
}

void drawClock() {
  if (!clockSynced) return;
  g->fillRect(86, 0, 38, 16, COL_BG);
  int16_t curMin = currentClockMinute();
  lastClockMin = curMin;
  char buf[6];
  snprintf(buf, sizeof(buf), "%02d:%02d", curMin / 60, curMin % 60);
  g->setTextDatum(MR_DATUM);
  g->setTextColor(COL_DIM, COL_BG);
  g->drawString(buf, 123, 8, 2);
  flush(86, 0, 38, 16);
}

void drawProfile() {
  int16_t clearW = clockSynced ? 85 : 122;
  g->fillRect(0, 0, clearW, 16, COL_BG);
  g->fillCircle(5, 8, 2, COL_ACTIVE);
  g->setTextDatum(ML_DATUM);
  g->setTextColor(COL_TEXT, COL_BG);
  char shortName[12];
  strlcpy(shortName, profile, sizeof(shortName));
  for (size_t n = strlen(shortName); n > 0 && g->textWidth(shortName, 2) > clearW - 12; ) shortName[--n] = 0;
  g->drawString(shortName, 11, 8, 2);
  flush(0, 0, clearW, 16);
}

void paintDots(int16_t xOff, int16_t y, int16_t spacing, int16_t rOn, int16_t rOff) {
  if (profTotal <= 1) return;
  // 최대 8개만 그린다. 9개 이상이면 현재 프로필이 보이도록 8칸 창을 옮긴다
  uint8_t count = profTotal > 8 ? 8 : profTotal;
  int first = (int)profActive - count / 2;
  if (first > (int)profTotal - count) first = profTotal - count;
  if (first < 0) first = 0;
  int16_t startX = (W - (count - 1) * spacing) / 2 + xOff;
  for (uint8_t i = 0; i < count; i++) {
    bool on = first + i == profActive;
    g->fillCircle(startX + i * spacing, y, on ? rOn : rOff, on ? COL_ACTIVE : COL_BORDER);
  }
}

void paintKeys(int16_t xOff = 0) {
  for (uint8_t i = 0; i < KEY_COUNT; i++) paintKey(i, xOff);
  paintDots(xOff, 124, 8, 2, 1);
}

// ---- 무대 위 패널 (엔코더 / 프로필) ----
enum class Panel : uint8_t { None, Encoder, Profile };
enum class Phase : uint8_t { In, Hold, Out };
enum class VolumeStyle : uint8_t { Bars, Dial };

constexpr uint32_t ENC_HOLD_MS = 500;
constexpr uint32_t PROF_IN_MS = 180, PROF_HOLD_MS = 380, PROF_OUT_MS = 220, PROF_DISMISS_MS = 100;
constexpr uint32_t FAST_STEP_MS = 130;  // 이보다 빨리 프로필을 넘기면 밀기 효과 없이 바로 바꾼다
constexpr int16_t PIXELS_PER_TICK = 24 * W;  // loop 한 번에 보내는 픽셀 수 (10MHz에서 약 6ms)

struct Rect {
  int16_t x, y, w, h;
};
constexpr Rect STAGE = {0, STAGE_Y, W, STAGE_H};
constexpr Rect STRIP = {5, 56, 150, 32};  // 막대/이름 팝업: 키 두 줄의 이름 사이
constexpr Rect DISC = {(W - DIAL_D) / 2, 72 - DIAL_D / 2, DIAL_D, DIAL_D};  // 다이얼 팝업

Panel panel = Panel::None;
Phase phase = Phase::In;
uint32_t phaseStart = 0;
uint32_t phaseMs = 1;
uint32_t holdMs = 0;
float posFrom = 0;     // 이번 단계가 시작될 때 패널이 보이던 정도 (0~1)
float pos = 0;         // 지금 보이는 정도 (0 = 숨김, 1 = 다 보임)
int16_t shifted = 0;   // 프로필 패널이 들어오며 지금까지 이전 화면을 민 거리
int8_t profDir = 1;    // +1 = 다음(왼쪽으로 밀림), -1 = 이전
int8_t dirHint = 0;    // 오른쪽 엔코더를 돌린 방향 (프로필이 2개일 때 방향을 알 수 있게)
uint32_t dirHintMs = 0;
uint32_t lastProfMs = 0;
bool profKnown = false;  // 앱에서 프로필을 한 번이라도 받았는지 (연결 직후에는 효과 없음)

char encText[20] = "";
uint8_t encInput = 0;       // labels.h의 입력 번호 (6/7/8)
bool encIsVolume = false;
float tickPos = 0, tickTarget = 0;  // 눈금 위치 (한 칸 = 1.0)
uint8_t volMask = 0;        // 비트 0/1/2 = 시계/반시계/누르기가 볼륨 동작 (앱이 알려 줌)
uint8_t volPct = 0;
bool volMuted = false;
float volShown = 0;
VolumeStyle volStyle = VolumeStyle::Dial;

Rect push = STAGE;          // 보내는 중인 영역
int16_t pushRow = STAGE_H;  // 그중 다음에 보낼 줄 (push.h = 다 보냄)
Rect popup = {0, 0, 0, 0};  // TFT에 떠 있는 팝업 영역 (w = 0이면 없음)
bool stageDirty = true;     // 팝업 밖의 키 화면도 TFT와 다르다 -> 전체를 보내야 한다
uint32_t lastFrameMs = 0;

float easeOut(float t) {
  float u = 1.0f - t;
  return 1.0f - u * u * u;
}

// ---- 볼륨 화면 ----
// fb에 색을 겹친다. a = 0(그대로) ~ 255(완전히 덮음). 무대 밖은 그리지 않는다.
inline void blend(int16_t x, int16_t y, uint16_t color, uint16_t a) {
  if (x < 0 || x >= W || y < STAGE_Y || y >= H || a == 0) return;
  uint16_t *px = static_cast<uint16_t *>(fb.getPointer()) + (int32_t)y * W + x;
  uint16_t d = (uint16_t)(*px << 8 | *px >> 8);
  a = (a + 4) >> 3;  // 0~32
  // R/B와 G를 나눠 한 번에 섞는다
  uint32_t dd = (d | (uint32_t)d << 16) & 0x07E0F81F;
  uint32_t cc = (color | (uint32_t)color << 16) & 0x07E0F81F;
  uint32_t v = (dd + (((cc - dd) * a) >> 5)) & 0x07E0F81F;
  d = (uint16_t)(v | v >> 16);
  *px = (uint16_t)(d << 8 | d >> 8);
}

// 투명도 그림에 색을 입혀 그린다. level = 전체 밝기 0~256
void drawAlpha(const AlphaMap &m, int16_t x, int16_t y, uint16_t color, uint16_t level = 256) {
  const uint8_t *a = m.a;
  for (int16_t yy = 0; yy < m.h; yy++) {
    for (int16_t xx = 0; xx < m.w; xx++, a++) {
      if (*a) blend(x + xx, y + yy, color, (*a * level) >> 8);
    }
  }
}

// 숫자(+%) 그리기. align: 0 = 가운데, 1 = 오른쪽 끝 기준
void drawNumber(const AlphaMap *font, int value, bool percent, int16_t x, int16_t y, uint8_t align, uint16_t color) {
  uint8_t glyph[4];
  uint8_t n = 0;
  if (value >= 100) glyph[n++] = value / 100;
  if (value >= 10) glyph[n++] = value / 10 % 10;
  glyph[n++] = value % 10;
  if (percent) glyph[n++] = 10;
  constexpr int16_t gap = 2;
  int16_t w = -gap;
  for (uint8_t i = 0; i < n; i++) w += font[glyph[i]].w + gap;
  x -= align ? w : w / 2;
  for (uint8_t i = 0; i < n; i++) {
    drawAlpha(font[glyph[i]], x, y, color);
    x += font[glyph[i]].w + gap;
  }
}

void paintStripFrame() {
  g->fillRoundRect(STRIP.x, STRIP.y, STRIP.w, STRIP.h, 9, COL_BG);  // 키와 떨어져 보이게 검은 테두리
  g->fillRoundRect(STRIP.x + 1, STRIP.y + 1, STRIP.w - 2, STRIP.h - 2, 8, COL_POPUP);
  g->drawRoundRect(STRIP.x + 1, STRIP.y + 1, STRIP.w - 2, STRIP.h - 2, 8, COL_POPUP_EDGE);
}

// 막대: 왼쪽부터 켜지는 막대 16개. 켜진 막대는 물결처럼 움직인다
void paintVolumeBars() {
  constexpr uint8_t COUNT = 16;
  constexpr int16_t PITCH = 5, BW = 3, X0 = STRIP.x + 10, MID = STRIP.y + STRIP.h / 2, HALF = 8;
  paintStripFrame();
  const int16_t right = STRIP.x + STRIP.w - 9;
  if (volMuted) {
    drawAlpha(TXT_MUTE, right - TXT_MUTE.w, MID - TXT_MUTE.h / 2, COL_DIM);
  } else {
    drawNumber(NUM_S, (int)(volShown + 0.5f), true, right, MID - NUM_S[0].h / 2, 1, COL_TEXT);
  }
  float lit = volShown * COUNT / 100.0f;
  float t = millis() / 1000.0f;
  for (uint8_t i = 0; i < COUNT; i++) {
    float on = constrain(lit - i, 0.0f, 1.0f);
    float wave = volMuted ? 0.0f : sinf(i * 0.78f - t * 9.0f);
    int16_t half = HALF + (int16_t)lroundf(wave * 2.0f * on);
    // 오른쪽으로 갈수록, 위로 갈수록 밝다
    uint16_t top = volMuted ? COL_DIM : lerp565(0x04B3, 0x07FF, (uint8_t)(i * 255 / (COUNT - 1)));
    uint16_t bottom = volMuted ? COL_BORDER : 0x022B;
    uint8_t level = (uint8_t)(48 + on * (volMuted ? 70 : 207));
    int16_t x = X0 + i * PITCH, h = half * 2;
    for (int16_t r = 0; r < h; r++) {
      g->drawFastHLine(x, MID - half + r, BW, lerp565(COL_POPUP, lerp565(top, bottom, (uint8_t)(r * 255 / h)), level));
    }
  }
}

// 다이얼: 키 화면 위에 원형 그림을 얹고 링 불빛, 켜진 점, 표시선, 숫자를 겹친다
void paintVolumeDial() {
  const uint16_t *bg = DIAL_BG;
  const uint8_t *mask = DIAL_MASK.a;
  for (int16_t yy = 0; yy < DIAL_D; yy++) {
    for (int16_t xx = 0; xx < DIAL_D; xx++, bg++, mask++) {
      if (*mask) blend(DISC.x + xx, DISC.y + yy, (uint16_t)(*bg << 8 | *bg >> 8), *mask);
    }
  }
  constexpr uint16_t GLOW = 0x071F;  // #00E0FF
  float v = volShown / 100.0f;
  if (!volMuted) {
    drawAlpha(DIAL_RING, DISC.x + DIAL_RING_X, DISC.y + DIAL_RING_Y, GLOW, (uint16_t)(256 * v));
    for (uint8_t i = 0; i < DIAL_DOTS; i++) {
      float on = constrain(v * (DIAL_DOTS - 1) - i + 1, 0.0f, 1.0f);
      if (on <= 0) break;
      drawAlpha(DIAL_DOT, DISC.x + DIAL_C + DIAL_DOT_POS[i][0] - 6, DISC.y + DIAL_C + DIAL_DOT_POS[i][1] - 6, GLOW,
                (uint16_t)(256 * on));
    }
  }
  // 표시선: 양 끝이 둥근 짧은 선. 가장자리를 부드럽게 하고 둘레에 빛을 더한다
  float a = (135.0f + 270.0f * v) * DEG_TO_RAD;
  float ca = cosf(a), sa = sinf(a);
  const float cx = DISC.x + DIAL_C, cy = DISC.y + DIAL_C;
  int16_t mx = (int16_t)(cx + ca * 21), my = (int16_t)(cy + sa * 21);
  uint16_t col = volMuted ? COL_DIM : GLOW;
  for (int16_t py = my - 7; py <= my + 7; py++) {
    for (int16_t px = mx - 7; px <= mx + 7; px++) {
      float dx = px + 0.5f - cx, dy = py + 0.5f - cy;
      float along = constrain(dx * ca + dy * sa, 19.5f, 23.0f);
      float ex = dx - ca * along, ey = dy - sa * along;
      float d = sqrtf(ex * ex + ey * ey);
      float k = constrain(1.6f - d, 0.0f, 1.0f);
      if (!volMuted && d < 4.5f) k = max(k, 0.7f * (1.0f - d / 4.5f) * (1.0f - d / 4.5f));
      if (k > 0) blend(px, py, col, (uint16_t)(min(k, 1.0f) * 255));
    }
  }
  if (volMuted) {
    drawAlpha(TXT_MUTE_S, (int16_t)cx - TXT_MUTE_S.w / 2, (int16_t)cy - TXT_MUTE_S.h / 2, COL_DIM);
  } else {
    drawNumber(NUM_L, (int)(volShown + 0.5f), false, (int16_t)cx, (int16_t)cy - NUM_L[0].h / 2, 0, COL_TEXT);
  }
}

Rect popupRect() { return encIsVolume && volStyle == VolumeStyle::Dial ? DISC : STRIP; }

void paintPopup() {
  if (encIsVolume) {
    if (volStyle == VolumeStyle::Dial) {
      paintVolumeDial();
    } else {
      paintVolumeBars();
    }
    return;
  }
  constexpr int16_t MID = STRIP.y + STRIP.h / 2;
  paintStripFrame();
  g->setTextColor(COL_TEXT, COL_POPUP);
  if (encInput == 0) {  // 알림 글자만
    drawFitted(encText, W / 2, MID, STRIP.w - 16, POPUP_FONTS, 2);
    return;
  }
  drawFitted(encText, STRIP.x + 46, MID, 70, POPUP_FONTS, 2);
  // 돌린 만큼 흐르는 눈금. 가운데 눈금이 현재 위치
  constexpr int16_t CX = STRIP.x + 116, GAP_PX = 8;
  float base = floorf(tickPos);
  float frac = tickPos - base;
  for (int8_t k = -3; k <= 3; k++) {
    int16_t d = (int16_t)roundf((k + frac) * GAP_PX);
    if (abs(d) > 25) continue;
    g->drawFastVLine(CX + d, MID - 4, 9, lerp565(COL_DIM, COL_POPUP, (uint8_t)min(255, abs(d) * 9)));
  }
  g->fillRoundRect(CX - 1, MID - 8, 3, 17, 1, COL_ACTIVE);
}

void paintProfile(int16_t x) {
  g->fillRect(x, STAGE_Y, W, STAGE_H, COL_BG);
  char num[12];
  snprintf(num, sizeof(num), "%u / %u", profActive + 1, profTotal);
  g->setTextDatum(MC_DATUM);
  g->setTextColor(COL_DIM, COL_BG);
  g->drawString(num, x + W / 2, STAGE_Y + 20, 2);
  g->setTextColor(COL_TEXT, COL_BG);
  drawFitted(profile, x + W / 2, STAGE_Y + 52, W - 12, BIG_FONTS, 3);
  paintDots(x, STAGE_Y + 90, 12, 4, 2);
}

// 이전 화면을 통째로 옆으로 민다 (따로 저장해 둘 RAM이 필요 없다)
void shiftStage(int16_t dx) {
  uint16_t *px = static_cast<uint16_t *>(fb.getPointer());
  int16_t n = W - abs(dx);
  if (n <= 0) return;
  for (int16_t y = STAGE_Y; y < H; y++) {
    uint16_t *row = px + (int32_t)y * W;
    if (dx < 0) {
      memmove(row, row - dx, n * 2);
    } else {
      memmove(row + dx, row, n * 2);
    }
  }
}

void setPhase(Phase ph, uint32_t ms) {
  phase = ph;
  phaseStart = millis();
  phaseMs = ms ? ms : 1;
  posFrom = pos;
  shifted = 0;
}

bool same(const Rect &a, const Rect &b) { return a.x == b.x && a.y == b.y && a.w == b.w && a.h == b.h; }

void startPush(const Rect &r) {
  if (pushRow < push.h && !same(push, r)) {  // 다른 영역을 보내던 중이면 둘 다 들어가게 전체를 보낸다
    push = STAGE;
  } else {
    push = r;
  }
  pushRow = 0;
}

void composeFrame() {
  fb.setViewport(0, STAGE_Y, W, STAGE_H, false);  // 패널이 상태 바를 덮지 않게 잘라 낸다
  if (panel == Panel::Encoder) {
    fb.fillRect(0, STAGE_Y, W, STAGE_H, COL_BG);
    paintKeys();
    paintPopup();
  } else if (panel == Panel::Profile) {
    if (phase == Phase::Out) {
      int16_t d = (int16_t)((1.0f - pos) * W);  // 패널이 빠져나간 거리
      paintProfile(-profDir * d);
      fb.fillRect(profDir > 0 ? W - d : 0, STAGE_Y, d, STAGE_H, COL_BG);
      paintKeys(profDir * (W - d));
    } else {
      int16_t d = (int16_t)(pos * W);
      shiftStage(-profDir * (d - shifted));
      shifted = d;
      paintProfile(profDir * (W - d));
    }
  } else {
    fb.fillRect(0, STAGE_Y, W, STAGE_H, COL_BG);
    paintKeys();
  }
  fb.resetViewport();

  // 팝업이 뜨고 지는 동안에는 그 자리만 보내면 된다 (전체의 1/3 이하라 그만큼 부드럽다)
  Rect now = panel == Panel::Encoder ? popupRect() : Rect{0, 0, 0, 0};
  bool slide = panel == Panel::Profile;
  if (slide || stageDirty || (popup.w && now.w && !same(popup, now)) || (!popup.w && !now.w)) {
    startPush(STAGE);
  } else {
    startPush(now.w ? now : popup);
  }
  popup = now;
  stageDirty = slide;
}

void cancelPanel() {
  panel = Panel::None;
  pos = 0;
  popup = {0, 0, 0, 0};
  stageDirty = false;  // 부른 쪽에서 화면 전체를 다시 그린다
  pushRow = push.h;
}

// 패널을 걷고 키 화면으로 돌아간다. 엔코더 패널은 바로, 프로필 패널은 밀려나며 사라진다
void closePanel(uint32_t ms) {
  if (panel == Panel::Profile) {
    setPhase(Phase::Out, ms);
    return;
  }
  panel = Panel::None;
  pos = 0;
  composeFrame();
}

// 진행 중인 효과를 한 단계 진행한다. 한 프레임을 다 보낸 뒤에만 다음 프레임을 그린다.
void stageTick() {
  if (pushRow < push.h) {
    int16_t n = min<int16_t>(PIXELS_PER_TICK / push.w, push.h - pushRow);
    flush(push.x, push.y + pushRow, push.w, n);
    pushRow += n;
    return;
  }
  if (panel == Panel::None) return;
  uint32_t now = millis();
  uint32_t el = now - phaseStart;
  bool moving = false;
  if (phase == Phase::Hold) {
    if (el >= holdMs) {
      closePanel(PROF_OUT_MS);
      return;
    }
  } else {
    float t = el >= phaseMs ? 1.0f : (float)el / phaseMs;
    float e = easeOut(t);
    pos = phase == Phase::In ? posFrom + (1.0f - posFrom) * e : posFrom * (1.0f - e);
    moving = true;
    if (t >= 1.0f) {
      if (phase == Phase::In) {
        pos = 1.0f;
        composeFrame();
        setPhase(Phase::Hold, 1);
        return;
      }
      panel = Panel::None;
      pos = 0;
      composeFrame();  // 키 화면으로 마무리
      return;
    }
  }
  // 볼륨 숫자와 눈금은 목표값으로 부드럽게 따라간다
  if (panel == Panel::Encoder) {
    float k = min(1.0f, (now - lastFrameMs) / 70.0f);
    if (fabsf(volPct - volShown) > 0.3f) {
      volShown += (volPct - volShown) * k;
      if (fabsf(volPct - volShown) <= 0.3f) volShown = volPct;
      moving = true;
    }
    if (fabsf(tickTarget - tickPos) > 0.02f) {
      tickPos += (tickTarget - tickPos) * k;
      if (fabsf(tickTarget - tickPos) <= 0.02f) tickPos = tickTarget;
      moving = true;
    }
  }
  if (panel == Panel::Encoder && encIsVolume && volStyle == VolumeStyle::Bars && !volMuted) moving = true;  // 물결
  if (!moving) return;
  lastFrameMs = now;
  composeFrame();
}

void showEncoderPanel(uint32_t hold) {
  holdMs = hold;
  phaseStart = millis();  // 계속 돌리는 동안 유지
  if (panel == Panel::Encoder) return;
  panel = Panel::Encoder;
  pos = 1.0f;
  lastFrameMs = phaseStart;
  setPhase(Phase::Hold, 1);
  composeFrame();
}

bool canAnimate() { return !suspended && !progressActive && g != &tft; }

// 키 화면이 바뀌었는데 패널이 떠 있을 때: 팝업이면 뒤의 키까지 다시 그리고,
// 프로필 패널이면 키 화면으로 돌아올 때 함께 그려진다
void refreshBehindPanel() {
  if (panel != Panel::Encoder) return;
  stageDirty = true;
  composeFrame();
}

// 키 칸 하나를 바로 갱신
void drawKey(uint8_t i) {
  if (panel != Panel::None) {
    refreshBehindPanel();
    return;
  }
  paintKey(i);
  if (pushRow < push.h) {
    startPush(STAGE);  // 마지막 프레임을 보내는 중이면 처음부터 전체를 다시
    push = STAGE;
    return;
  }
  flush(GRID_X + (i % 3) * (CELL_W + GAP), GRID_Y + (i / 3) * (CELL_H + GAP), CELL_W, CELL_H);
}

void drawProfileDots() {
  if (panel != Panel::None) {
    refreshBehindPanel();
    return;
  }
  g->fillRect(0, 120, W, 8, COL_BG);
  paintDots(0, 124, 8, 2, 1);
  flush(0, 120, W, 8);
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

// 패널이 스스로 화면을 새로 그리는 방식을 깜빡임이 덜한 쪽으로 바꾼다 (SPI 속도와는 무관).
// 라이브러리 기본값은 약 80Hz에 프레임 단위 극성 반전이라, 반쪽 속도의 깜빡임이 보일 수 있다.
static void tunePanel() {
#ifdef ST7735_DRIVER
  tft.writecommand(0xB1);  // FRMCTR1: 850kHz / ((1*2+40) * (160+8+8+2)) = 약 114Hz
  tft.writedata(0x01);
  tft.writedata(0x08);
  tft.writedata(0x08);
  tft.writecommand(0xB4);  // INVCTR: 줄 단위 반전
  tft.writedata(0x00);
#endif
}

void uiBegin() {
  tft.init();
  tft.setRotation(1);
  tunePanel();
  fb.setColorDepth(16);
  if (fb.createSprite(W, H)) {  // BLE가 메모리를 쓰기 전에 잡아 둔다
    g = &fb;
  } else {
    Serial.println("ui: no framebuffer, effects off");
  }
  showBootSplash();
  uiRedraw();
}

void uiRedraw() {
  progressActive = false;
  cancelPanel();
  g->fillRect(0, 0, W, H, COL_BG);
  g->drawFastHLine(0, 16, W, COL_BORDER);
  drawProfile();
  drawClock();
  drawStatus();
  paintKeys();
  flush(0, 0, W, H);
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
  // 3) 엔코더/프로필 패널 효과
  if (g != &tft) stageTick();
}

void uiSuspend(bool on) {
  if (suspended == on) return;
  suspended = on;
  if (on) {
    progressActive = false;
    cancelPanel();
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
  bool changed = profKnown && active != profActive;
  uint32_t now = millis();
  if (changed) {
    if (dirHint && now - dirHintMs < 1000) {
      profDir = dirHint;
    } else {
      profDir = active > profActive ? 1 : -1;
    }
  }
  dirHint = 0;
  profKnown = true;
  profActive = active;
  profTotal = total;
  if (suspended || progressActive) return;
  if (!changed || !canAnimate()) {
    drawProfileDots();
    return;
  }
  // 지금 보이는 화면(키, 엔코더 패널, 이전 프로필 이름)을 밀어내며 새 이름이 들어온다
  bool fast = panel == Panel::Profile && now - lastProfMs < FAST_STEP_MS;
  lastProfMs = now;
  panel = Panel::Profile;
  holdMs = PROF_HOLD_MS;
  pos = 0;
  if (fast) {
    setPhase(Phase::In, 1);
  } else {
    setPhase(Phase::In, PROF_IN_MS);
  }
}

void uiProfileTurn(int8_t dir) {
  dirHint = dir;
  dirHintMs = millis();
}

void uiShowEncoder(uint8_t input, int8_t dir) {
  if (!canAnimate() || input < LABEL_ENC_CW || input > LABEL_ENC_PRESS) return;
  bool wasVolume = encIsVolume;
  bool visible = panel == Panel::Encoder;
  encInput = input;
  encIsVolume = volMask & (1 << (input - LABEL_ENC_CW));
  strlcpy(encText, labelGet(input), sizeof(encText));
  if (encIsVolume && !(visible && wasVolume)) volShown = volPct;  // 처음 뜰 때는 현재 값에서 시작
  tickTarget += dir;
  showEncoderPanel(ENC_HOLD_MS);
  if (pushRow >= push.h) composeFrame();  // 이름이 바뀌었을 수 있다
}

void uiSetVolume(uint8_t pct, bool muted, uint8_t mask) {
  if (pct > 100) pct = 100;
  bool changed = muted != volMuted;
  volPct = pct;
  volMuted = muted;
  volMask = mask & 7;
  if (panel != Panel::Encoder) volShown = pct;
  if (changed && canAnimate() && panel == Panel::Encoder && encIsVolume && phase == Phase::Hold) composeFrame();
}

void uiSetVolumeStyle(uint8_t style, bool preview) {
  volStyle = style == 0 ? VolumeStyle::Bars : VolumeStyle::Dial;
  if (!preview || !canAnimate()) return;
  encInput = LABEL_ENC_CW;
  encIsVolume = true;
  volShown = 0;  // 0에서 현재 값까지 올라가며 보여 준다
  showEncoderPanel(2000);
  if (phase == Phase::Hold) composeFrame();
}

void uiNotice(const char *text) {
  if (!canAnimate()) return;
  strlcpy(encText, text, sizeof(encText));
  encInput = 0;
  encIsVolume = false;
  showEncoderPanel(1500);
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
    if (panel != Panel::None && canAnimate()) {  // 키를 누르면 패널을 바로 걷고 눌림을 보여 준다
      if (panel == Panel::Profile) keyHoldUntil[key] += PROF_DISMISS_MS;
      if (phase != Phase::Out) closePanel(PROF_DISMISS_MS);
    }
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
    cancelPanel();
    lastProgressPct = -1;
    strlcpy(lastProgressTitle, title, sizeof(lastProgressTitle));
    g->fillRect(0, 0, W, H, COL_BG);
    drawBrandIcon(W / 2, 36);
    g->setTextDatum(MC_DATUM);
    g->setTextColor(COL_TEXT, COL_BG);
    g->drawString(title, W / 2, 68, 2);
  }
  if (redrawFrame || pct != lastProgressPct) {
    lastProgressPct = pct;
    drawProgressBar(pct);
    g->fillRect(0, 102, W, 20, COL_BG);
    g->setTextDatum(MC_DATUM);
    g->setTextColor(COL_DIM, COL_BG);
    if (sub && sub[0]) {
      g->drawString(sub, W / 2, 110, 2);
    } else {
      char buf[8];
      snprintf(buf, sizeof(buf), "%d%%", pct);
      g->drawString(buf, W / 2, 110, 2);
    }
    if (redrawFrame) {
      flush(0, 0, W, H);
    } else {
      flush(0, 84, W, 40);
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
