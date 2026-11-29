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

Button keys[KEY_COUNT];
Button encButton;
ESP32Encoder encoder;
int64_t lastDetent = 0;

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
  buttonInit(encButton, ENC_PIN_SW);  // KY-040은 SW 풀업이 없는 경우가 많아 내부 풀업 사용

  // CLK/DT 풀업은 KY-040 모듈에 있으므로 내부 풀업은 끔
  ESP32Encoder::useInternalWeakPullResistors = puType::none;
  encoder.attachFullQuad(ENC_PIN_A, ENC_PIN_B);
  encoder.setFilter(1023);  // PCNT 글리치 필터 (APB 클럭 기준 최대값)
  encoder.clearCount();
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

  if (buttonUpdate(encButton, pressed) && pressed) {
    ev.type = InputType::EncoderPress;
    return true;
  }

  // 디텐트 단위로 한 칸씩 이벤트 발생 (반 칸 걸친 상태는 무시)
  int64_t count = encoder.getCount();
  int64_t detent = count / ENC_COUNTS_PER_DETENT;
  if (detent != lastDetent) {
    int8_t d = detent > lastDetent ? 1 : -1;
    lastDetent += d;
    ev.type = InputType::EncoderTurn;
    ev.delta = ENC_REVERSE ? -d : d;
    return true;
  }

  return false;
}
