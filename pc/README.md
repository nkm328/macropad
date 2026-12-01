# PC 쪽 설정

매크로 패드는 키마다 F13~F21을 보내고, 실제 동작은 PC에서 정한다.

```
[매크로 패드] --BLE 또는 USB 시리얼--> [Windows 키 입력 F13~F21] --> [AutoHotkey] --> 실제 동작
```

| 파일 | 역할 |
|---|---|
| `macropad.ahk` | F13~F21 → 실제 동작 매핑 (AutoHotkey v2). 저장하면 자동 리로드. 줄 끝 `; @label 이름`은 매크로 패드 화면의 키 이름 |
| `serial_bridge.py` | USB 시리얼 브리지. PC에 블루투스가 없을 때 사용 |

## 연결 방식

- **BLE 연결됨**: 매크로 패드가 블루투스 키보드로 F13~F21을 직접 보낸다. 브리지 불필요.
- **BLE 미연결**: 매크로 패드가 USB 시리얼로 `@KEY f13` 같은 줄을 보내고, `serial_bridge.py`가 이를 키 입력으로 바꾼다.

둘 중 하나만 사용되므로 중복 입력은 없다.

키 이름: 브리지가 `macropad.ahk`의 `@label`을 읽어 `@LABEL <번호> <이름>`으로 보낸다(연결 시, 보드 부팅 시, 파일 저장 시). 보드는 NVS에 저장해 재부팅 후에도 유지한다. 영문/숫자 7자 이내. 화면 오른쪽 위에 현재 방식(`BLE` / `USB`)이 표시된다.

## 설치

1. [AutoHotkey v2](https://www.autohotkey.com/) 설치 후 `macropad.ahk` 실행
2. 브리지 사용 시:
   ```sh
   pip install -r requirements.txt
   python serial_bridge.py            # 포트 자동 탐색 (CP210x / CH340 / FTDI)
   python serial_bridge.py --list     # COM 포트 목록
   python serial_bridge.py --port COM5 --verbose
   ```
   창 없이 실행하려면 `pythonw serial_bridge.py`.

주의: 브리지가 COM 포트를 쓰는 동안에는 펌웨어 업로드와 `pio device monitor`가 포트를 열 수 없다. 업로드 전에 브리지를 종료한다.
