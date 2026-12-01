# Macropad

TFT 디스플레이, 로터리 엔코더 2개, 키 6개로 구성된 매크로 패드. PC 앱과 USB로 연결해 사용한다 (BLE 키보드도 지원).

- MCU: ESP32 DevKitC 38핀 (ESP-WROOM-32D)
- 디스플레이: 1.8" ST7735 SPI TFT 128x160
- 입력: 키 6개 + KY-040 로터리 엔코더 2개 (왼쪽: 매크로, 오른쪽: 프로필 전환)
- PC 연결: USB 시리얼(PC 앱) 또는 BLE HID, 전원은 USB 5V
- PC 앱(트레이): 완성품 모양 그래픽으로 키 설정, 프로필 탭, 대기화면(GIF), USB 펌웨어 업데이트

## 문서

- [하드웨어 구성 / 배선](docs/hardware.md)
- [BOM](hardware/BOM.md)
- [펌웨어](firmware/README.md)
- [PC 앱](app/README.md) / [앱 설계](docs/app-design.md)
- [트러블슈팅](docs/troubleshooting.md)

## 구조

- `hardware/` KiCad 회로도/PCB, BOM
- `firmware/` 펌웨어
- `app/` PC 앱 (Python + PySide6)
- `pc/` 예전 PC 스크립트 (AutoHotkey, 시리얼 브리지, 앱으로 대체됨)
- `docs/` 문서, 데이터시트, 메모
