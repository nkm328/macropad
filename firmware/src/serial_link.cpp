#include "serial_link.h"

#include <Arduino.h>
#include <BleKeyboard.h>
#include <string.h>

namespace {

const char *modName(uint8_t m) {
  switch (m) {
    case KEY_LEFT_CTRL:
    case KEY_RIGHT_CTRL:
      return "ctrl";
    case KEY_LEFT_SHIFT:
    case KEY_RIGHT_SHIFT:
      return "shift";
    case KEY_LEFT_ALT:
    case KEY_RIGHT_ALT:
      return "alt";
    case KEY_LEFT_GUI:
    case KEY_RIGHT_GUI:
      return "win";
    default:
      return nullptr;
  }
}

// 키 코드를 이름으로. 지원하지 않는 키면 false
bool keyName(uint8_t k, char *out, size_t n) {
  if (k >= KEY_F13 && k <= KEY_F24) {
    snprintf(out, n, "f%d", 13 + (k - KEY_F13));
    return true;
  }
  if (k >= KEY_F1 && k <= KEY_F12) {
    snprintf(out, n, "f%d", 1 + (k - KEY_F1));
    return true;
  }
  if (k >= 'A' && k <= 'Z') k = k - 'A' + 'a';
  if ((k >= 'a' && k <= 'z') || (k >= '0' && k <= '9')) {
    snprintf(out, n, "%c", k);
    return true;
  }
  const char *s = nullptr;
  switch (k) {
    case KEY_RETURN: s = "enter"; break;
    case KEY_ESC: s = "esc"; break;
    case KEY_TAB: s = "tab"; break;
    case KEY_BACKSPACE: s = "backspace"; break;
    case KEY_DELETE: s = "delete"; break;
    case KEY_INSERT: s = "insert"; break;
    case KEY_HOME: s = "home"; break;
    case KEY_END: s = "end"; break;
    case KEY_PAGE_UP: s = "pageup"; break;
    case KEY_PAGE_DOWN: s = "pagedown"; break;
    case KEY_UP_ARROW: s = "up"; break;
    case KEY_DOWN_ARROW: s = "down"; break;
    case KEY_LEFT_ARROW: s = "left"; break;
    case KEY_RIGHT_ARROW: s = "right"; break;
    case KEY_PRTSC: s = "printscreen"; break;
    case ' ': s = "space"; break;
    default: return false;
  }
  snprintf(out, n, "%s", s);
  return true;
}

const char *mediaName(const uint8_t *r) {
  struct { const uint8_t *report; const char *name; } table[] = {
      {KEY_MEDIA_NEXT_TRACK, "next"},   {KEY_MEDIA_PREVIOUS_TRACK, "prev"},
      {KEY_MEDIA_STOP, "stop"},         {KEY_MEDIA_PLAY_PAUSE, "play_pause"},
      {KEY_MEDIA_MUTE, "mute"},         {KEY_MEDIA_VOLUME_UP, "vol_up"},
      {KEY_MEDIA_VOLUME_DOWN, "vol_down"},
  };
  for (auto &e : table)
    if (r[0] == e.report[0] && r[1] == e.report[1]) return e.name;
  return nullptr;
}

}  // namespace

void serialSendAction(const Action &a) {
  switch (a.type) {
    case ActionType::Combo: {
      char line[64] = "@KEY ";
      for (uint8_t m : a.mods) {
        const char *mn = modName(m);
        if (mn) {
          strlcat(line, mn, sizeof(line));
          strlcat(line, "+", sizeof(line));
        }
      }
      char kn[16];
      if (!keyName(a.key, kn, sizeof(kn))) {
        Serial.printf("serial: unsupported key 0x%02X\n", a.key);
        return;
      }
      strlcat(line, kn, sizeof(line));
      Serial.println(line);
      break;
    }
    case ActionType::Media: {
      const char *mn = mediaName(a.media);
      if (mn)
        Serial.printf("@MEDIA %s\n", mn);
      else
        Serial.println("serial: unsupported media key");
      break;
    }
    case ActionType::Text:
      Serial.printf("@TEXT %s\n", a.text);
      break;
    case ActionType::None:
      break;
  }
}
