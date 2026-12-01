#pragma once
#include <stdint.h>

enum class InputType : uint8_t { None, KeyDown, KeyUp, EncoderTurn, EncoderPress };

// 엔코더 번호
constexpr uint8_t ENC_MACRO = 0;    // 왼쪽: 매크로 (기본 볼륨)
constexpr uint8_t ENC_PROFILE = 1;  // 오른쪽: 프로필 전환
constexpr uint8_t ENC_COUNT = 2;

struct InputEvent {
  InputType type = InputType::None;
  uint8_t key = 0;    // KeyDown/KeyUp: 키 0~5, EncoderTurn/EncoderPress: 엔코더 번호
  int8_t delta = 0;   // EncoderTurn: +1(시계 방향) / -1
};

void inputBegin();
// 이벤트가 있으면 true. loop()에서 false가 나올 때까지 반복 호출.
bool inputPoll(InputEvent &ev);
