#include "transfer.h"

#include <Arduino.h>
#include <string.h>

namespace {
constexpr uint32_t TIMEOUT_MS = 5000;  // 청크 사이 최대 대기
}

bool transferParse(const char *line, const char *prefix, size_t &size, char md5[33]) {
  size_t plen = strlen(prefix);
  if (strncmp(line, prefix, plen) != 0) return false;
  unsigned long parsed = 0;
  md5[0] = '\0';
  if (sscanf(line + plen, " %lu %32s", &parsed, md5) != 2) return false;
  if (parsed == 0 || strlen(md5) != 32) return false;
  size = parsed;
  return true;
}

bool transferReceive(const char *prefix, size_t size, TransferSink sink, TransferProgress progress) {
  Serial.printf("%s READY\n", prefix);
  static uint8_t buf[TRANSFER_CHUNK];
  size_t received = 0;
  int lastPct = -5;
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
        return false;
      } else {
        delay(1);
      }
    }
    if (!sink(buf, got)) {
      Serial.printf("%s ERR write failed\n", prefix);
      return false;
    }
    received += got;
    Serial.printf("%s ACK %u\n", prefix, (unsigned)received);
    int pct = (int)(received * 100 / size);
    if (progress && pct >= lastPct + 5) {
      lastPct = pct;
      progress(pct);
    }
  }
  return true;
}
