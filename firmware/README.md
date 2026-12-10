# Firmware

PlatformIO + Arduino 프레임워크 (espressif32 6.12.0, Arduino 코어 2.0.17).

## 빌드 / 업로드

```sh
cd firmware
pio run -e esp32dev          # 빌드 → .pio/build/esp32dev/firmware.bin
pio run -e sim               # Wokwi 시뮬레이션용 (ILI9341, BLE 끔)
```

새 보드에 처음 올릴 때는 `pio run -e esp32dev -t upload`를 쓴다 (필요하면 BOOT 버튼을 누른 채). 그 뒤 업로드는 PC 앱의 **설정 → [펌웨어 업데이트]**로 한다 (USB, BOOT 버튼 불필요, 펌웨어 0.4.0 이상).
보유 보드는 자동 리셋 회로(DTR→GPIO0)가 동작하지 않아 `pio run -t upload`가 실패한다. 펌웨어가 망가졌을 때의 수동 복구 방법은 [트러블슈팅 1](../docs/troubleshooting.md).

## 구조

| 파일 | 역할 |
|---|---|
| `include/config.h` | 핀 배치(키, 엔코더 2개), 디바운스, 펌웨어 버전, BLE 이름 |
| `src/main.cpp` | 입력 → `@EV`/`@UP` 전송, PC 명령 처리, BLE 키보드 |
| `src/input.cpp` | 키 디바운스, 엔코더 2개(PCNT) 읽기 |
| `src/assets.h` | 볼륨 화면, 키 아이콘, 글꼴 (`python tools/gen_tft_assets.py`로 생성, 플래시 약 80KB) |
| `src/icons.cpp` | 이미지로 꾸민 키 칸 51x48 (`@ICONSET`/`@ICON`, LittleFS 캐시) |
| `src/ui.cpp` | TFT 화면 (가로 160x128): 상태 바, 키 6칸, 프로필 점, 부팅/업데이트 진행 화면. 대기화면 중에는 상태만 기억했다가 복귀 시 다시 그림 |
| `src/labels.cpp` | 키 이름, 기본 아이콘 번호, 강조색 (`@LABEL`/`@GLYPH`/`@ACCENT`, NVS 저장) |
| `src/keymap.cpp` | BLE로 보낼 키 (F13~F21). USB 연결 시에는 PC 앱이 동작을 결정 |
| `src/idle.cpp` | 대기화면: LittleFS `/idle.gif` 재생 + 시계, `@FILE`/`@CFG`/`@IDLE` |
| `src/ota.cpp` | USB 펌웨어 업데이트 `@OTA` |
| `src/transfer.cpp` | `@OTA`/`@FILE`/`@ICON` 공통 청크 수신 (READY/ACK, 1KB) |
| `diag/tft_test.cpp` | TFT 진단 (`pio run -e tfttest`, Adafruit ST7735 소프트웨어 SPI) |

TFT 핀과 드라이버 설정은 `platformio.ini`의 `build_flags`에 있다. PC 앱과의 통신 프로토콜은 [docs/app-design.md](../docs/app-design.md) 3절.

## 입력

| 입력 | USB (PC 앱) | BLE (동글 있을 때) |
|---|---|---|
| KEY1~KEY6 | `@EV 0`~`@EV 5` | F13~F18 |
| 왼쪽 엔코더 시계/반시계/누르기 | `@EV 6`/`7`/`8` | F19/F20/F21 |
| 오른쪽 엔코더 시계/반시계/누르기 | `@EV 9`/`10`/`11` (프로필 전환) | 없음 |

## 첫 실행 확인

1. 부팅 시 로고와 진행 바가 잠깐 표시된다. 색이 다르거나 가장자리에 줄이 보이면 `platformio.ini`의 `ST7735_BLACKTAB`을 다른 탭 설정으로 바꾼다.
2. PC 앱이 연결되면 상단 왼쪽에 프로필 이름, 키 칸에 키 이름이 표시된다.
3. 엔코더가 두 번 걸려야 한 번 동작하거나 한 번에 두 번 동작하면 `config.h`의 `ENC_COUNTS_PER_DETENT`를 2 또는 4로 바꾼다. 방향이 반대면 `config.h`의 `ENC_REVERSE` 값을 반대로 바꾼다 (기본 `true`, 실제 보드에서도 시계 방향 = 볼륨 업 확인).
