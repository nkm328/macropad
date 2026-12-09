#include "keymap.h"

#include <Keyboard.h>

namespace {

[[maybe_unused]] constexpr Action combo(const char *label, uint8_t key, uint8_t m1 = 0, uint8_t m2 = 0,
                                        uint8_t m3 = 0) {
  return {ActionType::Combo, label, {m1, m2, m3}, key, nullptr, nullptr};
}
[[maybe_unused]] constexpr Action media(const char *label, const uint8_t *report) {
  return {ActionType::Media, label, {0, 0, 0}, 0, report, nullptr};
}
[[maybe_unused]] constexpr Action text(const char *label, const char *str) {
  return {ActionType::Text, label, {0, 0, 0}, 0, nullptr, str};
}

}  // namespace

// 모든 입력을 평소 쓰지 않는 F13~F21로 USB 키보드(HID)로 보낸다. PC 앱이 USB 시리얼로 연결되어 있으면
// 앱은 이 키를 무시하고 시리얼 이벤트(@EV)로 동작을 실행한다 (ESP32의 BLE 키와 같은 역할).
// 펌웨어에서 직접 동작을 정하고 싶은 키는 combo()/media()/text()로 바꾸면 된다.
//   예) combo("Copy", 'c', KEY_LEFT_CTRL), media("Mute", KEY_MEDIA_MUTE)
//
// 키 배치 (위에서 본 모습)
//   KEY1 KEY2 KEY3
//   KEY4 KEY5 KEY6
const Action KEYMAP[KEY_COUNT] = {
    combo("F13", KEY_F13),
    combo("F14", KEY_F14),
    combo("F15", KEY_F15),
    combo("F16", KEY_F16),
    combo("F17", KEY_F17),
    combo("F18", KEY_F18),
};

const Action ENC_CW = combo("F19", KEY_F19);
const Action ENC_CCW = combo("F20", KEY_F20);
const Action ENC_PRESS = combo("F21", KEY_F21);
