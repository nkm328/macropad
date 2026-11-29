#pragma once
#include <stdint.h>

// 핀 배치: docs/hardware.md 참고 (TFT 핀은 platformio.ini build_flags에서 지정)

constexpr uint8_t KEY_COUNT = 6;
constexpr uint8_t KEY_PINS[KEY_COUNT] = {32, 25, 26, 27, 14, 13};

constexpr uint8_t ENC_PIN_A = 21;   // KY-040 CLK
constexpr uint8_t ENC_PIN_B = 22;   // KY-040 DT
constexpr uint8_t ENC_PIN_SW = 19;  // KY-040 SW

// KY-040(EC11)은 1디텐트당 4카운트(풀 쿼드러처)
constexpr int ENC_COUNTS_PER_DETENT = 4;
// 회전 방향 반전. Wokwi KY-040에서 시계 방향 = 카운트 감소로 확인되어 true.
// 실제 보드에서 방향이 반대면 false로 변경
constexpr bool ENC_REVERSE = true;

constexpr uint32_t DEBOUNCE_MS = 20;

#define BLE_DEVICE_NAME "Macropad"
#define BLE_MANUFACTURER "nkm328"
