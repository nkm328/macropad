#include "labels.h"

#include <Preferences.h>
#include <string.h>

#include "keymap.h"

namespace {

Preferences prefs;
char labels[LABEL_COUNT][LABEL_MAX_LEN + 1];

const char *defaultLabel(uint8_t i) {
  if (i < KEY_COUNT) return KEYMAP[i].label;
  if (i == LABEL_ENC_CW) return ENC_CW.label;
  if (i == LABEL_ENC_CCW) return ENC_CCW.label;
  return ENC_PRESS.label;
}

void key(uint8_t i, char *out) { snprintf(out, 4, "l%u", i); }

}  // namespace

void labelsBegin() {
  prefs.begin("labels", false);
  for (uint8_t i = 0; i < LABEL_COUNT; i++) {
    char k[4];
    key(i, k);
    String s = prefs.getString(k, defaultLabel(i));
    strlcpy(labels[i], s.c_str(), sizeof(labels[i]));
  }
}

const char *labelGet(uint8_t i) { return i < LABEL_COUNT ? labels[i] : ""; }

bool labelSet(uint8_t i, const char *text) {
  if (i >= LABEL_COUNT) return false;
  char buf[LABEL_MAX_LEN + 1];
  // 화면 폰트에 없는 문자(비 ASCII)는 '?'로 바꾼다
  size_t n = 0;
  for (const char *p = text; *p && n < LABEL_MAX_LEN; p++) {
    unsigned char c = *p;
    buf[n++] = (c >= 0x20 && c < 0x7F) ? c : '?';
  }
  buf[n] = '\0';
  if (strcmp(buf, labels[i]) == 0) return false;  // 같으면 플래시 쓰기 생략
  strlcpy(labels[i], buf, sizeof(labels[i]));
  char k[4];
  key(i, k);
  prefs.putString(k, labels[i]);
  return true;
}
