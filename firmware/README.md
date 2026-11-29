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

TFT 핀과 드라이버 설정은 `platformio.ini`의 `build_flags`에 있다.

## 기본 키맵

| KEY1 | KEY2 | KEY3 |
|---|---|---|
| Ctrl+C | Ctrl+V | Ctrl+Z |
| **KEY4** | **KEY5** | **KEY6** |
| 이전 곡 | 재생/일시정지 | 다음 곡 |

엔코더: 회전 = 볼륨 +/-, 누르기 = 음소거.

## 첫 실행 확인

1. 부팅 시 화면에 위에서부터 빨강/초록/파랑 띠가 1초간 표시된다. 색이 다르거나 가장자리에 줄이 보이면 `platformio.ini`의 `ST7735_BLACKTAB`을 다른 탭 설정으로 바꾼다.
2. PC 블루투스 설정에서 `Macropad`를 페어링하면 화면 오른쪽 위가 `BLE OK`로 바뀐다.
3. 엔코더 방향이 반대면 `config.h`의 `ENC_REVERSE`를 `true`로 바꾼다.
