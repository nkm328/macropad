#include "backlight.h"

#include <Arduino.h>

#include "platform.h"

namespace {

Preferences prefs;
uint8_t level = 100;  // %
bool off = false;

void apply() {
  // 게이트 LOW = 켜짐이므로 듀티를 뒤집는다 (analogWrite 값 = HIGH 비율)
  uint8_t pct = off ? 0 : (level < BL_MIN ? BL_MIN : level);
  if (pct >= 100) {
    digitalWrite(BL_PIN, LOW);  // 항상 켜짐: PWM 없이 고정
    return;
  }
  if (pct == 0) {
    digitalWrite(BL_PIN, HIGH);
    return;
  }
  analogWrite(BL_PIN, 255 - (pct * 255) / 100);
}

}  // namespace

void blBegin() {
  pinMode(BL_PIN, OUTPUT);
  digitalWrite(BL_PIN, HIGH);  // 설정을 읽기 전까지 꺼짐 (R12 풀업과 같은 상태)
  analogWriteFreq(1000);
  analogWriteRange(255);
  prefs.begin("bl", false);
  uint32_t v = prefs.getUInt("level", 100);
  level = v > 100 ? 100 : (uint8_t)v;
  apply();
}

void blSetOff(bool o) {
  off = o;
  apply();
}

bool blHandleCommand(const char *line) {
  if (strncmp(line, "@BL ", 4) == 0) {
    long v = strtol(line + 4, nullptr, 10);
    if (v < 0) v = 0;
    if (v > 100) v = 100;
    if ((uint8_t)v != level) {
      level = (uint8_t)v;
      prefs.putUInt("level", level);
    }
    apply();
    Serial.printf("@BL OK %u\n", level);
    return true;
  }
  if (strncmp(line, "@BLOFF ", 7) == 0) {
    blSetOff(line[7] == '1');
    Serial.printf("@BLOFF OK %d\n", off ? 1 : 0);
    return true;
  }
  return false;
}
