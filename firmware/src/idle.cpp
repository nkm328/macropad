#include "idle.h"

#include <AnimatedGIF.h>
#include <Arduino.h>
#include <LittleFS.h>
#include <MD5Builder.h>
#include <Preferences.h>

#include "icons.h"
#include "transfer.h"
#include "ui.h"

namespace {

constexpr const char *GIF_PATH = "/idle.gif";
constexpr const char *TMP_PATH = "/idle.tmp";
constexpr int16_t SCREEN_W = 160, SCREEN_H = 128;
constexpr uint32_t IDLE_MIN_SECONDS = 60;  // 너무 자주 대기화면에 들어가지 않도록 최소 1분 (0 = 끔)

AnimatedGIF gif;
Preferences prefs;
bool fsOk = false;
bool active = false;
bool gifOpen = false;
uint32_t idleSeconds = 300;
bool wakeExecutes = false;
uint32_t lastInputMs = 0;
uint32_t nextFrameMs = 0;
bool stillImage = false;     // 한 장짜리 이미지라 다시 그릴 필요가 없음
int16_t offX = 0, offY = 0;  // GIF가 화면보다 작으면 가운데 정렬

// ---- AnimatedGIF 파일 콜백 (LittleFS) ----
File gifFile;

void *gifOpenCb(const char *name, int32_t *size) {
  gifFile = LittleFS.open(name, "r");
  if (!gifFile) return nullptr;
  *size = gifFile.size();
  return &gifFile;
}

void gifCloseCb(void *h) { static_cast<File *>(h)->close(); }

int32_t gifReadCb(GIFFILE *f, uint8_t *buf, int32_t len) {
  File *fh = static_cast<File *>(f->fHandle);
  int32_t remain = f->iSize - f->iPos;
  if (len > remain) len = remain;
  if (len <= 0) return 0;
  int32_t n = fh->read(buf, len);
  f->iPos = fh->position();
  return n;
}

int32_t gifSeekCb(GIFFILE *f, int32_t pos) {
  File *fh = static_cast<File *>(f->fHandle);
  fh->seek(pos);
  f->iPos = fh->position();
  return f->iPos;
}

// 한 줄씩 그린다. 투명 픽셀은 건너뛰어 이전 프레임이 남도록 한다(프레임 차분 GIF 대응).
void gifDrawCb(GIFDRAW *d) {
  static uint16_t line[SCREEN_W];
  int w = d->iWidth;
  if (w > SCREEN_W) w = SCREEN_W;
  const uint8_t *src = d->pPixels;
  const uint16_t *pal = d->pPalette;
  const int y = offY + d->iY + d->y;
  const int x0 = offX + d->iX;
  if (!d->ucHasTransparency) {
    for (int x = 0; x < w; x++) line[x] = pal[src[x]];
    uiDrawLine(x0, y, w, line);
    return;
  }
  int x = 0;
  while (x < w) {
    while (x < w && src[x] == d->ucTransparent) x++;  // 투명 구간 건너뛰기
    int start = x, n = 0;
    while (x < w && src[x] != d->ucTransparent) line[n++] = pal[src[x++]];
    if (n) uiDrawLine(x0 + start, y, n, line);
  }
}

// ---- 대기 진입/해제 ----
void enter() {
  if (active) return;
  if (fsOk && LittleFS.exists(GIF_PATH)) {
    if (gif.open(GIF_PATH, gifOpenCb, gifCloseCb, gifReadCb, gifSeekCb, gifDrawCb)) {
      gifOpen = true;
      offX = (SCREEN_W - gif.getCanvasWidth()) / 2;
      offY = (SCREEN_H - gif.getCanvasHeight()) / 2;
    } else {
      Serial.println("idle: gif open failed");
    }
  }
  if (!gifOpen && !uiIdleCanClock()) return;  // 보여 줄 이미지도 시계도 없음
  stillImage = false;
  active = true;
  uiIdleImage(gifOpen);
  uiSuspend(true);
  nextFrameMs = millis();
  Serial.println("@IDLE 1");
}

void leave() {
  if (!active) return;
  if (gifOpen) {
    gif.close();
    gifOpen = false;
  }
  active = false;
  uiSuspend(false);
  Serial.println("@IDLE 0");
}

// ---- 파일 업로드 ----
File upFile;
MD5Builder upMd5;

bool upSink(const uint8_t *data, size_t len) {
  upMd5.add(const_cast<uint8_t *>(data), len);
  return upFile.write(data, len) == len;
}

void upProgress(int pct) { uiShowProgress("Saving Image", pct); }

void receiveFile(const char *line) {
  TransferRequest req;
  if (!transferParse(line, "@FILE", req)) {
    Serial.println("@FILE ERR bad command");
    return;
  }
  if (!fsOk) {
    Serial.println("@FILE ERR no filesystem");
    return;
  }
  leave();
  LittleFS.remove(TMP_PATH);
  // 기존 GIF를 지운 뒤에도 공간이 모자라면 거절
  size_t freeBytes = LittleFS.totalBytes() - LittleFS.usedBytes();
  if (LittleFS.exists(GIF_PATH)) freeBytes += LittleFS.open(GIF_PATH, "r").size();
  if (req.size + 8192 > freeBytes) {  // 모자라면 안 쓰는 아이콘 캐시를 비우고 다시 계산
    iconsTrimUnused();
    freeBytes = LittleFS.totalBytes() - LittleFS.usedBytes();
    if (LittleFS.exists(GIF_PATH)) freeBytes += LittleFS.open(GIF_PATH, "r").size();
  }
  if (req.size + 8192 > freeBytes) {
    Serial.printf("@FILE ERR too large (free %u)\n", (unsigned)freeBytes);
    return;
  }
  LittleFS.remove(GIF_PATH);
  upFile = LittleFS.open(TMP_PATH, "w");
  if (!upFile) {
    Serial.println("@FILE ERR open failed");
    return;
  }
  upMd5.begin();
  uiShowProgress("Saving Image", 0);
  bool ok = transferReceive("@FILE", req, upSink, upProgress);
  upFile.close();
  upMd5.calculate();
  if (ok && upMd5.toString() != req.md5) {
    Serial.println("@FILE ERR md5 mismatch");
    ok = false;
  }
  if (!ok) {
    LittleFS.remove(TMP_PATH);
    uiEndProgress();
    uiNotice("Image fail");
    return;
  }
  LittleFS.rename(TMP_PATH, GIF_PATH);
  Serial.println("@FILE OK");
  uiEndProgress();
  uiNotice("Image OK");
  lastInputMs = millis();
}

}  // namespace

void idleBegin() {
  // 기본 파티션의 "spiffs" 영역을 LittleFS로 사용 (처음이면 포맷)
  fsOk = LittleFS.begin(true, "/littlefs", 10, "spiffs");
  if (!fsOk) Serial.println("idle: LittleFS mount failed");
  gif.begin(BIG_ENDIAN_PIXELS);
  prefs.begin("idle", false);
  idleSeconds = prefs.getUInt("sec", 300);
  if (idleSeconds > 0 && idleSeconds < IDLE_MIN_SECONDS) idleSeconds = IDLE_MIN_SECONDS;
  wakeExecutes = prefs.getBool("wake", false);
  uiIdleClock(prefs.getBool("clock", true), prefs.getUChar("clockpos", 1));
  lastInputMs = millis();
}

bool idleActive() { return active; }

bool idleNoteInput() {
  lastInputMs = millis();
  if (!active) return false;
  leave();
  return !wakeExecutes;
}

void idleTick() {
  uint32_t now = millis();
  if (!active) {
    if (idleSeconds && now - lastInputMs >= idleSeconds * 1000UL) enter();
    return;
  }
  if (uiIdleTick()) return;  // 이전 프레임을 보내는 중
  if (!gifOpen || stillImage || (int32_t)(now - nextFrameMs) < 0) return;
  static int frames = 0;
  int delayMs = 0;
  int r = gif.playFrame(false, &delayMs);
  uiIdleFrameDone();
  frames++;
  if (r == 0) {
    stillImage = frames == 1;
    frames = 0;
    gif.reset();  // 마지막 프레임 -> 처음부터 반복
  } else if (r < 0) {
    Serial.println("idle: gif decode error");
    leave();
    return;
  }
  if (delayMs < 20) delayMs = 20;  // 지연 0인 GIF도 너무 빨리 돌지 않게
  nextFrameMs = now + delayMs;
}

bool idleHandleCommand(const char *line) {
  if (strncmp(line, "@FILE ", 6) == 0) {
    receiveFile(line);
    return true;
  }
  if (strncmp(line, "@CFG idle ", 10) == 0) {
    idleSeconds = strtoul(line + 10, nullptr, 10);
    if (idleSeconds > 0 && idleSeconds < IDLE_MIN_SECONDS) idleSeconds = IDLE_MIN_SECONDS;
    prefs.putUInt("sec", idleSeconds);
    lastInputMs = millis();
    return true;
  }
  if (strncmp(line, "@CFG wake ", 10) == 0) {
    wakeExecutes = line[10] == '1';
    prefs.putBool("wake", wakeExecutes);
    return true;
  }
  if (strncmp(line, "@CFG clock ", 11) == 0) {
    unsigned on = 1, pos = 1;
    if (sscanf(line + 11, "%u %u", &on, &pos) >= 1) {
      prefs.putBool("clock", on != 0);
      prefs.putUChar("clockpos", (uint8_t)pos);
      uiIdleClock(on != 0, (uint8_t)pos);
    }
    return true;
  }
  if (strcmp(line, "@IDLE clear") == 0) {  // 앱 [초기화]: 저장된 대기화면 이미지 삭제
    leave();
    if (fsOk) {
      LittleFS.remove(GIF_PATH);
      LittleFS.remove(TMP_PATH);
    }
    Serial.println("@IDLE OK cleared");
    return true;
  }
  if (strcmp(line, "@IDLE now") == 0) {
    enter();
    if (!active) Serial.println("@IDLE ERR nothing to show");
    return true;
  }
  return false;
}
