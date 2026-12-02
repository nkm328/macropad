#pragma once
#include <stddef.h>
#include <stdint.h>

// PC 앱과의 청크 전송 공통 처리 (펌웨어 업데이트 @OTA, 대기화면 파일 @FILE).
//   앱  -> "<prefix> <크기> <md5> [baud]\n"
//   보드 -> "<prefix> READY" (115200bps) 후 baud가 있으면 그 속도로 전환
//   앱이 최대 TRANSFER_CHUNK 바이트씩 보낼 때마다 보드 -> "<prefix> ACK <누적 바이트>"
//   마지막 ACK 후 보드는 115200bps로 돌아오고, 호출한 쪽이 "<prefix> OK" 또는 "<prefix> ERR"을 보낸다.
//   전송 중 실패하면 현재 속도로 "<prefix> ERR ..."을 보내고 115200bps로 돌아온다.
constexpr size_t TRANSFER_CHUNK = 1024;
constexpr uint32_t TRANSFER_BASE_BAUD = 115200;

struct TransferRequest {
  size_t size = 0;
  char md5[33] = {0};
  uint32_t baud = 0;  // 0 = 속도 변경 없음
};

// 명령 줄에서 크기, md5(32자 hex), 선택적 baud를 읽는다.
bool transferParse(const char *line, const char *prefix, TransferRequest &req);

// READY를 보내고 size 바이트를 받아 청크마다 sink를 호출한다. sink가 false를 돌려주면 중단.
// progress(퍼센트)는 5% 단위로 호출된다. 실패 시 "<prefix> ERR ..."를 보내고 false.
// 성공/실패 모두 반환 시점에는 115200bps로 돌아와 있다.
using TransferSink = bool (*)(const uint8_t *data, size_t len);
using TransferProgress = void (*)(int percent);
bool transferReceive(const char *prefix, const TransferRequest &req, TransferSink sink,
                     TransferProgress progress);
