#pragma once
#include <stddef.h>
#include <stdint.h>

// PC 앱과의 청크 전송 공통 처리 (펌웨어 업데이트 @OTA, 대기화면 파일 @FILE).
//   앱  -> "<prefix> <크기> <md5>\n"
//   보드 -> "<prefix> READY" 후, 앱이 최대 TRANSFER_CHUNK 바이트씩 보낼 때마다 "<prefix> ACK <누적 바이트>"
//   완료 -> 호출한 쪽이 "<prefix> OK" 또는 "<prefix> ERR <이유>"를 보낸다.
constexpr size_t TRANSFER_CHUNK = 1024;

// 명령 줄에서 크기와 md5(32자 hex)를 읽는다.
bool transferParse(const char *line, const char *prefix, size_t &size, char md5[33]);

// READY를 보내고 size 바이트를 받아 청크마다 sink를 호출한다. sink가 false를 돌려주면 중단.
// progress(퍼센트)는 5% 단위로 호출된다. 실패 시 "<prefix> ERR ..."를 보내고 false.
using TransferSink = bool (*)(const uint8_t *data, size_t len);
using TransferProgress = void (*)(int percent);
bool transferReceive(const char *prefix, size_t size, TransferSink sink, TransferProgress progress);
