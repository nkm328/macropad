#pragma once

// USB 시리얼 펌웨어 업데이트 (PC 앱 app/device.py와 짝, 전송 방식은 transfer.h).
// 기본 파티션(app0/app1)에서 실행 중이 아닌 쪽에 쓰고, MD5 검증 후 부팅 대상을 바꿔 재부팅한다.
// 실패하면 기존 펌웨어가 그대로 유지된다.

// "@OTA <크기> <md5>" 명령 줄을 받아 업데이트를 수행한다. 성공하면 재부팅하므로 돌아오지 않는다.
void otaHandleCommand(const char *line);
