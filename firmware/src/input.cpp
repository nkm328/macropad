#include "input.h"

#include <Arduino.h>
#include <ESP32Encoder.h>

#include "config.h"

namespace {

struct Button {
  uint8_t pin;
  bool stable;        // 디바운스된 상태 (true = 눌림)
  bool lastRaw;
  uint32_t changedAt;
};

struct Encoder {
  ESP32Encoder pcnt;
  Button button;
  int64_t lastCount = 0;  // 마지막으로 이벤트를 낸 위치
};

Button keys[KEY_COUNT];
Encoder encoders[ENC_COUNT];

void buttonInit(Button &b, uint8_t pin) {
  b.pin = pin;
  pinMode(pin, INPUT_PULLUP);
  b.stable = b.lastRaw = (digitalRead(pin) == LOW);
  b.changedAt = millis();
}

// 상태가 바뀌어 DEBOUNCE_MS 동안 유지되면 true를 반환하고 pressed에 새 상태를 넣는다
bool buttonUpdate(Button &b, bool &pressed) {
  bool raw = (digitalRead(b.pin) == LOW);
  uint32_t now = millis();
  if (raw != b.lastRaw) {
    b.lastRaw = raw;
    b.changedAt = now;
  }
  if (raw != b.stable && now - b.changedAt >= DEBOUNCE_MS) {
    b.stable = raw;
    pressed = raw;
    return true;
  }
  return false;
}

}  // namespace

void inputBegin() {
  for (uint8_t i = 0; i < KEY_COUNT; i++) buttonInit(keys[i], KEY_PINS[i]);

  // CLK/DT 풀업은 KY-040 모듈에 있으므로 내부 풀업은 끔 (GPIO34/35는 내부 풀업이 없기도 함)
  ESP32Encoder::useInternalWeakPullResistors = puType::none;
  for (uint8_t e = 0; e < ENC_COUNT; e++) {
    // KY-040은 SW 풀업이 없는 경우가 많아 내부 풀업 사용 (SW 핀은 내부 풀업 가능한 핀만 사용)
    buttonInit(encoders[e].button, ENC_PINS[e].sw);
    encoders[e].pcnt.attachFullQuad(ENC_PINS[e].a, ENC_PINS[e].b);
    encoders[e].pcnt.setFilter(1023);  // PCNT 글리치 필터 (APB 클럭 기준 최대값)
    encoders[e].pcnt.clearCount();
  }
}

bool inputPoll(InputEvent &ev) {
  bool pressed;
  for (uint8_t i = 0; i < KEY_COUNT; i++) {
    if (buttonUpdate(keys[i], pressed)) {
      ev.type = pressed ? InputType::KeyDown : InputType::KeyUp;
      ev.key = i;
      return true;
    }
  }

  for (uint8_t e = 0; e < ENC_COUNT; e++) {
    Encoder &enc = encoders[e];
    if (buttonUpdate(enc.button, pressed) && pressed) {
      ev.type = InputType::EncoderPress;
      ev.key = e;
      return true;
    }
    // 마지막 위치에서 한 칸만큼 움직였을 때만 이벤트 발생 (걸린 자리에서 흔들리는 신호는 무시)
    int64_t moved = enc.pcnt.getCount() - enc.lastCount;
    if (moved >= ENC_COUNTS_PER_DETENT || moved <= -ENC_COUNTS_PER_DETENT) {
      int8_t d = moved > 0 ? 1 : -1;
      enc.lastCount += d * ENC_COUNTS_PER_DETENT;
      ev.type = InputType::EncoderTurn;
      ev.key = e;
      ev.delta = ENC_REVERSE ? -d : d;
      return true;
    }
  }

  return false;
}
