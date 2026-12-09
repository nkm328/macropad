#include "ota.h"

#include <Arduino.h>
#include <Updater.h>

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
  if (!Update.begin(req.size)) {  // LittleFS에 임시 이미지 공간이 있어야 한다
    Serial.printf("@OTA ERR begin %d\n", Update.getError());
    return;
  }
  Update.setMD5(req.md5);
  uiSuspend(false);  // 대기화면 중이면 복귀해서 진행률을 보여 준다
  uiShowProgress("Updating...", 0);
  if (!transferReceive("@OTA", req, sink, progress)) {
    Update.end(false);
    uiEndProgress();
    uiShowAction("OTA fail");
    return;
  }
  if (!Update.end(true)) {  // MD5 검증 포함
    Serial.printf("@OTA ERR %d\n", Update.getError());
    uiEndProgress();
    uiShowAction("OTA fail");
    return;
  }
  Serial.println("@OTA OK");
  uiShowProgress("Rebooting...", 100, "Done");
  Serial.flush();
  delay(350);
  rp2040.reboot();  // 부트로더가 LittleFS의 새 이미지를 적용한다
}
