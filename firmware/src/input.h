#pragma once
#include <stdint.h>

enum class InputType : uint8_t { None, KeyDown, KeyUp, EncoderTurn, EncoderPress };

struct InputEvent {
  InputType type = InputType::None;
  uint8_t key = 0;    // KeyDown/KeyUp: 0~5
  int8_t delta = 0;   // EncoderTurn: +1(시계 방향) / -1
};

void inputBegin();
// 이벤트가 있으면 true. loop()에서 false가 나올 때까지 반복 호출.
bool inputPoll(InputEvent &ev);
