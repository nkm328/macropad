#include "transfer.h"

#include <Arduino.h>
#include <string.h>

namespace {

constexpr uint32_t TIMEOUT_MS = 5000;  // 청크 사이 최대 대기
constexpr uint32_t MAX_BAUD = 2000000;

void setBaud(uint32_t) {
  // RP2040은 USB CDC라 전송 속도가 USB 속도로 고정된다. 앱과 프로토콜(baud 인자)만 맞추고 아무것도 하지 않는다.
  Serial.flush();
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
    // USB CDC라 속도 전환 노이즈가 없다. ESP32처럼 기다리며 수신 버퍼를 비우면
    // 그 사이 앱이 보낸 다음 명령(@ICONSET 등)을 버릴 수 있으므로 하지 않는다.
    setBaud(TRANSFER_BASE_BAUD);
  }
  return ok;
}
