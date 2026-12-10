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
//    막대와 이름 팝업은 아랫줄 아이콘 자리에 놓여 키 이름은 가리지 않는다
//  - 프로필: 돌린 방향으로 밀려 들어옴. 이름을 크게 보여 준 뒤 새 키 칸으로 이어짐
// 움직이는 동안에는 한 프레임을 몇 줄씩 나눠 보내 키 입력 처리가 밀리지 않게 한다 (stageTick).
//
// 대기화면 중에는 일반 화면 갱신을 멈추고 상태만 기억했다가, 복귀할 때 uiRedraw()로 전부 다시 그린다.
// 그동안 fb에는 이미지/GIF만 그려 두고, 시계는 TFT로 보내는 순간에 겹친다 (GIF가 이전 프레임을 이어 쓰므로).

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
constexpr uint16_t COL_AQUA = 0x5F5C;     // #5CEAE4
constexpr uint16_t COL_SKY = 0x557E;      // #56AEF7
constexpr uint16_t COL_VIOLET = 0x83DE;   // #847BF6
constexpr uint16_t COL_TEXT = 0xF7BE;     // #F2F4F7
constexpr uint16_t COL_DIM = 0x9CF3;      // #9CA3AF
constexpr uint16_t COL_POPUP = 0x0883;       // #0C1018
constexpr uint16_t COL_POPUP_EDGE = 0x3A0B;  // #384058
constexpr uint16_t COL_BLE_BG = 0x0B44;   // 어두운 초록 배지 배경
constexpr uint16_t COL_BLE_FG = 0x4EE8;   // #4ADE80

// 프로필 강조색 (앱이 @ACCENT로 정함): 켜진 점, 아이콘, 눌린 키, 볼륨
uint16_t accent = 0x061C;  // #00C2E0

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
uint8_t keyLevel[KEY_COUNT] = {};      // 눌림 표시 세기 0~255 (누르면 바로 255, 떼면 서서히 0)
uint32_t keyFadeStart[KEY_COUNT] = {};
constexpr uint32_t KEY_FADE_MS = 220;

// 경량 로컬 시계 (PC에서 @TIME으로 동기화 후 millis()로 유지 — RAM 12바이트)
bool clockSynced = false;
uint32_t clockBaseSec = 0;  // 0..86399
uint32_t clockSyncMs = 0;
int16_t lastClockMin = -1;
uint16_t dateY = 0;  // 동기화한 날짜 (0 = 앱이 날짜를 보내지 않음)
uint8_t dateM = 0, dateD = 0, dateW = 0;  // 요일 0 = 일요일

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

// 부드러운 글꼴(AlphaFont)의 글자 하나를 찾는다. 없으면 nullptr
const FontGlyph *fontGlyph(const AlphaFont &f, char c) {
  const char *p = c ? strchr(f.chars, c) : nullptr;
  return p ? &f.g[p - f.chars] : nullptr;
}

int16_t fontWidth(const AlphaFont &f, const char *text, int16_t tighten = 0) {  // 1/16px
  int16_t w = 0;
  for (; *text; text++) {
    if (const FontGlyph *gl = fontGlyph(f, *text)) w += gl->adv - tighten;
  }
  return w;
}

// 글자의 각 점을 put(x, y, 투명도)로 넘긴다. cx = 가로 가운데, cy = 대문자의 세로 가운데
template <typename Put>
void eachFontPixel(const AlphaFont &f, const char *text, int16_t cx, int16_t cy, int16_t tighten, Put put) {
  int32_t pen = cx * 16 - fontWidth(f, text, tighten) / 2;
  for (; *text; text++) {
    const FontGlyph *gl = fontGlyph(f, *text);
    if (!gl) continue;
    int16_t x = (int16_t)((pen + 8) >> 4) + gl->x;
    const uint8_t *a = f.a + gl->off;
    for (int16_t yy = 0; yy < f.h; yy++) {
      for (int16_t xx = 0; xx < gl->w; xx++, a++) {
        if (*a) put(x + xx, cy - f.mid + yy, *a);
      }
    }
    pen += gl->adv - tighten;
  }
}

// 키 이름: 칸을 넘으면 글자 사이를 조금씩 좁힌다 (최대 1px)
void drawKeyLabel(const char *text, int16_t cx, int16_t cy, uint16_t color) {
  if (g == &tft) {  // fb가 없으면 겹쳐 그릴 수 없다
    g->setTextDatum(MC_DATUM);
    g->setTextColor(color);
    g->drawString(text, cx, cy, 2);
    return;
  }
  int16_t over = fontWidth(FONT_KEY, text) - (CELL_W - 4) * 16;
  int16_t n = strlen(text);
  int16_t tighten = over > 0 && n ? min<int16_t>(16, over / n + 1) : 0;
  // 아주 넓은 이름은 그래도 넘칠 수 있다: 옆 칸에 번지지 않게 칸 안만 그린다
  const int16_t left = cx - CELL_W / 2 + 1, right = left + CELL_W - 3;
  eachFontPixel(FONT_KEY, text, cx, cy, tighten, [=](int16_t x, int16_t y, uint8_t a) {
    if (x >= left && x <= right) blend(x, y, color, a);
  });
}

// 기본 아이콘 (24x24, 4비트 투명도). id는 앱 glyphs.py의 순서
void drawGlyph(uint8_t id, int16_t x, int16_t y, uint16_t color) {
  if (id >= GLYPH_COUNT || g == &tft) return;
  const uint8_t *a = GLYPH_A + (uint32_t)id * GLYPH_BYTES;
  for (int16_t i = 0; i < GLYPH_SIZE * GLYPH_SIZE; i++) {
    uint8_t v = (i & 1) ? (a[i >> 1] & 15) : (a[i >> 1] >> 4);
    if (v) blend(x + i % GLYPH_SIZE, y + i / GLYPH_SIZE, color, v * 17);
  }
}

// 강조색 위에 올리는 글자색: 밝은 색이면 검정, 어두운 색이면 흰색
uint16_t onAccent() {
  uint16_t r = (accent >> 11) << 3, gr = ((accent >> 5) & 63) << 2, b = (accent & 31) << 3;
  return r * 30 + gr * 59 + b * 11 >= 110 * 100 ? 0x0841 : 0xFFFF;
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
    if (uint8_t lv = keyLevel[i]) {  // 눌림: 강조색 테두리
      uint16_t c = lerp565(COL_BORDER, accent, lv);
      g->drawRoundRect(x, y, CELL_W, CELL_H, 4, c);
      g->drawRoundRect(x + 1, y + 1, CELL_W - 2, CELL_H - 2, 3, c);
    }
    return;
  }
  // 기본 칸: 아이콘(위) + 이름(아래). 눌리면 강조색으로 차면서 2px 작아지고, 떼면 서서히 돌아온다
  const uint8_t lv = keyLevel[i];
  const int16_t in = lv > 150 ? 2 : lv > 50 ? 1 : 0;
  if (in) g->fillRoundRect(x, y, CELL_W, CELL_H, 5, lerp565(COL_BG, accent, lv / 4));  // 둘레의 옅은 빛
  g->fillRoundRect(x + in, y + in, CELL_W - in * 2, CELL_H - in * 2, 4, lerp565(COL_CELL, accent, lv));
  if (!in) g->drawRoundRect(x, y, CELL_W, CELL_H, 4, lerp565(COL_BORDER, accent, lv));
  uint16_t over = onAccent();
  drawGlyph(keyGlyphGet(i), x + (CELL_W - GLYPH_SIZE) / 2, y + 5, lerp565(accent, over, lv));
  drawKeyLabel(labelGet(i), x + CELL_W / 2, y + 39, lerp565(COL_TEXT, over, lv));
}

void drawStatus() {
  g->fillRect(124, 0, W - 124, 16, COL_BG);
  constexpr int16_t px = 127, py = 2, pw = 31, ph = 12;
  uint16_t bg, fg;
  const char *tag;
  if (simMode) {
    bg = lerp565(COL_BG, accent, 75);
    fg = accent;
    tag = "SIM";
  } else if (connected) {
    bg = COL_BLE_BG;
    fg = COL_BLE_FG;
    tag = "BLE";
  } else {
    bg = lerp565(COL_BG, accent, 75);
    fg = accent;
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
  g->fillCircle(5, 8, 2, accent);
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
    g->fillCircle(startX + i * spacing, y, on ? rOn : rOff, on ? accent : COL_BORDER);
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
constexpr Rect STRIP = {5, 67, 150, 32};  // 막대/이름 팝업: 윗줄 이름과 아랫줄 이름 사이
constexpr Rect DISC = {(W - DIAL_D) / 2, 68 - DIAL_D / 2, DIAL_D, DIAL_D};  // 다이얼 팝업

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
bool recompose = false;     // 다음 stageTick에서 움직임이 없어도 다시 그린다
bool stageDirty = true;     // 팝업 밖의 키 화면도 TFT와 다르다 -> 전체를 보내야 한다
uint32_t lastFrameMs = 0;

float easeOut(float t) {
  float u = 1.0f - t;
  return 1.0f - u * u * u;
}

// ---- 볼륨 화면 ----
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
    uint16_t top = volMuted ? COL_DIM : lerp565(lerp565(COL_BG, accent, 170), lerp565(accent, 0xFFFF, 30), (uint8_t)(i * 255 / (COUNT - 1)));
    uint16_t bottom = volMuted ? COL_BORDER : lerp565(COL_BG, accent, 80);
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
  const uint16_t GLOW = lerp565(accent, 0xFFFF, 30);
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
  g->fillRoundRect(CX - 1, MID - 8, 3, 17, 1, accent);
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
  recompose = false;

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
  if (!moving && !recompose) return;
  lastFrameMs = now;
  composeFrame();
}

void drawKey(uint8_t i);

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

void releaseKey(uint8_t i) {
  keyShown[i] = false;
  keyFadeStart[i] = millis();
  if (panel != Panel::None || g == &tft) {  // 팝업이 떠 있으면 전체를 다시 그려야 하므로 효과 없이 끈다
    keyLevel[i] = 0;
    drawKey(i);
  }
}

bool canAnimate() { return !suspended && !progressActive && g != &tft; }

// 키 화면이 바뀌었는데 패널이 떠 있을 때: 팝업이면 뒤의 키까지 다시 그리고,
// 프로필 패널이면 키 화면으로 돌아올 때 함께 그려진다
void refreshBehindPanel() {
  if (panel != Panel::Encoder) return;
  stageDirty = true;
  recompose = true;  // 명령이 몰려와도 화면은 다음 stageTick에서 한 번만 그린다
}

// 키 칸 하나를 바로 갱신
void drawKey(uint8_t i) {
  if (panel != Panel::None) {
    refreshBehindPanel();
    return;
  }
  g->fillRect(GRID_X + (i % 3) * (CELL_W + GAP), GRID_Y + (i / 3) * (CELL_H + GAP), CELL_W, CELL_H, COL_BG);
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

// ---- 대기화면: fb의 이미지 위에 시계를 겹쳐 보낸다 ----
constexpr int16_t CLOCK_H = 70;     // 시계가 차지하는 높이 (시간, 날짜, 초 막대)
constexpr int16_t BAR_Y = 65, BAR_X = 40, BAR_W = 80;
uint8_t *clockMask = nullptr;       // W x CLOCK_H: 위 4비트 = 글자, 아래 4비트 = 그림자
bool clockOn = true;
uint8_t clockPos = 1;               // 0 = 위, 1 = 가운데, 2 = 아래
bool idleImage = false;             // 뒤에 이미지가 있는지 (있을 때만 그림자)
int16_t idleClockMin = -1;          // 마스크에 그려 둔 시각 (분)
int16_t idleClockSec = -1;
int16_t idleRow = H, idleEnd = H;   // TFT로 보내는 중인 줄 범위
int16_t dirtyTop = H, dirtyBottom = 0;  // GIF가 이번 프레임에 바꾼 줄

bool clockVisible() { return clockOn && clockSynced && clockMask; }
int16_t clockTop() { return clockPos == 0 ? 4 : clockPos == 2 ? H - CLOCK_H - 2 : (H - CLOCK_H) / 2; }

// 동기화한 날짜에 자정을 넘긴 횟수만큼 더한다
void currentDate(uint8_t &m, uint8_t &d, uint8_t &w) {
  static constexpr uint8_t DAYS[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
  uint32_t days = (clockBaseSec + (millis() - clockSyncMs) / 1000UL) / 86400UL;
  uint16_t y = dateY;
  m = dateM;
  d = dateD;
  w = (dateW + days) % 7;
  while (days--) {
    bool leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
    if (++d > DAYS[m - 1] + (m == 2 && leap)) {
      d = 1;
      if (++m > 12) {
        m = 1;
        y++;
      }
    }
  }
}

void buildClockMask() {
  static constexpr const char *WDAY[7] = {"SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"};
  idleClockMin = currentClockMinute();
  memset(clockMask, 0, W * CLOCK_H);
  auto ink = [](int16_t x, int16_t y, uint8_t a) {
    if (x < 0 || x >= W || y < 0 || y >= CLOCK_H) return;
    uint8_t &m = clockMask[y * W + x];
    m = max<uint8_t>(m, a & 0xF0);
  };
  char buf[16];
  snprintf(buf, sizeof(buf), "%02d:%02d", idleClockMin / 60, idleClockMin % 60);
  eachFontPixel(FONT_CLOCK, buf, W / 2, 21, -24, ink);
  if (dateY) {
    uint8_t m, d, w;
    currentDate(m, d, w);
    snprintf(buf, sizeof(buf), "%u.%02u  %s", m, d, WDAY[w]);
    eachFontPixel(FONT_DATE, buf, W / 2, 54, -8, ink);
  }
  if (!idleImage) return;
  // 글자 둘레 2px에 그림자: 밝은 이미지 위에서도 읽히게
  for (int16_t y = 0; y < CLOCK_H; y++) {
    for (int16_t x = 0; x < W; x++) {
      uint8_t best = 0;
      for (int8_t dy = -2; dy <= 2; dy++) {
        for (int8_t dx = -2; dx <= 2; dx++) {
          int16_t xx = x + dx, yy = y + dy;
          if (xx < 0 || xx >= W || yy < 0 || yy >= CLOCK_H) continue;
          uint8_t v = clockMask[yy * W + xx] >> 4;
          if (dx * dx + dy * dy > 2) v /= 2;
          best = max(best, v);
        }
      }
      clockMask[y * W + x] |= best * 3 / 4;
    }
  }
}

inline uint16_t mix(uint16_t d, uint16_t c, uint8_t a16) {  // a16 = 0~15
  return a16 ? lerp565(d, c, a16 * 17) : d;
}

// fb의 한 줄에 시계를 겹쳐 TFT로 보낸다
void pushIdleRow(int16_t y) {
  uint16_t *src = static_cast<uint16_t *>(fb.getPointer()) + (int32_t)y * W;
  int16_t cy = y - clockTop();
  if (!clockVisible() || cy < 0 || cy >= CLOCK_H) {
    tft.pushImage(0, y, W, 1, src);
    return;
  }
  static uint16_t line[W];
  const uint8_t *m = clockMask + cy * W;
  bool bar = cy >= BAR_Y && cy < BAR_Y + 3;
  int16_t barEnd = BAR_X + idleClockSec * BAR_W / 59;
  for (int16_t x = 0; x < W; x++) {
    uint16_t c = src[x];
    if (m[x] || (bar && x >= BAR_X && x < BAR_X + BAR_W)) {
      c = (uint16_t)(c << 8 | c >> 8);
      if (m[x]) {
        c = mix(mix(c, COL_BG, m[x] & 15), cy < 43 ? 0xFFFF : COL_TEXT, m[x] >> 4);
      } else {
        c = x < barEnd ? accent : lerp565(c, idleImage ? COL_BG : COL_BORDER, 170);
      }
      c = (uint16_t)(c << 8 | c >> 8);
    }
    line[x] = c;
  }
  tft.pushImage(0, y, W, 1, line);
}

void pushIdle(int16_t top, int16_t bottom) {  // [top, bottom) 줄을 다음 uiIdleTick부터 나눠 보낸다
  if (top >= bottom) return;
  if (idleRow < idleEnd) {  // 보내던 것이 남았으면 합친다
    top = min(top, idleRow);
    bottom = max(bottom, idleEnd);
  }
  idleRow = top;
  idleEnd = bottom;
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
    if (keyShown[i] && !keyPhys[i] && (int32_t)(now - keyHoldUntil[i]) >= 0) releaseKey(i);
    if (!keyShown[i] && keyLevel[i]) {  // 서서히 꺼짐. 한 번에 한 칸씩 그려 입력이 밀리지 않게 한다
      uint32_t el = now - keyFadeStart[i];
      uint8_t lv = el >= KEY_FADE_MS ? 0 : 255 - el * 255 / KEY_FADE_MS;
      if (lv == 0 || keyLevel[i] - lv >= 16) {
        keyLevel[i] = lv;
        drawKey(i);
      }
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
    if (g == &tft) {
      tft.fillScreen(COL_BG);
    } else {
      if (!clockMask) clockMask = static_cast<uint8_t *>(malloc(W * CLOCK_H));  // 대기 중에만 쓴다 (약 10KB)
      fb.fillRect(0, 0, W, H, COL_BG);
      idleClockMin = idleClockSec = -1;
      idleRow = idleEnd = H;
      dirtyTop = H;
      dirtyBottom = 0;
      pushIdle(0, H);
    }
  } else {
    free(clockMask);
    clockMask = nullptr;
    for (uint8_t i = 0; i < KEY_COUNT; i++) {
      keyPhys[i] = false;
      keyShown[i] = false;
      keyLevel[i] = 0;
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

void uiSetAccent(uint16_t color) {
  if (color == accent) return;
  accent = color;
  if (suspended || progressActive) return;
  drawProfile();
  drawStatus();
  if (g == &tft) {
    for (uint8_t i = 0; i < KEY_COUNT; i++) drawKey(i);
    return;
  }
  stageDirty = true;
  if (panel != Panel::Profile || phase == Phase::Hold) composeFrame();  // 움직이는 중이면 다음 프레임에 반영된다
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

void uiSetTime(uint8_t hour, uint8_t minute, uint8_t second, uint16_t year, uint8_t month, uint8_t day, uint8_t wday) {
  if (hour >= 24 || minute >= 60 || second >= 60) return;
  bool wasSynced = clockSynced;
  clockSynced = true;
  clockBaseSec = (uint32_t)hour * 3600UL + (uint32_t)minute * 60UL + (uint32_t)second;
  clockSyncMs = millis();
  lastClockMin = -1;
  if (year && month >= 1 && month <= 12 && day >= 1 && day <= 31 && wday < 7) {
    dateY = year;
    dateM = month;
    dateD = day;
    dateW = wday;
  }
  idleClockMin = -1;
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
    keyShown[key] = true;
    if (keyLevel[key] != 255) {
      keyLevel[key] = 255;
      if (!suspended && !progressActive) drawKey(key);
    }
  } else {
    if (keyShown[key] && !suspended && !progressActive && (int32_t)(millis() - keyHoldUntil[key]) >= 0) releaseKey(key);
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
  if (g == &tft) {
    tft.pushImage(x, y, w, 1, const_cast<uint16_t *>(pixels));
    return;
  }
  memcpy(static_cast<uint16_t *>(fb.getPointer()) + (int32_t)y * W + x, pixels, w * 2);
  dirtyTop = min(dirtyTop, y);
  dirtyBottom = max<int16_t>(dirtyBottom, y + 1);
}

void uiIdleFrameDone() {
  pushIdle(dirtyTop, dirtyBottom);
  dirtyTop = H;
  dirtyBottom = 0;
}

void uiIdleImage(bool on) { idleImage = on; }

bool uiIdleCanClock() { return clockOn && clockSynced && g != &tft; }

void uiIdleClock(bool on, uint8_t pos) {
  if (on == clockOn && pos == clockPos) return;
  clockOn = on;
  clockPos = pos > 2 ? 1 : pos;
  if (suspended && g != &tft) pushIdle(0, H);
}

bool uiIdleTick() {
  if (g == &tft) return false;
  if (idleRow >= idleEnd && clockVisible()) {  // 시계는 화면을 다 보낸 뒤에만 바꾼다
    int16_t sec = (clockBaseSec + (millis() - clockSyncMs) / 1000UL) % 60;
    if (sec != idleClockSec) {
      idleClockSec = sec;
      const int16_t top = clockTop();
      if (currentClockMinute() != idleClockMin) {
        buildClockMask();
        pushIdle(top, top + CLOCK_H);
      } else {
        pushIdle(top + BAR_Y, top + BAR_Y + 3);
      }
    }
  }
  if (idleRow >= idleEnd) return false;
  int16_t stop = min<int16_t>(idleRow + PIXELS_PER_TICK / W, idleEnd);
  tft.startWrite();
  while (idleRow < stop) pushIdleRow(idleRow++);
  tft.endWrite();
  return true;
}

static_assert(CELL_W == ICON_W && CELL_H == ICON_H, "icon size must match key cell");
