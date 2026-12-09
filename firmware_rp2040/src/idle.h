#pragma once
#include <stdint.h>

// 대기화면: 일정 시간 입력이 없으면 LittleFS의 /idle.gif를 TFT에 반복 재생한다.
// PC 앱 명령:
//   @FILE <크기> <md5>   GIF 업로드 (transfer.h 방식, 성공 "@FILE OK")
//   @CFG idle <초>        대기 시간 (0 = 끔, 최소 60초), NVS 저장
//   @CFG wake <0|1>       대기 중 첫 입력이 동작도 실행할지 (0 = 깨우기만)
//   @IDLE now            즉시 대기화면 (미리보기)
// 보드 -> 앱: "@IDLE 1" / "@IDLE 0" (진입/해제)

void idleBegin();
void idleTick();                       // loop()에서 매번 호출 (타이머, GIF 프레임 진행)
// 입력이 들어오면 호출. true를 돌려주면 그 입력은 깨우기에만 쓰고 동작은 실행하지 않는다.
bool idleNoteInput();
bool idleHandleCommand(const char *line);  // @FILE/@CFG/@IDLE 처리했으면 true
bool idleActive();
