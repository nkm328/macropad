#include "ota.h"

#include <Arduino.h>
#include <Update.h>

#include "transfer.h"
#include "ui.h"

namespace {

bool sink(const uint8_t *data, size_t len) { return Update.write(const_cast<uint8_t *>(data), len) == len; }

void progress(int pct) {
  char msg[16];
  snprintf(msg, sizeof(msg), "Update %d%%", pct);
  uiShowAction(msg);
}

}  // namespace

void otaHandleCommand(const char *line) {
  size_t size;
  char md5[33];
  if (!transferParse(line, "@OTA", size, md5)) {
    Serial.println("@OTA ERR bad command");
    return;
  }
  if (!Update.begin(size, U_FLASH)) {
    Serial.printf("@OTA ERR begin %s\n", Update.errorString());
    return;
  }
  Update.setMD5(md5);
  uiSuspend(false);  // 대기화면 중이면 복귀해서 진행률을 보여 준다
  if (!transferReceive("@OTA", size, sink, progress)) {
    Update.abort();
    uiShowAction("OTA fail");
    return;
  }
  if (!Update.end(true)) {  // MD5 검증 포함
    Serial.printf("@OTA ERR %s\n", Update.errorString());
    uiShowAction("OTA fail");
    return;
  }
  Serial.println("@OTA OK");
  uiShowAction("Rebooting");
  Serial.flush();
  delay(300);
  ESP.restart();
}
