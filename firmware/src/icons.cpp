#include "icons.h"

#include <Arduino.h>
#include <LittleFS.h>
#include <MD5Builder.h>
#include <Preferences.h>

#include <vector>

#include "config.h"
#include "transfer.h"
#include "ui.h"

namespace {

constexpr const char *DIR = "/ic";
constexpr const char *TMP_PATH = "/ic/tmp.bin";
constexpr size_t CACHE_MAX = 160 * 1024;  // 캐시 상한 (약 40개). 넘으면 안 쓰는 아이콘부터 지움

Preferences prefs;
bool fsOk = false;
uint16_t pixels[KEY_COUNT][ICON_W * ICON_H];  // 키 6개 x 3876B = 약 23KB
bool has[KEY_COUNT] = {};
char hashes[KEY_COUNT][17] = {};
char wanted[KEY_COUNT][17] = {};  // 앱이 마지막으로 요청한 해시 (늦게 도착한 이전 프로필 아이콘 무시용)

bool validHash(const char *h) {
  if (strlen(h) != 16) return false;
  for (const char *p = h; *p; p++)
    if (!isxdigit((unsigned char)*p)) return false;
  return true;
}

String pathOf(const char *hash) { return String(DIR) + "/" + hash + ".bin"; }

bool loadFile(uint8_t key, const char *hash) {
  File f = LittleFS.open(pathOf(hash), "r");
  if (!f || f.size() != ICON_BYTES) return false;
  bool ok = f.read(reinterpret_cast<uint8_t *>(pixels[key]), ICON_BYTES) == ICON_BYTES;
  f.close();
  return ok;
}

bool setKey(uint8_t key, const char *hash) {
  bool ok = hash && loadFile(key, hash);
  if (ok) {
    has[key] = true;
    strlcpy(hashes[key], hash, sizeof(hashes[key]));
  } else {
    has[key] = false;
    hashes[key][0] = '\0';
  }
  char k[4];
  snprintf(k, sizeof(k), "h%u", key);
  prefs.putString(k, hashes[key]);
  uiSetKeyPressed(key, false);  // 칸 다시 그리기
  return ok;
}

bool inUse(const String &name) {
  for (uint8_t i = 0; i < KEY_COUNT; i++)
    if (has[i] && name == String(hashes[i]) + ".bin") return true;
  return false;
}

void removeUnused() {
  File dir = LittleFS.open(DIR);
  if (!dir) return;
  std::vector<String> names;
  for (File f = dir.openNextFile(); f; f = dir.openNextFile()) names.push_back(f.name());
  dir.close();
  for (const String &name : names)
    if (!inUse(name)) LittleFS.remove(String(DIR) + "/" + name);
}

// 캐시가 상한을 넘거나 플래시 여유가 모자라면 현재 키에 쓰이지 않는 아이콘을 지운다
void trimCache(size_t incoming) {
  size_t total = 0;
  File dir = LittleFS.open(DIR);
  if (!dir) return;
  for (File f = dir.openNextFile(); f; f = dir.openNextFile()) total += f.size();
  dir.close();
  size_t freeBytes = LittleFS.totalBytes() - LittleFS.usedBytes();
  if (total + incoming > CACHE_MAX || freeBytes < incoming + 16384) removeUnused();
}

File upFile;
MD5Builder upMd5;

bool upSink(const uint8_t *data, size_t len) {
  upMd5.add(const_cast<uint8_t *>(data), len);
  return upFile.write(data, len) == len;
}

void receiveIcon(const char *line) {
  int key = -1;
  char hash[17] = {0};
  unsigned long size = 0, baud = 0;
  TransferRequest req;
  int n = sscanf(line, "@ICON %d %16s %lu %32s %lu", &key, hash, &size, req.md5, &baud);
  if (n < 4 || key < 0 || key >= KEY_COUNT || !validHash(hash) || size != ICON_BYTES ||
      strlen(req.md5) != 32) {
    Serial.println("@ICON ERR bad command");
    return;
  }
  if (!fsOk) {
    Serial.println("@ICON ERR no filesystem");
    return;
  }
  req.size = size;
  req.baud = (n == 5 && baud >= TRANSFER_BASE_BAUD && baud <= 2000000) ? baud : 0;
  trimCache(size);
  upFile = LittleFS.open(TMP_PATH, "w");
  if (!upFile) {
    Serial.println("@ICON ERR open failed");
    return;
  }
  upMd5.begin();
  bool ok = transferReceive("@ICON", req, upSink, nullptr);
  upFile.close();
  upMd5.calculate();
  if (ok && upMd5.toString() != req.md5) {
    Serial.println("@ICON ERR md5 mismatch");
    ok = false;
  }
  if (!ok) {
    LittleFS.remove(TMP_PATH);
    return;
  }
  String dst = pathOf(hash);
  LittleFS.remove(dst);
  if (!LittleFS.rename(TMP_PATH, dst)) {
    LittleFS.remove(TMP_PATH);
    Serial.println("@ICON ERR rename failed");
    return;
  }
  if (strcmp(wanted[key], hash) == 0) setKey(key, hash);  // 그 사이 다른 아이콘이 요청됐으면 캐시만
  Serial.println("@ICON OK");
}

}  // namespace

void iconsBegin() {
  fsOk = LittleFS.totalBytes() > 0;  // idle.cpp에서 이미 마운트
  if (fsOk && !LittleFS.exists(DIR)) LittleFS.mkdir(DIR);
  prefs.begin("icons", false);
  for (uint8_t i = 0; i < KEY_COUNT; i++) {
    char k[4];
    snprintf(k, sizeof(k), "h%u", i);
    String h = prefs.getString(k, "");
    if (fsOk && validHash(h.c_str()) && loadFile(i, h.c_str())) {
      has[i] = true;
      strlcpy(hashes[i], h.c_str(), sizeof(hashes[i]));
    }
  }
}

void iconsTrimUnused() {
  if (fsOk) removeUnused();
}

const uint16_t *iconGet(uint8_t key) { return key < KEY_COUNT && has[key] ? pixels[key] : nullptr; }

bool iconsHandleCommand(const char *line) {
  if (strncmp(line, "@ICONSET ", 9) == 0) {
    int key = -1;
    char hash[17] = {0};
    if (sscanf(line + 9, "%d %16s", &key, hash) != 2 || key < 0 || key >= KEY_COUNT) {
      Serial.println("@ICONSET ERR bad command");
      return true;
    }
    if (strcmp(hash, "-") == 0) {
      wanted[key][0] = '\0';
      if (has[key]) setKey(key, nullptr);
      Serial.printf("@ICONSET OK %d\n", key);
      return true;
    }
    if (!fsOk || !validHash(hash)) {
      Serial.printf("@ICONSET ERR %d\n", key);
      return true;
    }
    strlcpy(wanted[key], hash, sizeof(wanted[key]));
    if (has[key] && strcmp(hashes[key], hash) == 0) {
      Serial.printf("@ICONSET OK %d\n", key);  // 이미 같은 아이콘
    } else if (LittleFS.exists(pathOf(hash)) && setKey(key, hash)) {
      Serial.printf("@ICONSET OK %d\n", key);
    } else {
      LittleFS.remove(pathOf(hash));  // 손상된 캐시 파일이면 지우고 다시 받는다
      Serial.printf("@ICONSET NEED %d %s\n", key, hash);
    }
    return true;
  }
  if (strncmp(line, "@ICON ", 6) == 0) {
    receiveIcon(line);
    return true;
  }
  return false;
}
