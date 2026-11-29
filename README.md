# Macropad

TFT 디스플레이, 로터리 엔코더, 키 6개로 구성된 블루투스(BLE) 매크로 패드.

- MCU: ESP32 DevKitC 38핀 (ESP-WROOM-32D)
- 디스플레이: 1.8" ST7735 SPI TFT 128x160
- 입력: 키 6개 + KY-040 로터리 엔코더 (푸시 포함)
- PC 연결: BLE HID, 전원은 USB 5V

## 문서

- [하드웨어 구성 / 배선](docs/hardware.md)
- [BOM](hardware/BOM.md)

## 구조

- `hardware/` KiCad 회로도/PCB, BOM
- `firmware/` 펌웨어
- `docs/` 문서, 데이터시트, 메모
