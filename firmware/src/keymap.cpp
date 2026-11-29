#include "keymap.h"

#include <BleKeyboard.h>

namespace {

constexpr Action combo(const char *label, uint8_t key, uint8_t m1 = 0, uint8_t m2 = 0, uint8_t m3 = 0) {
  return {ActionType::Combo, label, {m1, m2, m3}, key, nullptr, nullptr};
}
constexpr Action media(const char *label, const uint8_t *report) {
  return {ActionType::Media, label, {0, 0, 0}, 0, report, nullptr};
}
constexpr Action text(const char *label, const char *str) {
  return {ActionType::Text, label, {0, 0, 0}, 0, nullptr, str};
}

}  // namespace

// 키 배치 (위에서 본 모습)
//   KEY1 KEY2 KEY3
//   KEY4 KEY5 KEY6
const Action KEYMAP[KEY_COUNT] = {
    combo("Copy", 'c', KEY_LEFT_CTRL),
    combo("Paste", 'v', KEY_LEFT_CTRL),
    combo("Undo", 'z', KEY_LEFT_CTRL),
    media("Prev", KEY_MEDIA_PREVIOUS_TRACK),
    media("Play", KEY_MEDIA_PLAY_PAUSE),
    media("Next", KEY_MEDIA_NEXT_TRACK),
};

const Action ENC_CW = media("Vol+", KEY_MEDIA_VOLUME_UP);
const Action ENC_CCW = media("Vol-", KEY_MEDIA_VOLUME_DOWN);
const Action ENC_PRESS = media("Mute", KEY_MEDIA_MUTE);
