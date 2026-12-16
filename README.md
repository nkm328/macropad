# Macropad

TFT 디스플레이, 로터리 엔코더 2개, 키 6개로 구성된 매크로 패드와 Windows용 PC 앱.

![키 설정 화면](docs/images/app-keys.png)

## 구성

- MCU: ESP32 DevKitC 38핀 (시제품) / RP2040 (PCB 설계와 펌웨어 빌드까지, 실물 미확인)
- 디스플레이: 1.8" ST7735 SPI TFT 128x160 (가로로 사용)
- 입력: 키 6개 + 로터리 엔코더 2개 (왼쪽: 동작 지정 가능, 오른쪽: 프로필 전환)
- PC 연결: USB (ESP32는 BLE 키보드도 지원)

## 기능

- 키마다 단축키, 텍스트 입력, 프로그램/파일/URL 실행, 미디어 키, 매크로 지정
- 매크로: 여러 단계를 한 번 / 정한 횟수 / 누르고 있는 동안 / 토글 방식으로 실행
- 프로필 최대 16개, 오른쪽 엔코더로 전환
- TFT에 키 이름과 동작에 맞는 아이콘, 프로필별 색, 시계 표시. 원하면 키 칸을 이미지로 꾸미기
- 볼륨을 조절하면 TFT에 PC 볼륨을 잠깐 표시 (막대/다이얼), 프로필 전환 효과
- 대기화면: 입력이 없으면 이미지/GIF 위에 시계 표시
- 앱에서 펌웨어 업데이트 (USB)

## 시작하기

Windows와 Python 3.12가 필요하다 (다른 버전은 확인하지 않음).

```sh
git clone https://github.com/nkm328/macropad.git
cd macropad
pip install -r app/requirements.txt
python -m app --show
```

보드를 USB로 연결하면 앱이 자동으로 찾는다. 새 보드에 펌웨어를 처음 올리는 방법은 [펌웨어 문서](firmware/README.md), 앱 사용법은 [PC 앱 문서](app/README.md)를 본다.

## 문서

- 만들기: [배선](docs/hardware.md) / [만능기판 5×7](docs/perfboard-5x7.md) ([큰 기판](docs/perfboard.md)) / [BOM](hardware/BOM.md) / [케이스와 기구 설계](docs/mechanical-design.md)
- 소프트웨어: [PC 앱](app/README.md) / [앱 설계와 통신 프로토콜](docs/app-design.md) / [ESP32 펌웨어](firmware/README.md) / [RP2040 펌웨어](firmware_rp2040/README.md)
- PCB: [RP2040 계획](docs/rp2040-plan.md) / [PCB 설계](hardware/pcb_rp2040/README.md)
- [트러블슈팅](docs/troubleshooting.md)

## 구조

- `app/` PC 앱 (Python + PySide6)
- `firmware/` ESP32 펌웨어, `firmware_rp2040/` RP2040 펌웨어
- `hardware/` PCB, 3D 프린팅 케이스, BOM
- `tools/` 펌웨어 묶음과 배선도 생성 스크립트
- `docs/` 문서
- `pc/` 예전 PC 스크립트 (앱으로 대체됨)
