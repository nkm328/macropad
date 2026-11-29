#pragma once
#include <stdint.h>

#include "config.h"

enum class ActionType : uint8_t { None, Combo, Media, Text };

struct Action {
  ActionType type;
  const char *label;       // 화면에 표시할 이름 (영문, 6자 이내 권장)
  uint8_t mods[3];         // Combo: 수식키 (KEY_LEFT_CTRL 등), 0 = 없음
  uint8_t key;             // Combo: 일반 키 ('c', KEY_F13 등)
  const uint8_t *media;    // Media: KEY_MEDIA_* 포인터
  const char *text;        // Text: 입력할 문자열
};

extern const Action KEYMAP[KEY_COUNT];
extern const Action ENC_CW;     // 시계 방향
extern const Action ENC_CCW;    // 반시계 방향
extern const Action ENC_PRESS;  // 누르기
