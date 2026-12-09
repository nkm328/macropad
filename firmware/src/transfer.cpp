#include "transfer.h"

#include <Arduino.h>
#include <string.h>

namespace {

constexpr uint32_t TIMEOUT_MS = 5000;  // 청크 사이 최대 대기
constexpr uint32_t MAX_BAUD = 2000000;

void setBaud(uint32_t baud) {
  Serial.flush();  // 보내던 응답을 다 보낸 뒤 전환
  Serial.updateBaudRate(baud);
}

}  // namespace

bool transferParse(const char *line, const char *prefix, TransferRequest &req) {
  size_t plen = strlen(prefix);
  if (strncmp(line, prefix, plen) != 0) return false;
  unsigned long size = 0, baud = 0;
  req.md5[0] = '\0';
  int n = sscanf(line + plen, " %lu %32s %lu", &size, req.md5, &baud);
  if (n < 2 || size == 0 || strlen(req.md5) != 32) return false;
  req.size = size;
  req.baud = (n == 3 && baud >= TRANSFER_BASE_BAUD && baud <= MAX_BAUD) ? baud : 0;
  return true;
}

bool transferReceive(const char *prefix, const TransferRequest &req, TransferSink sink,
                     TransferProgress progress) {
  Serial.printf("%s READY\n", prefix);
  if (req.baud) setBaud(req.baud);

  static uint8_t buf[TRANSFER_CHUNK];
  const size_t size = req.size;
  size_t received = 0;
  int lastPct = -5;
  bool ok = true;
  while (received < size) {
    size_t want = min(TRANSFER_CHUNK, size - received);
    size_t got = 0;
    uint32_t last = millis();
    while (got < want) {
      int n = Serial.available();
      if (n > 0) {
        got += Serial.readBytes(buf + got, min((size_t)n, want - got));
        last = millis();
      } else if (millis() - last > TIMEOUT_MS) {
        Serial.printf("%s ERR timeout\n", prefix);
        ok = false;
        break;
      } else {
        delay(1);
      }
    }
    if (!ok) break;
    if (!sink(buf, got)) {
      Serial.printf("%s ERR write failed\n", prefix);
      ok = false;
      break;
    }
    received += got;
    Serial.printf("%s ACK %u\n", prefix, (unsigned)received);
    int pct = (int)(received * 100 / size);
    if (progress && pct >= lastPct + 5) {
      lastPct = pct;
      progress(pct);
    }
  }
  if (req.baud) {
    setBaud(TRANSFER_BASE_BAUD);
    delay(60);  // PC USB-UART 드라이버가 기본 속도(115200)로 복귀할 여유
    while (Serial.available()) Serial.read();  // 속도 전환 중 깨진 바이트 버림
    Serial.print('\n');  // PC 수신 버퍼에 남은 전환 노이즈를 줄바꿈으로 분리
  }
  return ok;
}
