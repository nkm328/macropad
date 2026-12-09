#pragma once
#include <stdint.h>

// TFT 백라이트 (PCB Q1 AO3401A 하이사이드, GP21 LOW = 켜짐). PWM 약 1kHz.
//   앱 -> "@BL <0~100>"     밝기(%) 설정, 저장됨. 0은 꺼짐이 아니라 최소 밝기(BL_MIN)
//   앱 -> "@BLOFF <1|0>"    잠시 끄기/다시 켜기 (PC 잠금, 화면 꺼짐). 저장 안 함, 재부팅하면 켜짐
constexpr uint8_t BL_PIN = 21;
constexpr uint8_t BL_MIN = 5;  // 최소 밝기 %: 밝기 설정만으로 완전히 꺼져 고장으로 오해하지 않게

void blBegin();                  // 화면 초기화 전에 호출 (부팅 화면이 보이도록 켬)
bool blHandleCommand(const char *line);
void blSetOff(bool off);
