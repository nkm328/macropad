#include "input.h"

#include <Arduino.h>

#include "config.h"

// RP2040: 엔코더는 A/B 핀 변화 인터럽트 + 쿼드러처 상태표로 센다 (ESP32의 PCNT 대신).
// PCB의 10k 풀업 + 10nF가 채터링을 걸러 준다.

namespace {

struct Button {
  uint8_t pin;
  bool stable;        // 디바운스된 상태 (true = 눌림)
  bool lastRaw;
  uint32_t changedAt;
};

struct Encoder {
  uint8_t a, b;
  volatile int32_t count;
  volatile uint8_t state;  // 마지막 (A<<1 | B)
  Button button;
  int32_t lastDetent;
};

Button keys[KEY_COUNT];
Encoder encoders[ENC_COUNT];

// 이전 상태(2비트) << 2 | 현재 상태(2비트) -> 증감. 잘못된 전이(건너뜀)는 0
constexpr int8_t QDEC[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};

void encoderStep(Encoder &e) {
  uint8_t s = (digitalRead(e.a) << 1) | digitalRead(e.b);
  e.count += QDEC[(e.state << 2) | s];
  e.state = s;
}

template <uint8_t N>
void encoderIsr() {
  encoderStep(encoders[N]);
}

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

int32_t readCount(Encoder &e) {
  noInterrupts();
  int32_t c = e.count;
  interrupts();
  return c;
}

}  // namespace

void inputBegin() {
  for (uint8_t i = 0; i < KEY_COUNT; i++) buttonInit(keys[i], KEY_PINS[i]);

  static void (*const isrs[ENC_COUNT])() = {encoderIsr<0>, encoderIsr<1>};
  for (uint8_t n = 0; n < ENC_COUNT; n++) {
    Encoder &e = encoders[n];
    e.a = ENC_PINS[n].a;
    e.b = ENC_PINS[n].b;
    pinMode(e.a, INPUT);  // 외부 10k 풀업
    pinMode(e.b, INPUT);
    buttonInit(e.button, ENC_PINS[n].sw);
    e.state = (digitalRead(e.a) << 1) | digitalRead(e.b);
    e.count = 0;
    e.lastDetent = 0;
    attachInterrupt(digitalPinToInterrupt(e.a), isrs[n], CHANGE);
    attachInterrupt(digitalPinToInterrupt(e.b), isrs[n], CHANGE);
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

  for (uint8_t n = 0; n < ENC_COUNT; n++) {
    Encoder &enc = encoders[n];
    if (buttonUpdate(enc.button, pressed) && pressed) {
      ev.type = InputType::EncoderPress;
      ev.key = n;
      return true;
    }
    // 디텐트 단위로 한 칸씩 이벤트 발생 (반 칸 걸친 상태는 무시)
    int32_t detent = readCount(enc) / ENC_COUNTS_PER_DETENT;
    if (detent != enc.lastDetent) {
      int8_t d = detent > enc.lastDetent ? 1 : -1;
      enc.lastDetent += d;
      ev.type = InputType::EncoderTurn;
      ev.key = n;
      ev.delta = ENC_REVERSE ? -d : d;
      return true;
    }
  }

  return false;
}
