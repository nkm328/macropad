#pragma once
#include <stdint.h>

// 핀 배치: RP2040 PCB (docs/rp2040-plan.md 2절, hardware/pcb_rp2040/schematic.py). TFT 핀은 platformio.ini

constexpr uint8_t KEY_COUNT = 6;
constexpr uint8_t KEY_PINS[KEY_COUNT] = {0, 1, 2, 3, 4, 5};  // GP0~GP5, 내부 풀업, 누르면 GND

// EC11 엔코더 2개: [0] 왼쪽 = 매크로(기본 볼륨), [1] 오른쪽 = 프로필 전환
// a/b는 PCB에 10k 풀업 + 10nF (외부), sw는 내부 풀업
struct EncoderPins {
  uint8_t a, b, sw;
};
constexpr EncoderPins ENC_PINS[2] = {
    {6, 7, 8},
    {9, 10, 11},
};

// EC11은 1디텐트당 4카운트(풀 쿼드러처)
constexpr int ENC_COUNTS_PER_DETENT = 4;
// 회전 방향 반전. PCB 실물에서 시계 방향이 반대로 나오면 바꾼다 (A/B 배선 순서에 따라 다름)
constexpr bool ENC_REVERSE = false;

constexpr uint32_t DEBOUNCE_MS = 20;

#define FW_VERSION "0.9.0"

#define FW_PLATFORM "rp2040"  // @HELLO에 함께 보내 PC 앱이 보드 종류를 구분
