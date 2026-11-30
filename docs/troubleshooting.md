# 트러블슈팅

작업 중 겪은 문제와 해결 방법. 상태: 해결 / 진행 중.

## 1. 펌웨어 업로드가 `Wrong boot mode detected (0x13)`로 실패 — 해결 (우회)

**증상**
- `pio run -t upload` 시 `Connecting.....` 후 `Failed to connect to ESP32: Wrong boot mode detected (0x13)`.
- 업로드 중 BOOT 버튼을 누르고 있어도 실패.
- 업로드 후 `Hard resetting via RTS pin...`이 나와도 새 펌웨어가 실행되지 않음.

**원인**
- 보유 중인 DevKitC 보드의 자동 리셋 회로(DTR/RTS → EN/GPIO0)가 PC 신호에 반응하지 않음.
- 부팅 로그로 확인: BOOT 버튼 자체는 정상 (`boot:0x3 (DOWNLOAD_BOOT ...) waiting for download`).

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
3. 업로드 후 EN을 한 번 눌러 실행.

**주의**
- COM 포트를 다른 프로그램(시리얼 브리지, 시리얼 모니터, 로그 스크립트)이 잡고 있으면 `PermissionError(13)` / `port is busy`. 먼저 종료한다.
- `platformio.ini`를 수정하면 PlatformIO가 다른 환경의 빌드 결과를 지울 수 있다. 업로드 전에 해당 환경을 다시 빌드한다.

## 2. PC에 블루투스가 없음 — 해결 (USB 시리얼 경로)

**증상**: 메인보드에 블루투스가 없어 BLE 키보드로 페어링 불가 (장치 관리자에 Bluetooth 장치 없음).

**해결**
- 펌웨어: BLE 미연결 시 USB 시리얼로 `@KEY f13` 형식의 줄을 보낸다 (`firmware/src/serial_link.cpp`). BLE 연결 시에는 BLE만 사용해 중복 입력 없음.
- PC: `pc/serial_bridge.py`가 COM 포트에서 줄을 읽어 Windows 키 입력(SendInput)으로 바꾼다. 이후 AutoHotkey가 처리.
- 포트를 열 때 DTR/RTS를 내려 보드 리셋을 막는다.
- 추후 USB 블루투스 동글(BLE 지원) 구매 시 BLE 경로 테스트 예정.

## 3. Git Bash에서 AutoHotkey 실행 시 "Script file not found" 오류 창 — 해결

**증상**: `AutoHotkey64.exe /ErrorStdOut /Validate ...` 실행 시 `C:/Program Files/Git/ErrorStdOut` 파일을 찾을 수 없다는 오류 창.

**원인**: Git Bash(MSYS)가 `/`로 시작하는 인자를 Windows 경로로 자동 변환.

**해결**: PowerShell에서 실행. AutoHotkey64.exe는 GUI 프로그램이라 종료 코드를 받으려면 `Start-Process -Wait -PassThru`를 쓴다.
```powershell
$p = Start-Process "C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe" `
  -ArgumentList '/ErrorStdOut=UTF-8','/Validate','"D:\Projects\macropad\pc\macropad.ahk"' `
  -Wait -PassThru -NoNewWindow -RedirectStandardError "$env:TEMP\ahk_err.txt"
$p.ExitCode   # 0 = 문법 오류 없음
```

참고: AutoHotkey v2에서 `log`는 내장 함수라 변수 이름으로 쓰면 `This Func cannot be used as an output variable` 오류.

## 4. ESP32 BLE Keyboard 0.3.3 설치 실패 — 해결

**증상**: `UnknownPackageError: Could not find the package with 't-vk/ESP32 BLE Keyboard @ ^0.3.3'`.

**원인**: PlatformIO 레지스트리 최신은 0.3.2, GitHub에도 0.3.3 태그 없음.

**해결**: `t-vk/ESP32 BLE Keyboard@0.3.2`로 고정.

## 5. Wokwi 시뮬레이션 제약 — 참고

- Wokwi에는 ST7735 부품이 없어 `sim` 환경은 ILI9341(240x320)로 대체. 화면이 왼쪽 위 160x128 영역에만 그려진다.
- ESP32 블루투스는 시뮬레이션되지 않아 `sim` 환경은 BLE를 시작하지 않는다.
- 커스텀 파티션 등에서도 동작하도록 `sim/merge_firmware.py`가 `firmware.merged.bin`(부트로더+파티션+앱)을 만든다. wokwi.com에서 F1 → "Upload Firmware and Start Simulation…"으로 업로드.
- Wokwi KY-040 기준 시계 방향이 카운트 감소라 `ENC_REVERSE = true`. 실제 보드에서도 시계 방향 = F19(볼륨 업)로 동작 확인.

## 6. TFT 흰 화면 — 진행 중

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

**판단**: 전원과 펌웨어는 정상. 남은 원인은 신호선이 TFT 보드 안쪽까지 전달되는지, 또는 모듈 불량(필름 케이블/컨트롤러).

**다음 단계**
1. USB를 뽑고 테스터 통전 모드로 ESP32 18/23/5/16/17 ↔ TFT SCK/SDA/CS/A0/RESET 핀헤더 납땜부 확인.
2. 모두 통전되면 모듈 불량으로 보고 교체.
