#pragma once
#include <stdint.h>

// 핀 배치: docs/hardware.md 참고 (TFT 핀은 platformio.ini build_flags에서 지정)

constexpr uint8_t KEY_COUNT = 6;
constexpr uint8_t KEY_PINS[KEY_COUNT] = {32, 25, 26, 27, 14, 13};

// KY-040 엔코더 2개: [0] 왼쪽 = 매크로(기본 볼륨), [1] 오른쪽 = 프로필 전환
// a = CLK, b = DT, sw = SW. GPIO34/35는 입력 전용·내부 풀업 없음 → CLK/DT(모듈에 풀업 있음)에만 사용
struct EncoderPins {
  uint8_t a, b, sw;
};
constexpr EncoderPins ENC_PINS[2] = {
    {21, 22, 19},
    {34, 35, 33},
};

// KY-040(EC11)은 1디텐트당 4카운트(풀 쿼드러처)
constexpr int ENC_COUNTS_PER_DETENT = 4;
// 회전 방향 반전. Wokwi KY-040에서 시계 방향 = 카운트 감소로 확인되어 true.
// 실제 보드에서 방향이 반대면 false로 변경
constexpr bool ENC_REVERSE = true;

constexpr uint32_t DEBOUNCE_MS = 20;

#define FW_VERSION "0.5.1"

#define BLE_DEVICE_NAME "Macropad"
#define BLE_MANUFACTURER "nkm328"
