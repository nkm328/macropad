# Macropad PC 앱

매크로 패드의 키 동작 실행, 키·프로필 설정, 대기화면, 펌웨어 업데이트를 담당하는 Windows 트레이 앱 (Python + PySide6). 설계는 [docs/app-design.md](../docs/app-design.md).

## 실행

```sh
pip install -r app/requirements.txt
python -m app            # 저장소 루트(D:\Projects\macropad)에서 실행, 트레이에 상주
python -m app --show     # 설정 창을 바로 띄움
pythonw -m app           # 콘솔 창 없이 실행 (시작프로그램용)
```

- 시작프로그램: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Macropad App.lnk` → `pythonw.exe -m app` (작업 폴더: 저장소 루트)
- 앱은 하나만 실행된다(중복 실행 시 바로 종료).
- 설정: `%APPDATA%\Macropad\config.json`, 로그: `%APPDATA%\Macropad\app.log`

## 사용

| 탭 | 내용 |
|---|---|
| 키 설정 | 그래픽의 키/엔코더를 클릭 → 화면 이름, 동작(단축키/텍스트/실행/미디어) 편집 → [적용]. 상단 탭으로 프로필 추가/전환 |
| 대기화면 | 이미지/GIF 선택 → 미리보기 확인 → [보드로 전송]. 대기 시간(1~60분)과 사용 여부 설정 |
| 설정 | [펌웨어 업데이트]: 최신 빌드(`firmware/.pio/build/esp32dev/firmware.bin`)를 USB로 업데이트 |
| 로그 | 연결, 입력, 동작 실행 기록 |

- 단축키 녹화: Ctrl+Shift+Esc, Win+L 같은 Windows 시스템 단축키는 녹화되지 않으니 칸에 직접 입력한다 (예: `ctrl+shift+esc`).
- 화면 이름은 TFT 글꼴 제한으로 영문/숫자 7자까지.

## 파일 구조

| 파일 | 역할 |
|---|---|
| `main.py` | 진입점: 트레이, 입력 → 동작 실행, 프로필 전환, 업데이트/대기화면 연결 |
| `device.py` | 시리얼 연결 스레드: 자동 탐색, 재연결, 명령 송수신, 청크 전송(@OTA/@FILE) |
| `actions.py` | 동작 실행 (SendInput 단축키/텍스트, 프로그램 실행, 미디어 키) |
| `hotkeys.py` | BLE 입력용 F13~F21 전역 단축키 |
| `config.py` | config.json 읽기/쓰기, 기본값, 프로필 헬퍼 |
| `media.py` | 이미지/GIF → 160x128 GIF 변환 (Pillow) |
| `ui.py` | 설정 창 (프로필 탭, 편집 패널, 대기화면/설정 탭) |
| `device_view.py` | 완성품 모양 그래픽 위젯 |
| `device_layout.json` | 그래픽 배치 (mm 단위). 케이스 설계가 바뀌면 이 값만 수정 |

## 주의

- 앱이 COM 포트를 쓰는 동안에는 `pio run -t upload`나 `pio device monitor`가 포트를 열 수 없다. 펌웨어는 앱의 [펌웨어 업데이트]를 쓰고, 시리얼 모니터가 필요하면 트레이 메뉴에서 앱을 종료한다.
- USB 업데이트에는 펌웨어 0.4.0 이상이 필요하다. 그보다 오래된 펌웨어는 BOOT 버튼 방식으로 한 번 올려야 한다 ([트러블슈팅 1](../docs/troubleshooting.md)).
