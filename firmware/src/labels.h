#pragma once
#include <stdint.h>

// 화면에 표시할 키 이름. PC 브리지가 "@LABEL <번호> <이름>"으로 보내면 갱신되고 NVS에 저장된다.
// 번호: 0~5 = KEY1~KEY6, 6 = 엔코더 시계 방향, 7 = 반시계 방향, 8 = 누르기
constexpr uint8_t LABEL_COUNT = 9;
constexpr uint8_t LABEL_ENC_CW = 6;
constexpr uint8_t LABEL_ENC_CCW = 7;
constexpr uint8_t LABEL_ENC_PRESS = 8;
constexpr uint8_t LABEL_MAX_LEN = 7;  // 키 칸 폭(폰트 2 기준) 안에 들어가는 길이

void labelsBegin();
const char *labelGet(uint8_t i);
// 키의 기본 아이콘 번호 (assets.h GLYPH_A 순서). 255 = 없음
constexpr uint8_t GLYPH_NONE = 255;
uint8_t keyGlyphGet(uint8_t key);
bool keyGlyphSet(uint8_t key, uint8_t id);  // 바뀌었으면 true
uint16_t accentGet();                       // 저장된 강조색 (RGB565)
void accentSet(uint16_t color);
// 바뀌었으면 true (NVS에는 labelsTick이 잠시 뒤 저장)
bool labelSet(uint8_t i, const char *text);
void labelsTick();  // loop에서 호출
