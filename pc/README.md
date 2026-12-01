# PC 쪽 설정 (예전 방식, 사용 안 함)

> **이 폴더는 PC 앱([app/](../app/README.md))으로 대체되었다.** 새로 설정할 때는 앱을 쓴다.
> - `serial_bridge.py`는 펌웨어 0.2.0 이상과 **호환되지 않는다** (펌웨어가 `@KEY f13` 대신 `@EV <번호>`를 보냄).
> - `macropad.ahk`는 앱 없이 BLE(F13~F21)만으로 쓸 때 참고용으로 남겨 둔다. 앱과 동시에 실행하면 F13~F21 단축키가 충돌한다.

예전 구조 (펌웨어 0.1.x):

```
[매크로 패드] --BLE 또는 USB 시리얼(@KEY f13)--> [Windows 키 입력 F13~F21] --> [AutoHotkey] --> 실제 동작
```

| 파일 | 역할 |
|---|---|
| `macropad.ahk` | F13~F21 → 실제 동작 매핑 (AutoHotkey v2). 줄 끝 `; @label 이름`은 매크로 패드 화면의 키 이름 |
| `serial_bridge.py` | USB 시리얼 브리지 (`@KEY` 줄을 키 입력으로 변환, `@label`을 `@LABEL`로 전송) |
| `requirements.txt` | `serial_bridge.py`용 (pyserial) |
