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
| 키 설정 | 그래픽의 키/왼쪽 엔코더를 클릭해 화면 이름과 동작을 편집한다. 왼쪽 동작 라이브러리에서 끌어다 놓거나 더블클릭해도 된다. [TFT 표시]에서 이름 위 아이콘을 끄거나 고르고(기본은 동작에 맞춰 자동), 원하면 이미지로 칸 전체를 꾸민다. 프로필 바의 [색]으로 프로필마다 TFT 색을 정한다 |
| 대기화면 | 이미지/GIF 선택 → 미리보기 확인 → [보드로 전송]. 시계를 이미지 위에 겹쳐 보여 주고 위치를 고른다. 대기 시간(1~60분)과 사용 여부 설정, [초기화] |
| 매크로 | 여러 단계를 묶어 매크로를 만든다. 키에는 키 설정 탭 라이브러리의 '매크로'에서 지정한다 |
| 설정 | 엔코더 가속, 키 아이콘 전체 켜기/끄기, TFT 볼륨 화면 모양(다이얼/막대), TFT 밝기·잠금 시 끄기(RP2040 보드 전용), 펌웨어 업데이트, Windows 자동 실행, 관리자 권한 재실행 |

![매크로 탭](../docs/images/app-macro.png)

- 바꾼 내용은 바로 저장된다. 초기화와 삭제는 5초 안에 되돌릴 수 있다.
- 실행 중인 매크로는 Esc나 같은 키를 다시 눌러 멈춘다.
- 단축키 녹화: Ctrl+Shift+Esc, Win+L 같은 Windows 시스템 단축키는 녹화되지 않으니 칸에 직접 입력한다 (예: `ctrl+shift+esc`).
- 화면 이름은 TFT 글꼴 제한으로 영문/숫자 7자까지. 이미지로 꾸민 칸은 펌웨어 0.9.0, 기본 아이콘·프로필 색·대기화면 시계는 0.13.0 이상에서 표시된다.
- 창을 닫아도 트레이에서 계속 동작한다. 문제가 생기면 `%APPDATA%\Macropad\app.log`를 본다.

## 테스트

```sh
python -m unittest discover -s tests    # 저장소 루트에서. 실제 설정, 보드, 키 입력은 건드리지 않는다
```

## 파일 구조

| 파일 | 역할 |
|---|---|
| `main.py` | 진입점: 트레이, 입력 → 동작 실행, 프로필 전환, 업데이트/대기화면 연결 |
| `device.py` | 시리얼 연결 스레드: 자동 탐색, 재연결, 명령 송수신, 청크 전송(@OTA/@FILE/@ICON) |
| `actions.py` | 동작과 매크로 실행 (SendInput 단축키/텍스트/마우스, 프로그램 실행, 미디어 키) |
| `macros.py` | 매크로 탭 |
| `library.py` / `games.py` | 동작 라이브러리 / 설치된 게임 찾기 |
| `glyphs.py` | 이름 위 기본 아이콘 목록, 동작별 자동 선택, 프로필 색 (`assets/icons.json`, Lucide) |
| `keyicon.py` | 이미지로 꾸민 TFT 키 칸(51x48) 그리기 |
| `imagestore.py` | 고른 이미지를 `%APPDATA%\Macropad\images`로 복사해 보관 |
| `fwbundle.py`, `firmware/` | 앱에 넣은 펌웨어 (`python tools/bundle_firmware.py`로 생성) |
| `volume.py` | PC 볼륨 읽기 (TFT 볼륨 게이지용) |
| `system.py` | 자동 실행, 관리자 권한, PC 잠금/화면 꺼짐 감지 |
| `hotkeys.py` | BLE 입력용 F13~F21 전역 단축키 |
| `config.py` | config.json 읽기/쓰기, 기본값, 프로필 헬퍼 |
| `media.py` | 이미지/GIF → 160x128 GIF 변환 (Pillow) |
| `ui.py` / `theme.py` / `titlebar.py` | 설정 창 (프로필 탭, 편집 패널, 대기화면/설정 탭) / 스타일 / 제목 표시줄 |
| `device_view.py` | 완성품 모양 그래픽 위젯 |
| `device_layout.json` | 그래픽 배치 (mm 단위). 케이스 설계가 바뀌면 이 값만 수정 |

## 주의

- 앱이 COM 포트를 쓰는 동안에는 `pio run -t upload`나 `pio device monitor`가 포트를 열 수 없다. 펌웨어는 앱의 [펌웨어 업데이트]를 쓰고, 시리얼 모니터가 필요하면 트레이 메뉴에서 앱을 종료한다.
- USB 업데이트에는 펌웨어 0.4.0 이상이 필요하다. 그보다 오래된 펌웨어는 BOOT 버튼 방식으로 한 번 올려야 한다 ([트러블슈팅 1](../docs/troubleshooting.md)).
