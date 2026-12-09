#pragma once
#include <stdint.h>

// TFT 키 칸 사용자 지정 아이콘 (PC 앱이 51x48 RGB565 빅엔디안으로 그려 보낸다).
// 받은 아이콘은 LittleFS /ic/<해시16자>.bin 으로 캐시하고, 키별 해시는 NVS에 저장한다.
//
//   앱  -> "@ICONSET <키> <해시|->"   보드: 캐시에 있으면 적용 후 "@ICONSET OK <키>",
//                                      없으면 "@ICONSET NEED <키> <해시>", "-"는 아이콘 해제
//   앱  -> "@ICON <키> <해시> <크기> <md5> [baud]"  이어서 transfer.h 방식으로 데이터 전송
//   보드 -> "@ICON OK" / "@ICON ERR ..."
constexpr int16_t ICON_W = 51, ICON_H = 48;
constexpr uint32_t ICON_BYTES = ICON_W * ICON_H * 2;

void iconsBegin();                     // LittleFS 마운트 후 호출 (idleBegin 다음)
const uint16_t *iconGet(uint8_t key);  // 없으면 nullptr
bool iconsHandleCommand(const char *line);
void iconsTrimUnused();  // 대기화면 업로드 공간이 모자랄 때 안 쓰는 아이콘 캐시 정리
