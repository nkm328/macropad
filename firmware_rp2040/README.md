# Macropad 펌웨어 - RP2040 PCB용

`hardware/pcb_rp2040` PCB용 펌웨어. ESP32 시제품 펌웨어(`firmware/`, 0.8.0)를 옮긴 것이며 `firmware/`는 그대로 둔다.

상태 (2026-12-05): **빌드만 확인** (RAM 60KB / 256KB, 프로그램 120KB). PCB 주문 전이라 실기 테스트 안 함.
Raspberry Pi Pico 개발보드가 있으면 빵판 부품(TFT, 엔코더, 스위치)을 아래 핀에 연결해 먼저 확인할 수 있다.

Pico 등 2MB 플래시 보드로 시험할 때는 `-e pico`로 빌드한다 (프로그램 512KB + 저장 공간 1.5MB, 코드와 핀은 같음).

```sh
cd firmware_rp2040
pio run -e pico                # Pico(2MB)용 -> .pio/build/pico/firmware.uf2
pio run -e rp2040              # 빌드 -> .pio/build/rp2040/firmware.bin / firmware.uf2
pio run -e rp2040 -t upload    # 처음 한 번: BOOTSEL 누른 채 USB 연결 후 업로드 (또는 UF2 파일을 드라이브에 복사)
```

## ESP32 펌웨어와 다른 점

| 항목 | ESP32 (`firmware/`) | RP2040 (`firmware_rp2040/`) |
|---|---|---|
| 코어 | espressif32 + Arduino | Arduino-Pico (earlephilhower), PlatformIO 플랫폼은 maxgerhardt 포크 |
| PC 연결 | USB-UART(CP2102), 전송 중 921600bps 전환 | USB CDC. 속도 개념이 없어 전환은 아무것도 안 함 (`transfer.cpp`), 프로토콜은 그대로 |
| 포트 열기 | 앱이 DTR/RTS를 끔 (자동 리셋 방지) | `Serial.ignoreFlowControl(true)`로 DTR 없이도 송신 |
| 키보드 | BLE 키보드 (F13~F21) | **USB 키보드(HID)** 로 F13~F21. 앱이 연결되어 있으면 앱이 이 키를 무시 |
| 엔코더 | ESP32Encoder (PCNT) | 핀 변화 인터럽트 + 쿼드러처 상태표 (`input.cpp`). PCB의 10k 풀업 + 10nF |
| 설정 저장 | Preferences (NVS) | `platform.h`의 같은 이름 클래스가 LittleFS `/prefs/` 파일에 저장 |
| 파일시스템 | `spiffs` 파티션을 LittleFS로 (약 1.4MB) | 8MB 플래시 중 6MB가 LittleFS |
| 펌웨어 업데이트 (@OTA) | 앱 영역 2개 번갈아 쓰기 | Arduino-Pico Updater: 이미지를 LittleFS에 받은 뒤 재부팅하면 부트로더가 적용 |
| @HELLO | `@HELLO 0.8.0` | `@HELLO 0.8.0 rp2040` (앱이 보드 종류를 구분해 업데이트 파일을 검사) |

## 핀 (PCB, docs/rp2040-plan.md 2절)

| 기능 | 핀 |
|---|---|
| KEY1~6 | GP0~GP5 (내부 풀업) |
| 왼쪽 엔코더 A / B / SW | GP6 / GP7 / GP8 |
| 오른쪽 엔코더 A / B / SW | GP9 / GP10 / GP11 |
| TFT SCK / MOSI / CS / DC / RST | GP18 / GP19 / GP17 / GP16 / GP20 (SPI0) |
| TFT 백라이트 | GP21 (PWM, LOW = 켜짐) — `@BL <0~100>`, `@BLOFF <1/0>` (`backlight.cpp`) |

## 실기에서 확인할 것

1. 엔코더 방향: 시계 방향이 반대면 `include/config.h`의 `ENC_REVERSE`를 바꾼다.
2. TFT 색/오프셋: ESP32와 같은 모듈이라 `ST7735_BLACKTAB` 그대로. 다르게 보이면 탭 설정 변경.
3. 앱이 DTR을 끈 채 열어도 @HELLO가 오는지 (`ignoreFlowControl`).
4. @OTA: 6MB LittleFS에 이미지 공간이 있는지, 재부팅 후 새 버전으로 @HELLO가 오는지.
5. USB 키보드 F13~F21: 앱이 꺼져 있을 때 다른 프로그램에서 받는지.
