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

// 한 번 걸릴 때(디텐트) 나오는 카운트. 엔코더 종류에 따라 2 또는 4다.
// 보유 모듈은 두 번 걸려야 4카운트 -> 2. 한 번 걸릴 때 두 번 동작하면 4로 바꾼다.
#ifdef MACROPAD_SIM
constexpr int ENC_COUNTS_PER_DETENT = 4;  // Wokwi KY-040
#else
constexpr int ENC_COUNTS_PER_DETENT = 2;
#endif
// 회전 방향 반전. Wokwi KY-040에서 시계 방향 = 카운트 감소로 확인되어 true.
// 실제 보드에서 방향이 반대면 false로 변경
constexpr bool ENC_REVERSE = true;

constexpr uint32_t DEBOUNCE_MS = 20;

#define FW_VERSION "0.13.1"

#define BLE_DEVICE_NAME "Macropad"
#define BLE_MANUFACTURER "nkm328"
