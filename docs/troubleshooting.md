# 트러블슈팅

작업 중 겪은 문제와 해결 방법. 상태: 해결 / 진행 중.

## 1. 펌웨어 업로드가 `Wrong boot mode detected (0x13)`로 실패 — 해결 (USB 업데이트로 우회)

> 현재는 PC 앱의 **설정 → [펌웨어 업데이트]**(USB, 펌웨어 0.4.0 이상)로 버튼 없이 업로드한다. 아래 수동 방법은 펌웨어가 망가졌거나 0.4.0 미만일 때의 복구용이다.

**증상**
- `pio run -t upload` 시 `Connecting.....` 후 `Failed to connect to ESP32: Wrong boot mode detected (0x13)`.
- 업로드 중 BOOT 버튼을 누르고 있어도 실패.
- 업로드 후 `Hard resetting via RTS pin...`이 나와도 새 펌웨어가 실행되지 않음.

**원인**
- 보유 중인 DevKitC 보드의 자동 리셋 회로 중 **DTR → GPIO0 경로가 동작하지 않음**. RTS → EN(리셋)은 정상.
  - esptool `custom_reset_sequence`로 GPIO0 유지 시간을 0.1~2초까지 늘려도 모두 `0x13` → 타이밍 문제가 아니므로 EN 커패시터(10µF)로도 해결되지 않을 가능성이 높다.
- 부팅 로그로 확인: BOOT 버튼 자체는 정상 (`boot:0x3 (DOWNLOAD_BOOT ...) waiting for download`).
- 완성품 PCB에서는 자동 업로드가 정상인 보드/회로를 쓰면 해결된다.

**해결 (수동 다운로드 모드 + 리셋 없이 업로드)**
1. BOOT를 누른 채로 EN을 눌렀다 떼고, BOOT를 뗀다 → 칩이 다운로드 모드로 대기.
2. 빌드 후 esptool로 리셋 없이 직접 쓴다.
   ```sh
   cd firmware
   pio run -e esp32dev
   PY=~/.platformio/penv/Scripts/python.exe
   ESPT=~/.platformio/packages/tool-esptoolpy/esptool.py
   B=.pio/build/esp32dev
   $PY $ESPT --chip esp32 --port COM3 --baud 115200 --before no_reset --after hard_reset \
     write_flash -z --flash_mode dio --flash_freq 40m --flash_size detect \
     0x1000 $B/bootloader.bin 0x8000 $B/partitions.bin \
     0xe000 ~/.platformio/packages/framework-arduinoespressif32/tools/partitions/boot_app0.bin \
     0x10000 $B/firmware.bin
   ```
3. 업로드 후 USB를 뽑았다 다시 꽂아 실행 (EN만 누르는 것보다 확실).

**주의**
- COM 포트를 다른 프로그램(PC 앱, 시리얼 모니터, 로그 스크립트)이 잡고 있으면 `PermissionError(13)` / `port is busy`. 먼저 종료한다.
- 수동 업로드 직후 리셋이 제대로 되지 않은 상태에서 포트를 열었을 때 `@HELLO`가 초당 200KB 속도로 끝없이 반복 수신된 적이 있다(115200bps로는 불가능한 속도 → USB-UART 칩/드라이버 상태 이상으로 추정). USB를 뽑았다 꽂으면 정상화된다. 앱은 HELLO를 2초에 한 번만 처리하도록 방어한다.
- `platformio.ini`를 수정하면 PlatformIO가 다른 환경의 빌드 결과를 지울 수 있다. 업로드 전에 해당 환경을 다시 빌드한다.

## 2. Wokwi 시뮬레이션 제약 — 참고

- Wokwi에는 ST7735 부품이 없어 `sim` 환경은 ILI9341(240x320)로 대체. 화면이 왼쪽 위 160x128 영역에만 그려진다.
- ESP32 블루투스는 시뮬레이션되지 않아 `sim` 환경은 BLE를 시작하지 않는다.
- 커스텀 파티션 등에서도 동작하도록 `sim/merge_firmware.py`가 `firmware.merged.bin`(부트로더+파티션+앱)을 만든다. wokwi.com에서 F1 → "Upload Firmware and Start Simulation…"으로 업로드.
- Wokwi KY-040 기준 시계 방향이 카운트 감소라 `ENC_REVERSE = true`. 실제 보드에서도 시계 방향 = F19(볼륨 업)로 동작 확인.

## 3. TFT 흰 화면 — 해결 (배선 순서 오류)

**증상**: 전원을 넣으면 백라이트만 켜지고 화면 전체가 흰색. 부팅 시 색 띠도 나오지 않음.

**확인한 것**
| 시도 | 결과 |
|---|---|
| TFT_eSPI (하드웨어 SPI 27MHz) | 흰 화면 |
| SPI 10MHz로 낮춤 | 흰 화면 |
| Adafruit ST7735 + 소프트웨어 SPI (`pio run -e tfttest`, `diag/tft_test.cpp`) | 흰 화면 (시리얼상 `initR done`, `fill RED`… 정상 진행) |
| VCC를 3V3으로 옮김 (J1 열린 상태) | 흰 화면 |
| 핀헤더 납땜, GND 공통, 배선 | 사용자 확인 완료 |

**전압 측정 (ESP32 GND 기준, VCC=5V, J1 열림)**
| 위치 | 값 |
|---|---|
| ESP32 3V3 | 3.1V |
| TFT VCC | 4.5V |
| TFT LED | 3.1V |
| TFT GND | 0V |
| J1 패드 | 한쪽 3.3V, 다른 쪽 0V (레귤레이터 출력 3.3V 확인) |

**원인**: 신호선 중 하나가 TFT 핀헤더 순서와 다르게 꽂혀 있었다. 눈으로 확인했을 때는 맞아 보였지만 통전 테스트에서 발견.

**해결**: 핀 순서를 바로잡은 뒤 정상 표시 (TFT_eSPI, SPI 10MHz).

**교훈 / 점검 순서**
1. 흰 화면 = 백라이트만 켜지고 컨트롤러가 명령을 못 받는 상태. 라이브러리/속도보다 배선을 먼저 의심한다.
2. 전압 확인 (ESP32 GND 기준): TFT VCC 약 4.5~5V, LED 약 3.1V, 레귤레이터 출력(J1 한쪽 패드) 약 3.3V.
3. USB를 뽑고 통전(저항) 모드로 ESP32 18/23/5/16/17 ↔ TFT SCK/SDA/CS/A0/RESET 핀헤더 납땜부를 하나씩 확인. 옆 핀끼리는 O.L이어야 한다.
4. TFT 핀 순서는 뒷면 실크(VCC, GND, CS, RESET, A0, SDA, SCK, LED)를 직접 보고 맞춘다.
