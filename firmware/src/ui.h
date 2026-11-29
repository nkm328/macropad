#pragma once
#include <stdint.h>

void uiBegin();
void uiSetConnected(bool connected);
void uiSetSimMode();  // 상태 표시를 "SIM"으로 고정
void uiSetKeyPressed(uint8_t key, bool pressed);
void uiShowAction(const char *label);
