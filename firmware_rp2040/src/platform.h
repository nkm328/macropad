#pragma once
// RP2040(Arduino-Pico) 호환 계층: ESP32 코드에서 쓰던 Preferences(NVS)와 LittleFS 용량 함수를 대신한다.
// 설정은 LittleFS의 /prefs/<이름공간>.<키> 파일 하나에 값 하나로 저장한다 (쓰기 빈도가 낮아 충분).

#include <Arduino.h>
#include <LittleFS.h>

inline size_t fsTotalBytes() {
  FSInfo info;
  return LittleFS.info(info) ? info.totalBytes : 0;
}

inline size_t fsUsedBytes() {
  FSInfo info;
  return LittleFS.info(info) ? info.usedBytes : 0;
}

class Preferences {
 public:
  bool begin(const char *ns, bool /*readOnly*/ = false) {
    ns_ = ns;
    if (!LittleFS.exists("/prefs")) LittleFS.mkdir("/prefs");
    return true;
  }

  String getString(const char *key, const String &def = String()) {
    File f = LittleFS.open(path(key), "r");
    if (!f) return def;
    String s = f.readString();
    f.close();
    return s;
  }
  size_t putString(const char *key, const String &value) {
    File f = LittleFS.open(path(key), "w");
    if (!f) return 0;
    size_t n = f.print(value);
    f.close();
    return n;
  }

  uint32_t getUInt(const char *key, uint32_t def = 0) {
    String s = getString(key, "");
    return s.length() ? strtoul(s.c_str(), nullptr, 10) : def;
  }
  size_t putUInt(const char *key, uint32_t v) { return putString(key, String(v)); }

  bool getBool(const char *key, bool def = false) {
    String s = getString(key, "");
    return s.length() ? s == "1" : def;
  }
  size_t putBool(const char *key, bool v) { return putString(key, v ? "1" : "0"); }

 private:
  String ns_;
  String path(const char *key) const { return "/prefs/" + ns_ + "." + key; }
};
