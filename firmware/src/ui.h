#pragma once
#include <stdint.h>

void uiBegin();
void uiRedraw();                       // 저장된 상태로 화면 전체를 다시 그린다
void uiTick();                         // 시계, 키 눌림 잔상, 패널 효과 (loop에서 호출)
void uiSuspend(bool on);               // true: 대기화면 동안 일반 화면 갱신 중지, false: 복귀 후 다시 그림
void uiSetConnected(bool connected);
void uiSetProfile(const char *name);   // 상단 왼쪽에 프로필 이름 표시
void uiSetProfilePage(uint8_t active, uint8_t total);  // 하단 프로필 페이지 도트 표시
void uiSetAccent(uint16_t color);      // 프로필 강조색 (RGB565)
void uiSetTime(uint8_t hour, uint8_t minute, uint8_t second, uint16_t year = 0, uint8_t month = 0, uint8_t day = 0,
               uint8_t wday = 0);  // PC 시계 동기화 (HH:MM 표시)
void uiSetSimMode();                   // 상태 표시를 "SIM"으로 고정
void uiSetKeyPressed(uint8_t key, bool pressed);
void uiShowEncoder(uint8_t input, int8_t dir);  // 왼쪽 엔코더 조작 표시 (입력 번호 6~8, 방향 +1/-1/0)
void uiSetVolume(uint8_t pct, bool muted, uint8_t mask);  // PC 볼륨. mask 비트 0/1/2 = 시계/반시계/누르기가 볼륨 동작
void uiSetVolumeStyle(uint8_t style, bool preview);  // 0 = 막대, 1 = 다이얼. preview면 잠깐 보여 준다
void uiProfileTurn(int8_t dir);        // 오른쪽 엔코더 방향 (이어서 오는 uiSetProfilePage의 전환 방향)
void uiNotice(const char *text);       // 잠깐 뜨는 알림 글자
void uiRedrawKey(uint8_t key);         // 라벨/아이콘이 바뀐 키 칸을 다시 그린다

// 전체 화면 제품 아이콘 + 로딩 바 (부팅 / OTA 펌웨어 업데이트용)
void uiShowProgress(const char *title, int pct, const char *sub = nullptr);
void uiEndProgress();

// 대기화면: uiSuspend(true) 뒤에 uiDrawLine으로 한 프레임을 그리고 uiIdleFrameDone을 부른다.
// 시계는 이미지 위에 겹쳐 보낸다.
void uiIdleImage(bool on);                  // 뒤에 이미지가 있는지 (uiSuspend(true) 전에)
void uiIdleClock(bool on, uint8_t pos);     // 시계 표시, 위치 0 = 위 / 1 = 가운데 / 2 = 아래
bool uiIdleCanClock();                      // 시계를 보여 줄 수 있는지 (켜져 있고 시간을 받았음)
void uiIdleFrameDone();                     // 그린 줄을 TFT로 보내기 시작
bool uiIdleTick();                          // 대기 중 loop에서 호출. 아직 보내는 중이면 true
void uiDrawLine(int16_t x, int16_t y, int16_t w, const uint16_t *pixels);  // RGB565 빅엔디안
