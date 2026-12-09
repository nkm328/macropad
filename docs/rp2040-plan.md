# RP2040 전환 계획 (PCB 원가 절감)

상태: 회로 설계 중 (2026-12-02). 회로: hardware/pcb_rp2040/schematic.py (SKiDL, ERC 통과). SWD 패드 3개(SWCLK/SWDIO/GND, 디버깅용). 결정: MCU를 ESP32에서 **RP2040**으로 바꾸고, **BLE 없이 USB 전용**으로 간다.

## 1. 왜 RP2040인가

| 항목 | ESP32 DevKitC (현재 시제품) | RP2040 (PCB) |
|---|---|---|
| USB | USB-UART 칩(CP2102) 경유, 시리얼만 | **칩 자체 USB**: 시리얼(앱 통신) + **USB 키보드(HID)** 동시 가능 |
| 업로드 | 자동 리셋 회로 필요 (현재 보드는 불량) | USB만으로 업로드 (BOOTSEL / 1200bps 리셋), 버튼 불필요 |
| 무선 | BLE | 없음 (PC에 블루투스가 없어 쓰지 않음) |
| 주변 부품 | USB-UART 칩, 자동 리셋 트랜지스터 | 외부 플래시, 12MHz 크리스탈 |
| GPIO | 충분 | 30개 (사용 17개) |

USB 키보드(HID)를 지원하므로, PC 앱이 없을 때도 기본 키 입력(예: F13~F21 또는 고정 단축키)으로 동작하게 만들 수 있다.

## 2. 핀 배치 (안)

| 기능 | RP2040 핀 | 비고 |
|---|---|---|
| TFT SCK | GP18 | SPI0 SCK |
| TFT MOSI (SDA) | GP19 | SPI0 TX |
| TFT CS | GP17 | SPI0 CSn |
| TFT DC (A0) | GP16 | |
| TFT RESET | GP20 | |
| KEY1~KEY6 | GP0~GP5 | 내부 풀업, 누르면 GND |
| 왼쪽 엔코더 A / B / SW | GP6 / GP7 / GP8 | 매크로 (기본 볼륨) |
| 오른쪽 엔코더 A / B / SW | GP9 / GP10 / GP11 | 프로필 전환 |
| TFT 백라이트 | GP21 | PWM, Q1(P-MOSFET) 게이트. LOW = 켜짐 |
| 여분 | GP12~GP15, GP22~GP29 | RGB LED(SK6812) 등 확장용 |

엔코더 A/B는 RP2040 PIO 또는 핀 인터럽트로 읽는다. 위치는 PCB 배선 편의에 따라 바뀔 수 있다.

## 3. PCB 부품 목록 (안)

| 구분 | 부품 | 수량 | 비고 |
|---|---|---|---|
| MCU | RP2040 (QFN-56) | 1 | |
| 플래시 | W25Q16JV (2MB) 또는 W25Q32 (4MB), SOIC-8 | 1 | 대기화면 GIF 저장 공간을 고려하면 4MB 이상 권장 |
| 크리스탈 | 12MHz + 부하 커패시터 2개 (15~27pF, 크리스탈 사양에 맞춤) | 1 | |
| USB 커넥터 | USB-C 16핀 리셉터클 | 1 | |
| CC 저항 | 5.1kΩ | 2 | |
| USB 직렬 저항 | 27Ω | 2 | D+/D- |
| ESD | USBLC6-2SC6 | 1 | |
| 퓨즈 | 500mA 폴리퓨즈 | 1 | 권장 |
| 레귤레이터 | AP2112K-3.3 또는 ME6211C33 | 1 | 5V → 3.3V |
| 디커플링 | 100nF (전원 핀마다), 1µF (1.1V 내부 레귤레이터), 10µF (레귤레이터 입출력) | 다수 | RP2040 하드웨어 설계 가이드 기준으로 확정 |
| BOOTSEL 버튼 | 1kΩ + 사이드 택트 스위치(EVQ-P7A) | 1 + 1 | 위쪽 가장자리, 비상 복구용 |
| RUN(리셋) 버튼 | 사이드 택트 스위치 + 10kΩ 풀업 | 1 | 위쪽 가장자리 |
| 키 스위치 | MX 풋프린트 (또는 Kailh 핫스왑 소켓) | 6 | 체리 MX2A 저소음 적축 |
| 엔코더 | EC11 단품 (KY-040 모듈 대신) | 2 | 6mm D축 |
| 엔코더 풀업·디바운스 | 10kΩ, 10nF | 4 + 6 | |
| TFT | 1.8" ST7735 128x160 빨간 모듈 (시제품에서 쓰는 것, 8핀 2.54mm 헤더) + 1x8 암 헤더 소켓 | 1 | 모듈을 소켓에 꽂음. VCC 5V(모듈 레귤레이터), LED는 Q1(AO3401A)로 밝기 조절·끄기 |
| 고정 | M3 나사 구멍 (3D 프린팅 케이스 열압입 인서트용) | 6 | 네 모서리 + 좌우 가운데 |

부품 번호는 PCB 제작 업체(JLCPCB 등)의 재고·기본 부품 목록에 맞춰 확정한다.

## 4. 펌웨어 포팅 계획

| 항목 | ESP32 (현재) | RP2040 |
|---|---|---|
| 개발 환경 | PlatformIO espressif32 + Arduino | PlatformIO + Arduino-Pico 코어 (earlephilhower) |
| 화면 | TFT_eSPI | TFT_eSPI (RP2040 지원), 핀 설정만 변경 |
| 엔코더 | ESP32Encoder (PCNT) | PIO 쿼드러처 또는 핀 인터럽트로 교체 |
| 설정 저장 | Preferences (NVS) | LittleFS 파일 또는 EEPROM 에뮬레이션 |
| 대기화면 | LittleFS + AnimatedGIF | 그대로 사용 (플래시 파티션 크기 지정) |
| PC 통신 | UART (CP2102) | USB CDC 시리얼, 프로토콜(@EV, @LABEL 등) 그대로 |
| BLE 키보드 | ESP32 BLE Keyboard | 제거 → **USB HID 키보드**로 대체 (앱 없을 때 기본 동작) |
| 펌웨어 업데이트 | @OTA (app0/app1) | Arduino-Pico OTA(LittleFS에 이미지 저장 후 적용) 또는 BOOTSEL 재부팅 후 UF2 복사 |

PC 앱 변경: 포트 자동 탐색에 RP2040 USB VID(0x2E8A) 추가, 펌웨어 업데이트 방식 변경, BLE 단축키(hotkeys.py)는 USB HID 키 입력용으로 유지.

## 5. 진행 순서

1. **개발보드로 먼저 검증**: Raspberry Pi Pico(또는 호환 보드)에 현재 빵판 부품(TFT, KY-040, 스위치)을 연결해 포팅한 펌웨어를 확인한다. PCB 설계 전에 핀 배치와 동작을 확정하기 위함.
2. 펌웨어 포팅 (위 표), 앱 수정.
3. KiCad 회로도 → PCB 배치 (케이스 크기와 함께) → 제작 의뢰.
4. 만능기판 시제품(ESP32)은 포팅이 끝날 때까지 계속 사용한다.
