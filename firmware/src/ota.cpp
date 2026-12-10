#include "ota.h"

#include <Arduino.h>
#include <Update.h>

#include "idle.h"
#include "transfer.h"
#include "ui.h"

namespace {

bool sink(const uint8_t *data, size_t len) { return Update.write(const_cast<uint8_t *>(data), len) == len; }

void progress(int pct) { uiShowProgress("Updating...", pct); }

}  // namespace

void otaHandleCommand(const char *line) {
  TransferRequest req;
  if (!transferParse(line, "@OTA", req)) {
    Serial.println("@OTA ERR bad command");
    return;
  }
  if (!Update.begin(req.size, U_FLASH)) {
    Serial.printf("@OTA ERR begin %s\n", Update.errorString());
    return;
  }
  Update.setMD5(req.md5);
  idleNoteInput();  // 대기화면 중이면 끝내고 진행률을 보여 준다 (실패해도 키 화면으로 돌아가게)
  uiShowProgress("Updating...", 0);
  if (!transferReceive("@OTA", req, sink, progress)) {
    Update.abort();
    uiEndProgress();
    uiNotice("OTA fail");
    return;
  }
  if (!Update.end(true)) {  // MD5 검증 포함
    Serial.printf("@OTA ERR %s\n", Update.errorString());
    uiEndProgress();
    uiNotice("OTA fail");
    return;
  }
  Serial.println("@OTA OK");
  uiShowProgress("Rebooting...", 100, "Done");
  Serial.flush();
  delay(350);
  ESP.restart();
}
