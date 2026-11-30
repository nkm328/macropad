# Firmware

PlatformIO + Arduino 프레임워크 (espressif32 6.12.0, Arduino 코어 2.0.17).

## 빌드 / 업로드

```sh
cd firmware
pio run                      # 빌드
pio run -t upload            # 업로드 (업로드가 시작되지 않으면 BOOT 버튼을 누른 채로)
pio device monitor           # 시리얼 모니터 (115200)
```

## 구조

| 파일 | 역할 |
|---|---|
| `include/config.h` | 핀 배치, 디바운스, BLE 이름 |
| `src/keymap.cpp` | 키/엔코더 동작 정의 |
| `src/input.cpp` | 키 디바운스, 엔코더(PCNT) 읽기 |
| `src/ui.cpp` | TFT 화면 (가로 160x128) |
| `src/main.cpp` | BLE 키보드 연결, 이벤트 처리 |
| `src/serial_link.cpp` | BLE 미연결 시 USB 시리얼로 동작 전송 |

TFT 핀과 드라이버 설정은 `platformio.ini`의 `build_flags`에 있다.

## 키맵

펌웨어는 모든 입력을 F13~F21로 보내고, 실제 동작은 PC의 AutoHotkey 스크립트([`pc/macropad.ahk`](../pc/macropad.ahk))에서 정한다. 스크립트를 수정하고 저장하면 바로 적용된다.

BLE가 연결되어 있으면 BLE로, 아니면 USB 시리얼(`@KEY f13` 형식)로 보낸다. PC에 블루투스가 없으면 [`pc/serial_bridge.py`](../pc/serial_bridge.py)를 실행한다. 자세한 내용은 [`pc/README.md`](../pc/README.md).

| KEY1 | KEY2 | KEY3 |
|---|---|---|
| F13 | F14 | F15 |
| **KEY4** | **KEY5** | **KEY6** |
| F16 | F17 | F18 |

엔코더: 시계 방향 = F19, 반시계 방향 = F20, 누르기 = F21.

PC 설정:
1. [AutoHotkey v2](https://www.autohotkey.com/) 설치
2. `pc/macropad.ahk` 더블클릭으로 실행 (부팅 시 자동 실행하려면 바로가기를 `shell:startup` 폴더에 넣기)

기본 스크립트 동작: 복사 / 붙여넣기 / 실행 취소 / 이전 곡 / 재생 / 다음 곡, 엔코더 볼륨 +/-, 누르기 음소거.

펌웨어에서 직접 동작을 정하고 싶은 키는 `src/keymap.cpp`에서 `combo()` / `media()` / `text()`로 바꾼다.

## 첫 실행 확인

1. 부팅 시 화면에 위에서부터 빨강/초록/파랑 띠가 1초간 표시된다. 색이 다르거나 가장자리에 줄이 보이면 `platformio.ini`의 `ST7735_BLACKTAB`을 다른 탭 설정으로 바꾼다.
2. PC 블루투스 설정에서 `Macropad`를 페어링하면 화면 오른쪽 위가 `USB`에서 `BLE`로 바뀐다.
3. 엔코더 방향이 반대면 `config.h`의 `ENC_REVERSE` 값을 반대로 바꾼다 (기본 `true`, Wokwi 기준).
