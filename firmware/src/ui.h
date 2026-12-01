#pragma once
#include <stdint.h>

void uiBegin();
void uiRedraw();                       // 저장된 상태로 화면 전체를 다시 그린다
void uiSuspend(bool on);               // true: 대기화면 동안 일반 화면 갱신 중지, false: 복귀 후 다시 그림
void uiSetConnected(bool connected);
void uiSetProfile(const char *name);   // 상단 왼쪽에 프로필 이름 표시
void uiSetSimMode();                   // 상태 표시를 "SIM"으로 고정
void uiSetKeyPressed(uint8_t key, bool pressed);
void uiShowAction(const char *label);

// 대기화면 GIF 출력용 (대기 중에도 동작)
void uiDrawLine(int16_t x, int16_t y, int16_t w, const uint16_t *pixels);  // RGB565 빅엔디안
void uiFill(uint16_t color);
