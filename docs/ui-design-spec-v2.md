# Macropad PC 앱 UI 디자인 스펙 v2 — Frameless Hardware Studio

- **대상**: `app/` (`app/theme.py`, `app/ui.py`, `app/device_view.py`, 필요 시 `app/main.py` 창 표시 보조)
- **기반**: Python 3.12 + PySide6 (Qt 6 `Fusion` 스타일) · Windows 10/11 트레이 상주 앱
- **이전 문서**: `docs/ui-design-spec.md` (v1, 참고용 보존)
- **v2 핵심 목표**:
  1. Windows 기본 타이틀바 제거(`Qt.FramelessWindowHint`) 및 앱 통합 커스텀 타이틀바(드래그 이동, 더블클릭 최대화/복원, 6px 가장자리 리사이즈, 벡터 창 버튼) 도입
  2. **Logi Options+ / G HUB 계열의 하드웨어 컴패니언 분위기** 적용(로고·상표·고유 일러스트 제외): 검정에 가까운 무채색 흑연 팔레트, 테두리 대신 **면의 명도 차이**로 분리하는 플랫 존(Zone) 구조, 단일 시안 강조색, 장치 무대(Stage) 스튜디오 글로우, 핫스팟 도트 + 콜아웃 지시선
  3. **기존 기능 100% 유지**: 프로필 탭(최대 16개, 더블클릭 이름 변경, 드래그 순서 변경, `×` 삭제, `+` 추가), 4개 섹션(키 설정 / 대기화면 / 설정 / 로그), 동작 편집기(화면 이름, 동작 종류, 내용, 녹화, 테스트 실행, 적용), 연결 상태 표시, 닫기 시 트레이 숨김

> **구현 제약 (PySide6 / Qt 6)**:
> - 웹 전용 CSS 속성(`box-shadow`, `backdrop-filter`, `transition`, `gap`, `letter-spacing`, `border-radius: 50%`) 사용 금지.
> - QSS의 `border` 삼각형 화살표는 Fusion에서 깨지므로 기존 `app/theme.py`의 `_icons()`가 생성하는 `%ARROW_DOWN%`, `%ARROW_UP%`, `%CHECK%` 플레이스홀더 방식을 유지한다.
> - `MainWindow`의 기존 외부 인터페이스(`log_view`, `settings`, `idle_page`, `set_status()`, `show_profile()`, `flash_input()`, 시그널 4종)를 그대로 유지한다.

---

## 1. 디자인 토큰 (Color / Typography / Spacing & Radius)

### 1.1 컬러 토큰 (`app/theme.py`의 `T` 딕셔너리 대체)

v1의 푸른빛 슬레이트(`#12151A`~`#232934`)에서 채도를 완전히 걷어낸 **무채색 흑연(Achromatic Near-Black)** 5단계 명도 계조를 사용한다. 강조색은 선명한 **단일 청록-시안(`#00C2E0` / `#22D3EE`)**으로 통일하며, 시안 버튼/체크박스 위에는 순백 대신 딥 차콜(`#090B0E`)을 써서 **9.9:1**의 극명한 대비와 하드웨어 소프트웨어 특유의 세련된 발색을 확보한다.

| 토큰명 | Hex / RGBA | 용도 | 대비 / 비고 |
|---|---|---|---|
| `bg_base` | `#0D0E10` | 최하단 캔버스, **장치 무대(Stage)**, 설정/로그 페이지 바탕 | 순수 검정 직전의 깊은 흑연 |
| `bg_titlebar` | `#111215` | 커스텀 타이틀바(`40px`) 배경 | Stage보다 +4 명도 상승 |
| `bg_header` | `#14161A` | 프로필 컨텍스트 바(`38px`), 로그 상단 툴바 배경 | 타이틀바와 본문 사이 브리지 |
| `bg_surface` | `#15171B` | 우측 동작 편집 인스펙터, 대기화면 미리보기 패널, 설정 섹션 카드 | 테두리 대신 명도 차이로 분리되는 주 표면 |
| `bg_surface_2` | `#1D2026` | 보조 버튼, 콤보 팝업, 툴팁, 비활성 배지, 트레이 메뉴 | 2차 상승 표면 |
| `bg_input` | `#0F1114` | `QLineEdit`, `QPlainTextEdit`, `QComboBox`, `QSpinBox`, 로그 본문 | 주 표면보다 안으로 들어간 리세스 |
| `bg_hover` | `#252830` | 보조 버튼, 비활성 프로필 탭, 최소/최대 창 버튼 호버 | 무채색 하이라이트 |
| `bg_pressed` | `#1A1D23` | 보조 버튼 눌림 | — |
| `border_window` | `#262930` | Frameless 창 최외곽 `1px` 프레임(활성 창) | 비활성 창 `#1A1C20`, 최대화 시 `none` |
| `border_subtle` | `#202329` | 존(Zone) 경계선(타이틀바 하단, 인스펙터 좌측선, 내부 디바이더) | 절제된 1px 헤어라인 |
| `border_default` | `#2C303A` | 입력창·콤보·스핀·보조 버튼 기본 테두리 | — |
| `border_strong` | `#3F4552` | 입력창 호버, `+` 추가 버튼 점선 테두리 | — |
| `text_primary` | `#F2F4F7` | 주 제목, 본문, 입력 텍스트, 활성 탭 | `#15171B` 대비 16.5:1 |
| `text_secondary` | `#9CA3AF` | 필드 라벨, 비활성 탭, 보조 설명, 창 버튼 기본 아이콘 | `#15171B` 대비 7.1:1 |
| `text_muted` | `#666D7A` | 힌트, placeholder, 메타 정보(빌드 시각/용량), 무대 하단 안내 | `#15171B` 대비 3.8:1 (보조 캡션 전용) |
| `text_disabled` | `#464B56` | 비활성 컨트롤 텍스트 | — |
| `accent` | `#00C2E0` | Primary 버튼 기본, 체크박스 체크 채움, 진행 막대 채움 | 단일 시안 강조색 |
| `accent_hover` | `#22D6F2` | Primary 버튼 호버 | — |
| `accent_pressed` | `#009EB8` | Primary 버튼 눌림 | — |
| `accent_text_on` | `#090B0E` | `accent` 위 텍스트 및 체크마크(`%CHECK%`) | `#00C2E0` 대비 **9.9:1** |
| `accent_bright` | `#22D3EE` | 활성 섹션 인디케이터, 포커스 테두리, 입력 배지, 선택 링/콜아웃 | 어두운 면 위 발광 하이라이트 |
| `accent_soft` | `rgba(0, 194, 224, 0.12)` | 활성 프로필 탭, 선택 배지, 콜아웃 배경 틴트 | — |
| `accent_border` | `rgba(0, 194, 224, 0.36)` | 활성 프로필 탭, 선택 배지 테두리 | — |
| `success` | `#22C55E` | 연결됨 상태 점 | — |
| `success_text` | `#4ADE80` | 연결됨 상태 텍스트, 전송/OTA 성공 문구 | — |
| `success_soft` | `rgba(34, 197, 94, 0.12)` | 연결됨 상태 배지 배경 | — |
| `success_border` | `rgba(34, 197, 94, 0.30)` | 연결됨 상태 배지 테두리 | — |
| `warning` | `#F59E0B` | 주의 지표 | — |
| `warning_text` | `#FBBF24` | 주의 문구 | — |
| `danger` | `#DC2626` | Danger 버튼 기본 | — |
| `danger_hover` | `#EF4444` | Danger 호버, 단축키 녹화 중 강조 테두리 | — |
| `danger_pressed` | `#B91C1C` | Danger 눌림 | — |
| `danger_text` | `#F87171` | 오류 결과 문구, 프로필 `×` 호버 텍스트 | — |
| `danger_soft` | `rgba(239, 68, 68, 0.14)` | 녹화 중 배경, 프로필 `×` 호버 배경 | — |
| `win_close_hover` | `#E81123` | 닫기 창 버튼 호버 배경 (Windows 표준 레드) | 아이콘 `#FFFFFF` |
| `win_close_pressed` | `#B80D1B` | 닫기 창 버튼 눌림 배경 | 아이콘 `#FFFFFF` |

### 1.2 타이포그래피 체계

Windows 기본 산세리프 `"Segoe UI"`(영문·숫자·단축키)와 `"Malgun Gothic"`(한글 폴백)을 유지하되, 하드웨어 스튜디오 특유의 **정갈하고 가벼운 리듬**을 위해 제목·라벨 크기를 정밀하게 정리한다.

- **UI 기본 폰트**: `"Segoe UI", "Malgun Gothic", sans-serif` (`QApplication.setFont(QFont("Segoe UI", 9))`)
- **고정폭 폰트**: `"Cascadia Mono", "Consolas", "Malgun Gothic", monospace`

| 역할 | 용도 | 크기 | 굵기 (`font-weight`) | 색상 토큰 | 비고 |
|---|---|---|---|---|---|
| `brand` | 타이틀바 앱 이름 (`MACROPAD`) | `12px` | `700` (Bold) | `text_primary` | `QFont.setLetterSpacing(AbsoluteSpacing, 1.4)` 파이썬 적용 |
| `nav-tab` | 상단 섹션 탭 (`키 설정`, `대기화면`, `설정`, `로그`) | `12.5px` (`13px`) | 활성 `600` / 비활성 `400` | `text_primary` / `text_secondary` | QSS `letter-spacing` 미지원 주의 |
| `eyebrow` | 인스펙터/섹션 상단 소제목 (`ACTION INSPECTOR`, `TFT PREVIEW`) | `10.5px` (`11px`) | `600` (DemiBold) | `text_muted` | 선택 사항, 대문자 + 자간 `1.0px` |
| `panel-title` | 패널·카드 제목 (`동작 편집`, `대기화면 설정`, `펌웨어 업데이트 (USB)`) | `15px` | `600` (DemiBold) | `text_primary` | v1 `14px` → `15px`로 위계 강화 |
| `body` | 본문 설명, 체크박스 | `13px` | `400` (Normal) | `text_primary` / `text_secondary` | — |
| `control` | 입력창, 콤보박스, 스핀박스, 버튼 | `13px` | 입력 `400` / 버튼 `600` | `text_primary` / `accent_text_on` | — |
| `field-label` | 폼 필드 라벨 (`화면 이름`, `동작 종류`, `내용`) | `12px` | `600` (DemiBold) | `text_secondary` | — |
| `caption` | 힌트, 파일 메타 정보, 무대 하단 안내 | `11.5px` (`12px`) | `400` | `text_muted` | — |
| `badge` | 상태 배지, 입력 ID 칩(`KEY1`), 프로필 탭 | `11.5px`~`12px` | `600` | 상태별 토큰 | 입력 ID는 고정폭 |
| `mono` | 로그 본문, 단축키 입력(`KeyRecorder`), 콜아웃 단축키 | `12px`~`13px` | `400` | `text_primary` / `#D1D5DB` | — |

### 1.3 간격·반경·크기 스케일

v1의 둥근 카드(`12px`) 중심 스타일에서 벗어나 **더 정밀하고 샤프한 하드웨어 모서리(`4~8px`)**와 **여유로운 패널 패딩(`20~24px`)**으로 전환한다.

| 토큰 | 값 | 적용 대상 |
|---|---|---|
| `space-1` | `4px` | 점↔텍스트, 탭 간격, 체크박스↔보조 설명 |
| `space-2` | `8px` | 인접 버튼 간격, 입력창↔`녹화`/`찾기` 버튼 |
| `space-3` | `12px` | 프로필 바 좌우 패딩, 폼 소그룹 간격 |
| `space-4` | `16px` | 타이틀바 좌우 패딩, 섹션 내 필드 간격(`16px`), 설정 카드 간 간격 |
| `space-5` | `20px` | 설정 카드 내부 패딩, 로그 툴바 좌우 패딩 |
| `space-6` | `24px` | 우측 인스펙터(`ActionEditor`) 내부 패딩, 대기화면 좌우 패널 패딩 |
| `radius-none` | `0px` | 풀-블리드 도킹 존(장치 무대, 우측 인스펙터, 대기화면 미리보기 패널, 로그 본문) |
| `radius-xs` | `4px` | 체크박스, 진행 막대, 프로필 닫기(`×`), 입력 ID 배지 |
| `radius-sm` | `6px` | 입력창, 콤보박스, 스핀박스, 버튼, 프로필 탭, `+` 버튼 |
| `radius-md` | `8px` | 설정 페이지 플랫 카드, TFT 베젤 프레임, 메뉴/툴팁, 콜아웃 필 |
| `radius-pill` | `12px` | 연결 상태 배지(높이 `24px` → `height / 2`) |
| `height-titlebar` | `40px` | 커스텀 타이틀바 |
| `height-subbar` | `38px` | 프로필 컨텍스트 바 |
| `height-control` | `34px` | 입력창·콤보·스핀·보조 버튼(v1 `32px`보다 `2px` 여유) |
| `height-primary` | `36px` | 핵심 확정 버튼(`적용`, `보드로 전송`, `펌웨어 업데이트`) |

---

## 2. 새 창 구조 & Frameless 창 동작 스펙

### 2.1 내비게이션 위치 결정: 상단 타이틀바 통합 (채택) vs 좌측 레일 (기각)

| 비교 항목 | 상단 타이틀바 통합 (채택) | 좌측 아이콘 레일 (기각) |
|---|---|---|
| 수직 공간 효율 | 타이틀바 `40px` + 프로필 바 `38px` = **`78px`** (v1의 OS 타이틀바 `32px` + 헤더 `48px` + 탭 `38px` = `118px` 대비 **`40px` 절약**) | 상단 타이틀바 `40px` + 프로필 바 `38px`는 여전히 필요하여 수직 이득 없음 |
| 가로 무대/편집 공간 | 본문 전체 폭(`1080px`, 최소 `920px`)을 장치 무대와 인스펙터가 100% 사용 | 레일 폭(`60~150px`)만큼 무대 및 `IdlePage` 가로 공간 상실 |
| 4개 섹션 가독성 | 한글 텍스트(`키 설정`, `대기화면`, `설정`, `로그`)가 즉시 읽히며 외부 아이콘 불필요 | 좁은 레일은 아이콘만으로 의미 전달 약함, 넓히면 공간 낭비 |
| 타이틀바 드래그 공간 | 4개 탭이 약 `260px`만 차지 → 기본 폭(`1080px`)에서 **`380px+`**, 최소 폭(`920px`)에서도 **`220px+`** 순수 드래그 영역 확보 | — |
| 프로필 최대 16개 대응 | 프로필 바가 창 전체 가로 폭을 단독 사용하여 스크롤/확장 여유 극대화 | 레일 오른쪽 폭으로 제한됨 |

**결론**: **2단 슬림 상단 바 구조**를 채택한다.
- **1단 커스텀 타이틀바 (`40px`, `#111215`)**: 앱 워드마크 + 4개 섹션 내비게이션(주요 장치 탭 `키 설정`·`대기화면`과 유틸리티 탭 `설정`·`로그` 사이 미세 구분선) + 드래그 빈 영역 + 연결 상태 배지 + 창 버튼(최소/최대/닫기).
- **2단 프로필 컨텍스트 바 (`38px`, `#14161A`)**: `ProfileTabs` 전용 1줄. Logi Options+의 상단 앱/프로필 프리셋 바 역할을 하며, 어느 섹션에서든 현재 프로필 확인 및 우측 엔코더 전환 피드백을 즉시 볼 수 있다.

### 2.2 전체 창 ASCII 와이어프레임 (`MainWindow`, 기본 `1080 × 660`, 최소 `920 × 580`)

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────────────────┐ 1px #262930
│ ◆ MACROPAD  │  키 설정   대기화면  ·  설정   로그            < 드래그 이동 / 더블클릭 최대화 >  (● USB·COM3)  ─  □  × │ 40px #111215
│ ═══════════   ━━━━━━━━━                                                                                  │ (2px #22D3EE)
├──────────────────────────────────────────────────────────────────────────────────────────────────────────┤ 1px #202329
│  프로필   [ Default  × ]  [ Profile 2  × ]  [ + ]                                                         │ 38px #14161A
├──────────────────────────────────────────────────────────────────────────────────────────────────────────┤ 1px #202329
│                                                                                                          │
│                                                                                                          │
│                                      QStackedWidget#pageStack                                            │
│                                (각 페이지가 풀-블리드로 채워짐, #0D0E10)                                   │
│                                                                                                          │
│                                                                                                          │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **타이틀바 좌측 워드마크**: `6×6px` 시안 다이아몬드/도트(`#00C2E0`) 또는 단정한 시안 원점(`●`) + `"MACROPAD"` (`12px Bold`, 자간 `1.4px`, `#F2F4F7`). 로고 이미지 파일 없이 `QLabel` 2개(또는 `QPainter` 8×8 기하 도형)로 구성.
- **섹션 내비게이션 (`QButtonGroup`, exclusive)**:
  - `QPushButton` 4개 (`setCheckable(True)`, `role="nav-tab"`), 높이 `40px` 풀 높이, 좌우 패딩 `12px`.
  - 선택된 탭 하단에 `2px solid #22D3EE` 언더라인.
  - `대기화면`과 `설정` 사이에 `1px × 14px` 세로 디바이더(`#262930`, 좌우 마진 `4px`)를 두어 "장치 구성(키 설정·대기화면)"과 "시스템(설정·로그)"을 은은하게 분리한다.
- **연결 상태 배지 (`QLabel#statusBadge`)**:
  - 높이 `24px`, `border-radius: 12px`, 패딩 `0 10px`, 창 버튼 좌측 `12px` 간격.
  - 연결됨: `● USB · COM3` (기존 `"USB 연결됨 (COM3)"`도 수용 가능하나 타이틀바 밀도를 위해 `● USB 연결됨 (COM3)` 기준 폭 약 `145px`까지 무리 없이 수용).
  - 미연결: `○ 연결 안 됨`.
- **프로필 바 (`ProfileTabs`) 16개 대응**:
  - `QTabBar#profileTabBar`에 `setUsesScrollButtons(True)`와 `setElideMode(Qt.ElideRight)`를 적용해 프로필이 16개까지 늘어나도 창 폭이 밀리지 않고 좌우 스크롤 버튼으로 부드럽게 탐색한다.
  - 기존 동작 100% 유지: 더블클릭 이름 변경, 드래그 순서 변경(`setMovable(True)`), `×` 삭제(1개일 때 숨김), `+` 추가(16개일 때 비활성).

### 2.3 Frameless 창 구현 규격 (`MainWindow` & `TitleBar`)

1. **창 플래그**:
   - `self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint)`
   - **`Qt.WA_TranslucentBackground`는 사용하지 않는다.** (불투명 창을 유지해야 Windows 폰트 서브픽셀 렌더링, DWM 합성 성능, 리사이즈 안정성이 깨지지 않는다.)
2. **Windows 11 둥근 모서리 + `1px` 외곽선**:
   - `MainWindow` 최상위 레이아웃은 마진 `0`, 간격 `0`으로 **`QFrame#windowFrame`** 하나만 감싸고, 실제 타이틀바·프로필바·스택을 `windowFrame` 안에 넣는다.
   - `QFrame#windowFrame`: 기본 `border: 1px solid #262930; background-color: #0D0E10;`.
   - 창 활성/비활성 전환(`QEvent.WindowActivate` / `WindowDeactivate`): `set_prop(self.frame, "inactive", not active)` → 비활성 시 테두리 `#1A1C20`로 톤 다운.
   - 최대화 상태(`changeEvent`에서 `QEvent.WindowStateChange` 감지): `set_prop(self.frame, "maximized", self.isMaximized())` → 최대화 시 `border: none;`으로 화면 가장자리에 밀착.
   - **Windows 11 네이티브 라운딩 (`ctypes`, 선택 적용 · 실패 시 조용히 무시)**:
     ```python
     # MainWindow.showEvent() 최초 1회 실행 (Windows 11 전용, Win10에서는 자동 무시)
     import ctypes, sys
     if sys.platform == "win32":
         try:
             hwnd = int(self.winId())
             DWMWA_WINDOW_CORNER_PREFERENCE = 33
             DWMWCP_ROUND = ctypes.c_int(2)
             ctypes.windll.dwmapi.DwmSetWindowAttribute(
                 hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                 ctypes.byref(DWMWCP_ROUND), ctypes.sizeof(DWMWCP_ROUND),
             )
         except Exception:
             pass
     ```
     Windows 11에서는 DWM이 `8px` 네이티브 둥근 모서리와 미세한 창 그림자를 자동으로 부여하며, Windows 10에서는 깔끔한 직각 + `1px` 외곽선으로 자연스럽게 폴백된다.
3. **헤더 드래그 이동 & 더블클릭 최대화/복원**:
   - `TitleBar(QFrame)`에서 `mousePressEvent` / `mouseDoubleClickEvent` 처리:
     - `ev.button() == Qt.LeftButton`일 때 클릭 위치의 자식 위젯(`childAt(ev.position().toPoint())`)이 인터랙티브 컨트롤(`QAbstractButton`, `QTabBar`)이 아닌 경우(빈 공간, 워드마크 라벨, 상태 배지):
       - **단일 클릭**: `self.window().windowHandle().startSystemMove()` 호출 (Windows Aero Snap — 상단 끌어올려 최대화, 좌우 화면 분할까지 네이티브 지원!).
       - **더블 클릭**: 최대화 상태면 `showNormal()`, 아니면 `showMaximized()`.
     - **주의**: 창 최상단 `6px` 영역(`pos.y() < 6`)은 드래그 이동보다 **상단 가장자리 리사이즈**가 우선하도록 분기한다.
4. **가장자리 리사이즈 (`6px` 히트 영역 + `startSystemResize`)**:
   - 상수 `RESIZE_MARGIN = 6`.
   - `MainWindow`가 `qapp` 또는 자기 자신과 직계 자식(`windowFrame`, `titleBar`)의 마우스 이벤트를 필터링(또는 `MainWindow.setMouseTracking(True)` + `eventFilter` 설치)하여 창 좌표 기준 `6px` 테두리 판정:
     ```python
     def _resize_edges(self, pos: QPoint) -> Qt.Edges:
         if self.isMaximized():
             return Qt.Edges()
         edges = Qt.Edges()
         m = 6
         if pos.x() < m: edges |= Qt.LeftEdge
         elif pos.x() >= self.width() - m: edges |= Qt.RightEdge
         if pos.y() < m: edges |= Qt.TopEdge
         elif pos.y() >= self.height() - m: edges |= Qt.BottomEdge
         return edges
     ```
   - `MouseMove`: `edges`에 따라 커서 변경 — 좌/우 `Qt.SizeHorCursor`, 상/하 `Qt.SizeVerCursor`, 좌상/우하 `Qt.SizeFDiagCursor`, 우상/좌하 `Qt.SizeBDiagCursor`, 없음 `Qt.ArrowCursor`.
   - `MouseButtonPress` (`Qt.LeftButton`): `edges`가 비어 있지 않으면 `self.windowHandle().startSystemResize(edges)` 호출 후 이벤트 소비(`return True`).
   - **트레이 복원 호환**: `MainWindow.closeEvent()`는 기존과 동일하게 `e.ignore(); self.hide()`로 유지하며, 커스텀 닫기 버튼 클릭 시 `self.close()`를 호출해 동일 경로를 탄다.

---

## 3. 창 버튼 (최소화 / 최대화·복원 / 닫기) 스펙

유니코드 문자(`—`, `□`, `×`)는 DPI·폰트 힌팅에 따라 1~2px 틀어지고 선 굵기가 불균일하므로, **`WindowButton(QAbstractButton)` 커스텀 위젯의 `QPainter`로 직접 그린다.**

### 3.1 치수 및 인터랙션

| 항목 | 값 | 비고 |
|---|---|---|
| 버튼 히트 영역 | **`46 × 40 px`** (`setFixedSize(46, 40)`) | 타이틀바 높이 `40px`에 상·우 `0px` 밀착(Fitts's Law: 우상단 모서리 끝 클릭 시 닫기 적중, 최소 기준 `46×36` 충족) |
| 아이콘 바운딩 박스 | **`10 × 10 px`** | 버튼 중앙 정렬 (`cx = 23.0, cy = 20.0`) |
| 선 굵기 | **`1.1px`** (비대각선은 `0.5px` 정수 격자 정렬로 선명도 극대화) | High-DPI 자동 선명 |
| 기본 상태 | 배경 `transparent`, 아이콘 `#9CA3AF` | — |
| 최소/최대 호버 | 배경 `#252830`, 아이콘 `#F2F4F7` | 눌림: 배경 `#2E323C` |
| 닫기 호버 | 배경 **`#E81123`**, 아이콘 **`#FFFFFF`** | 눌림: 배경 `#B80D1B` |
| 툴팁 | 최소: `"최소화"`, 최대/복원: `"최대화"` / `"이전 크기로 복원"`, 닫기: `"트레이로 숨기기"` | 닫기 동작을 사용자에게 명확히 안내 |

### 3.2 `QPainter` 아이콘 그리기 코드

```python
class WindowButton(QAbstractButton):
    """kind: 'min' | 'max' | 'restore' | 'close'"""

    def __init__(self, kind: str, parent=None) -> None:
        super().__init__(parent)
        self.kind = kind
        self._hover = False
        self.setFixedSize(46, 40)
        self.setCursor(Qt.ArrowCursor)  # OS 창 버튼 관례

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self.update()

    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        is_close = self.kind == "close"
        # 1) 배경 채움
        if self.isDown():
            bg = QColor("#B80D1B" if is_close else "#2E323C")
            p.fillRect(self.rect(), bg)
        elif self._hover:
            bg = QColor("#E81123" if is_close else "#252830")
            p.fillRect(self.rect(), bg)

        # 2) 아이콘 색
        fg = QColor("#FFFFFF") if (is_close and (self._hover or self.isDown())) else \
             QColor("#F2F4F7") if (self._hover or self.isDown()) else QColor("#9CA3AF")

        cx, cy = self.width() / 2.0, self.height() / 2.0
        pen = QPen(fg, 1.1, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin)

        if self.kind == "min":
            p.setRenderHint(QPainter.Antialiasing, False)
            p.setPen(pen)
            y = int(cy) + 0.5
            p.drawLine(QPointF(cx - 5, y), QPointF(cx + 5, y))
        elif self.kind == "max":
            p.setRenderHint(QPainter.Antialiasing, False)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(int(cx - 5) + 0.5, int(cy - 5) + 0.5, 9.0, 9.0))
        elif self.kind == "restore":
            p.setRenderHint(QPainter.Antialiasing, False)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            # 앞쪽 사각형 (8x8)
            p.drawRect(QRectF(int(cx - 5) + 0.5, int(cy - 3) + 0.5, 7.0, 7.0))
            # 뒤쪽 사각형 노출 L자 (우상단 오프셋 +2px)
            x0, y0 = int(cx - 3) + 0.5, int(cy - 5) + 0.5
            p.drawLine(QPointF(x0, y0 + 2), QPointF(x0, y0))
            p.drawLine(QPointF(x0, y0), QPointF(x0 + 7, y0))
            p.drawLine(QPointF(x0 + 7, y0), QPointF(x0 + 7, y0 + 7))
            p.drawLine(QPointF(x0 + 7, y0 + 7), QPointF(x0 + 5, y0 + 7))
        elif self.kind == "close":
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(fg, 1.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
            p.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))
        p.end()
```

---

## 4. 키 설정 화면 (Stage + Right Inspector + Callout)

### 4.1 레이아웃 구조 (Logi Options+ / G HUB 스타일)

v1의 "두 개의 테두리 카드가 나란히 떠 있는 대시보드"를 폐기하고, **경계 없는 풀-블리드 2존(Zone) 구조**로 전환한다.
- **좌측 장치 무대 (`stagePane`, `#0D0E10`, `stretch=1`, 최소 폭 `540px`)**:
  - 카드 테두리 없음. 창 왼쪽 끝부터 중앙까지 넓게 펼쳐진 어두운 스튜디오 공간 중앙에 `DeviceView`를 크게 배치한다.
  - 무대 하단에 1줄 보조 안내(`11.5px`, `#666D7A`, 하단 패딩 `14px`): `"키 또는 왼쪽 엔코더를 클릭해 편집 · 오른쪽 엔코더는 프로필 전환 전용"`.
- **우측 동작 인스펙터 (`ActionEditor`, `#15171B`, 고정 폭 `372px` — 최소 창에서 `352px`까지 허용, `border-left: 1px solid #202329`, `border-radius: 0px`)**:
  - 타이틀바·프로필바 바로 아래부터 창 맨 아래까지 풀-하이트로 도킹된다.
  - 내부 패딩 `24px 24px 20px 24px`, 필드 간격 `16px`.
  - 상단 헤더: 좌측 소제목 `"동작 편집"` (`15px SemiBold`), 우측 입력 식별 배지 `[ KEY1 ]` (`accent_soft` 배경, `#22D3EE` 고정폭).
  - 하단 액션 바: `addStretch(1)` → `1px` 구분선(`#202329`) → `[ 테스트 실행 (secondary) ]` + `8px` + `[ 적용 (primary, 시안 배경 + 다크 볼드 텍스트) ]`.

```text
┌─────────────────────────────────────────────────────────────┬──────────────────────────────────────────┐
│                 Device Stage (#0D0E10)                      │  Action Inspector (#15171B, 372px)       │
│                  (은은한 방사형 글로우)                       │  ──────────────────────────────────────  │
│                                                             │  동작 편집                     [ KEY1 ]  │
│                 ┌──────────────────────────┐                │                                          │
│                 │   ( ◒ )  ┌────────┐ ( ◒ ) │               │  화면 이름      영문/숫자 7자 · TFT 표시  │
│                 │   Mute   │Default │ Home  │               │  [ Copy                              ]  │
│                 │  ◀V- V+▶ │[Copy..]│◀Pr Nx▶│               │                                          │
│                 │          │ Ready  │       │               │  동작 종류                                │
│ ┌────────────┐  │          └────────┘       │               │  [ 단축키                            ▼ ]  │
│ │KEY1 · Copy │──┼──●[ Copy ][Paste][Undo ]  │               │                                          │
│ │   ctrl+c   │  │   [ Prev ][Play ][Next ]  │               │  내용                                    │
│ └────────────┘  │                           │               │  [ ctrl+c                    ] [ 녹화 ]  │
│  (선택 콜아웃)   └──────────────────────────┘                │  Ctrl+Shift+Esc, Win+L 같은 Windows      │
│                                                             │  시스템 단축키는 칸에 직접 입력하세요.    │
│                                                             │                                          │
│                                                             │  ──────────────────────────────────────  │
│   키 또는 왼쪽 엔코더를 클릭해 편집 · 우측은 프로필 전환 전용   │                 [ 테스트 실행 ] [ 적용 ] │
└─────────────────────────────────────────────────────────────┴──────────────────────────────────────────┘
```

### 4.2 핫스팟 도트 & 콜아웃 지시선 설계 (`DeviceView`)

9개 편집 가능 입력(KEY1~6, ENC CW/CCW/PUSH) 모두에 지시선을 동시에 띄우면 화면이 과밀해지므로, **상시 미니 핫스팟 도트 + 활성(선택) 1개 콜아웃 지시선** 하이브리드 전략을 사용한다.

1. **상시 핫스팟 도트 (9개 편집 가능 입력)**:
   - 위치: 각 키캡(0~5)의 우상단 안쪽(`top.right() - 2.6*s, top.top() + 2.6*s`), 왼쪽 엔코더 누름(8)은 노브 하단 중앙, 회전(6/7)은 각 아크 바깥 중점.
   - 크기 및 색:
     - **기본(동작 있음)**: 반지름 `2.0px`, `rgba(0, 194, 224, 0.45)`
     - **기본(동작 없음/`none` 또는 빈 라벨)**: 반지름 `1.8px`, `#3B404B`
     - **호버**: 반지름 `2.6px`, `#22D3EE`
     - **선택(`current`)**: 반지름 `3.0px`, `#22D3EE` + 외곽 헤일로 링(반지름 `6.0px`, `1.2px` 선, `rgba(34, 211, 238, 0.40)`)
2. **활성 콜아웃 지시선 & 플로팅 라벨 (선택된 1개 입력에 표시)**:
   - **지시선 스타일**: `1.2px` 실선 `#00C2E0` (`Qt.SolidLine`, `Qt.RoundCap`, `Qt.RoundJoin`), 시작점에 반지름 `3.2px` 채움 원점(`#22D3EE`, `1px` `#0D0E10` 외곽).
   - **라벨 박스(콜아웃 필)**:
     - 배경 `#16191F`, 테두리 `1px solid rgba(0, 194, 224, 0.45)`, `border-radius: 7px`, 패딩 `좌우 10px, 상하 6px`.
     - 1행: `INPUT_NAMES[i]` (`#22D3EE`, `10.5px SemiBold`, 고정폭) + `" · "` + `label` (`#F2F4F7`, `11.5px SemiBold`).
     - 2행(선택 — `DeviceView.set_summaries(list[str])`로 동작 요약 전달 시 표시, 예: `ctrl+c`, `볼륨 업`, `notepad.exe`): `#9CA3AF`, `11px` 고정폭(최대 16자 말줄임). 요약이 없으면 1행 콤팩트 필(높이 `26px`)로 자동 축소.
   - **충돌 없는 9개 입력별 라우팅 테이블 (`device_layout.json` mm 좌표 기준)**:
     - 무대 여백 확보: `margin_x = max(24.0, min(110.0, self.width() * 0.14))`, `margin_y = max(40.0, min(64.0, self.height() * 0.11))`.
     - 좌우 측면 여유(`case.left() >= 122px`)가 충분하면 **좌/우 측면 배치**, 창이 좁아 측면 여유가 `< 122px`이면 자동으로 **케이스 상/하단 배치**로 폴백하며, 최종 박스는 항상 `QRectF(10, 10, width - 20, height - 20)` 내부로 클램프한다.

| 입력 idx | 이름 | 앵커 (mm) | 기본 라우팅 경로 (충분한 폭) | 박스 정렬 |
|---|---|---|---|---|
| `0` | `KEY1` | 키 좌측 중앙 `(30.4, 60.0)` | 수평 직선 좌측 `case.left() - 16px` | 박스 우측 끝이 선 끝에 접함 |
| `3` | `KEY4` | 키 좌측 중앙 `(30.4, 79.0)` | 수평 직선 좌측 `case.left() - 16px` | 박스 우측 끝이 선 끝에 접함 |
| `2` | `KEY3` | 키 우측 중앙 `(86.5, 60.0)` | 수평 직선 우측 `case.right() + 16px` | 박스 좌측 끝이 선 끝에 접함 |
| `5` | `KEY6` | 키 우측 중앙 `(86.5, 79.0)` | 수평 직선 우측 `case.right() + 16px` | 박스 좌측 끝이 선 끝에 접함 |
| `4` | `KEY5` | 키 하단 중앙 `(58.5, 88.0)` | 수직 직선 하단 `case.bottom() + 16px` | 박스 상단 중앙이 선 끝에 접함 |
| `1` | `KEY2` | 키 좌하단 `(49.5, 69.0)` | 45° 짧은 꺾임 → KEY4/5 사이 채널 `x=49.0mm` 따라 수직 하강 → `case.bottom() + 16px` | 박스 상단 중앙이 선 끝에 접함 |
| `8` | `ENC PUSH` | 노브 상단 `(18.5, 15.5)` | 수직 직선 상단 `case.top() - 16px` | 박스 하단 중앙이 선 끝에 접함 |
| `7` | `ENC CCW` | 좌측 아크 외곽 `(5.0, 25.5)` | 수평 직선 좌측 `case.left() - 16px` | 박스 우측 끝이 선 끝에 접함 |
| `6` | `ENC CW` | 우측 아크 상단 `(28.0, 16.0)` | 45° 우상향 → `case.top() - 16px` | 박스 하단 중앙이 선 끝에 접함 |

---

## 5. `DeviceView` (`app/device_view.py`) QPainter 그리기 변경점

`device_layout.json`의 mm 좌표계와 `image` 커스텀 배경 호환성을 100% 유지하면서, 하드웨어 표면과 스튜디오 조명을 업그레이드한다.

### 5.1 비주얼 변경 요약표

| 요소 | v1 (`device_view.py`) | v2 변경안 |
|---|---|---|
| **배경 무대 & 글로우** | 카드 배경 단색 `#1B2028`, 글로우 없음 | 무대 바탕 `#0D0E10` + **2중 `QRadialGradient` 글로우**: (1) 장치 뒤 넓고 은은한 스튜디오 확산광, (2) 선택된 입력 중심을 따라 부드럽게 이동하는 시안 언더글로우 |
| **케이스 그림자** | 2겹 (`dy=6, 2`) | 3겹 소프트 부유 그림자 (`dy=14 / 7 / 2`, 확장 `4 / 2 / 0px`, alpha `0.18 / 0.28 / 0.42`)로 무대 위에 살짝 떠 있는 연출 |
| **케이스 바디** | 슬레이트 `#282F3B` → `#1F252F` | 무광 흑연 알루미늄 `#1E2026` → `#15171C` 수직 그라데이션 + 외곽 `#090A0C` `1.5px` + 내부 1px 상단 CNC 림 `rgba(255,255,255,0.08)` |
| **키캡 스커트/웰** | `#151920` / `#232934` | 스위치 웰 `#0A0B0E`, 측면 `#1A1D23` |
| **키캡 탑면 (기본)** | `#384252` → `#2D3645` | 무광 PBT 다크 그라파이트 `#292D35` → `#20232A` + 상단 엣지 스페큘러 `rgba(255,255,255,0.10)` |
| **키캡 (호버)** | `#435064`, 외곽 `1.5px` | 탑면 `#313640` → `#262A33` + 외곽 `1.2px rgba(34, 211, 238, 0.55)` |
| **키캡 (선택)** | 외곽 2겹 `#38BDF8` (`3.5px + 2px`) | 외곽 2겹 글로우 링: 바깥 `5px rgba(0, 194, 224, 0.20)` + 안쪽 `1.8px #22D3EE`, 탑면 미세 시안 틴트 `#2C353D` → `#222A31` |
| **키캡 (눌림 `flash`)** | `#0284C7` → `#0369A1`, 흰 글씨 | `#00C2E0` → `#009EB8`, 다크 볼드 텍스트 `#090B0E`, Y 오프셋 `+1.2*s` |
| **엔코더 노브** | 슬레이트 `#454F61` → `#2C3340` | 흑연 아노다이징 바디 `#1B1E24` + 미세 동심원 림 + 상판 `QRadialGradient` (`#343944` → `#1F2229`, 중심 상단 오프셋) + 선택 시 인디케이터 `#22D3EE` |
| **엔코더 아크** | 굵은 아크 `max(2.0, 0.9*s)` | 정교한 헤어라인 아크 `max(1.5, 0.65*s)` (선택 시 `+0.7px` `#22D3EE`, 호버 `#67E8F9`, 기본 `#5A6270`, 우측 고정 `#363A43`) |
| **TFT 화면** | 베젤 `#0D1016`, 선택 테두리 `#38BDF8` | 베젤 `#090A0D` + 외곽 `1px #262A33`, 화면 `#050608`, 셀 `#16191F`, 선택 셀 테두리 `1.3px #22D3EE`, USB 색 `#22D3EE` / BLE `#4ADE80` |

### 5.2 QPainter 구현 코드 스니펫 (배경 글로우 · 케이스 · 콜아웃)

```python
# --- 1) paintEvent 초반: 무대 배경 + 2중 스튜디오 글로우 ---
p.fillRect(self.rect(), QColor("#0D0E10"))

# (a) 장치 중심의 넓은 무채색 스튜디오 확산광
center = case.center()
amb_r = max(case.width(), case.height()) * 0.85
amb = QRadialGradient(center, amb_r)
amb.setColorAt(0.0, QColor(255, 255, 255, 16))   # ~6% 은은한 탑 라이트
amb.setColorAt(0.55, QColor(255, 255, 255, 5))
amb.setColorAt(1.0, QColor(0, 0, 0, 0))
p.setPen(Qt.NoPen)
p.setBrush(amb)
p.drawRect(self.rect())

# (b) 선택된 입력(또는 장치 중심) 쪽으로 은은히 감도는 시안 언더글로우
sel_pt = self._input_center(self.current) or center
glow_r = max(case.width(), case.height()) * 0.62
glow = QRadialGradient(sel_pt, glow_r)
glow.setColorAt(0.0, QColor(0, 194, 224, 30))    # ~12% 시안 글로우
glow.setColorAt(0.45, QColor(0, 194, 224, 10))
glow.setColorAt(1.0, QColor(0, 194, 224, 0))
p.setBrush(glow)
p.drawRect(self.rect())
```

```python
# --- 2) 케이스 그림자 & 본체 (image 없을 때) ---
p.setPen(Qt.NoPen)
for dy, spread, alpha in ((14, 4, 0.18), (7, 2, 0.28), (2, 0, 0.42)):
    p.setBrush(QColor(0, 0, 0, int(255 * alpha)))
    p.drawRoundedRect(case.adjusted(-spread, dy - spread * 0.3, spread, dy + spread * 0.5),
                      rad + spread * 0.5, rad + spread * 0.5)

cg = QLinearGradient(case.topLeft(), case.bottomLeft())
cg.setColorAt(0.0, QColor("#1E2026"))
cg.setColorAt(1.0, QColor("#15171C"))
p.setBrush(cg)
p.setPen(QPen(QColor("#090A0C"), 1.5))
p.drawRoundedRect(case, rad, rad)

# 상단 CNC 챔퍼 하이라이트
p.setBrush(Qt.NoBrush)
p.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
p.drawRoundedRect(case.adjusted(1, 1, -1, -1), rad - 1, rad - 1)
```

```python
# --- 3) 핫스팟 도트 + 활성 콜아웃 지시선 ---
def _draw_hotspot(self, p: QPainter, pt: QPointF, active: bool, hover: bool, has_action: bool) -> None:
    if active:
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(34, 211, 238, 102), 1.2))
        p.drawEllipse(pt, 5.5, 5.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#22D3EE"))
        p.drawEllipse(pt, 2.8, 2.8)
    elif hover:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#22D3EE"))
        p.drawEllipse(pt, 2.4, 2.4)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 194, 224, 115) if has_action else QColor("#3B404B"))
        p.drawEllipse(pt, 1.9, 1.9)

def _draw_callout(self, p: QPainter, anchor: QPointF, elbows: list[QPointF],
                  tag: str, name: str, summary: str, box_rect: QRectF) -> None:
    # 지시선
    pen = QPen(QColor("#00C2E0"), 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    pts = [anchor, *elbows]
    for a, b in zip(pts, pts[1:]):
        p.drawLine(a, b)
    # 앵커 원점
    p.setBrush(QColor("#22D3EE"))
    p.setPen(QPen(QColor("#0D0E10"), 1.2))
    p.drawEllipse(anchor, 3.2, 3.2)
    # 플로팅 라벨 박스
    p.setBrush(QColor("#16191F"))
    p.setPen(QPen(QColor(0, 194, 224, 115), 1.0))
    p.drawRoundedRect(box_rect, 7.0, 7.0)
    # 텍스트 (1행: tag + name, 2행: summary)
    inner = box_rect.adjusted(10, 5, -10, -5)
    if summary:
        top_r = QRectF(inner.x(), inner.y(), inner.width(), inner.height() * 0.5)
        bot_r = QRectF(inner.x(), inner.y() + inner.height() * 0.5, inner.width(), inner.height() * 0.5)
        p.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        p.setPen(QColor("#22D3EE"))
        p.drawText(top_r, Qt.AlignLeft | Qt.AlignVCenter, f"{tag}  ")
        tag_w = p.fontMetrics().horizontalAdvance(f"{tag}  ")
        p.setPen(QColor("#F2F4F7"))
        p.drawText(top_r.adjusted(tag_w, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, name or "-")
        p.setFont(QFont("Cascadia Mono", 8))
        p.setPen(QColor("#9CA3AF"))
        elided = p.fontMetrics().elidedText(summary, Qt.ElideRight, int(bot_r.width()))
        p.drawText(bot_r, Qt.AlignLeft | Qt.AlignVCenter, elided)
    else:
        p.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        p.setPen(QColor("#F2F4F7"))
        p.drawText(inner, Qt.AlignCenter, f"{tag} · {name or '-'}")
```

- **여백 계산(`_scale`) 업데이트**:
  ```python
  def _scale(self) -> tuple[float, float, float]:
      cw, ch = self.layout_["case"]["w"], self.layout_["case"]["h"]
      mx = max(24.0, min(110.0, self.width() * 0.14))
      my = max(40.0, min(64.0, self.height() * 0.11))
      s = min((self.width() - 2 * mx) / cw, (self.height() - 2 * my) / ch)
      ox = (self.width() - cw * s) / 2
      oy = (self.height() - ch * s) / 2
      return s, ox, oy
  ```
- **참고**: `MainWindow.refresh()`에서 각 입력의 짧은 동작 요약 문자열(예: `ctrl+c`, `볼륨 업`, `notepad.exe`, `없음`)을 `self.grid.set_summaries(...)`로 넘겨주면 콜아웃 2행에 즉시 표시된다.

---

## 6. 대기화면 / 설정 / 로그 화면 와이어프레임 (v2 스타일)

### 6.1 대기화면 (`IdlePage`) — 좌측 설정 캔버스 + 우측 풀-하이트 TFT 미리보기 도크

`키 설정`과 동일한 **좌측 메인 + 우측 도킹 패널(`380px`, `#15171B`)** 리듬으로 시각적 일관성을 유지한다.

```text
┌──────────────────────────────────────────────────────────┬───────────────────────────────────────────┐
│  Idle Settings Canvas (#0D0E10, 패딩 24px)                │  TFT Preview Dock (#15171B, 380px)        │
│                                                          │  border-left: 1px solid #202329           │
│  대기화면 설정                                            │                                           │
│  ──────────────────────────────────────────────────────  │  TFT 미리보기            [ 160×128 · 2× ] │
│                                                          │                                           │
│  이미지 / GIF 파일                                        │  ┌─────────────────────────────────────┐  │
│  [ C:\images\cat.gif                       ]  [ 찾기 ]   │  │                                     │  │
│                                                          │  │                                     │  │
│  크기 맞춤                                                │  │              320 × 256              │  │
│  [ 맞춤 (전체가 보이게, 남는 부분 검정)            ▼ ]   │  │         (리세스 TFT 베젤 프레임)      │  │
│                                                          │  │                                     │  │
│  대기 전환 조건                                           │  │                                     │  │
│  [✓] 대기화면 사용   [  5 분 ↕ ] 동안 입력이 없으면 표시  │  └─────────────────────────────────────┘  │
│  [ ] 대기 중 첫 입력도 동작 실행 (끄면 깨우기만 함)       │                                           │
│                                                          │  24프레임 · 148KB · 128색                  │
│  ──────────────────────────────────────────────────────  │  변환된 이미지는 보드 플래시에 저장되어     │
│  [ 보드로 전송 (cyan) ]  [ 지금 대기화면 보기 ]           │  PC 없이도 재생됩니다.                     │
│  ▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░  (전송 중 표시)          │                                           │
│  전송 완료                                                │                                           │
└──────────────────────────────────────────────────────────┴───────────────────────────────────────────┘
```

### 6.2 설정 (`SettingsPage`) — 중앙 정돈 컬럼 + 보더리스 플랫 섹션

좌우로 과도하게 퍼지지 않도록 최대 폭 `820px` 정렬 컨테이너(또는 좌우 넉넉한 여백 `28px`) 안에 2개의 **플랫 명도 섹션(`#15171B`, `border-radius: 8px`)**을 배치한다.

```text
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│  Settings Canvas (#0D0E10, 패딩 24px 32px)                                                             │
│                                                                                                        │
│  ┌──────────────────────────────────────────────────────────────────────────────────────────────────┐  │
│  │  장치 및 동작  (#15171B, radius 8px, border 1px #1F2228)                [ 보드 펌웨어: v1.2.0 ]  │  │
│  │  ──────────────────────────────────────────────────────────────────────────────────────────────  │  │
│  │  [✓] 엔코더 가속 사용                                                                             │  │
│  │      왼쪽 엔코더를 빠르게 돌리면 등록된 동작을 2~3회 연속 실행합니다.                               │  │
│  └──────────────────────────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                                        │
│  ┌──────────────────────────────────────────────────────────────────────────────────────────────────┐  │
│  │  펌웨어 업데이트 (USB)  (#15171B, radius 8px, border 1px #1F2228)                                │  │
│  │  ──────────────────────────────────────────────────────────────────────────────────────────────  │  │
│  │  PlatformIO로 빌드한 firmware.bin을 USB로 전송해 업데이트합니다.                                  │  │
│  │  BOOT 버튼 조작은 필요 없으며, 실패하면 기존 펌웨어가 그대로 유지됩니다.                           │  │
│  │                                                                                                  │  │
│  │  펌웨어 파일 (.bin)                                                                              │  │
│  │  [ D:\Projects\macropad\firmware\.pio\build\esp32dev\firmware.bin                  ]  [ 찾기 ]   │  │
│  │  711,808 바이트 · 빌드 2026-12-01 22:18                                                          │  │
│  │                                                                                                  │  │
│  │  ──────────────────────────────────────────────────────────────────────────────────────────────  │  │
│  │  [ 펌웨어 업데이트 (cyan) ]                                                                       │  │
│  │  ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░░░░░░░░  (전송 중 표시)                                      │  │
│  │  전송 중... 52%                                                                                  │  │
│  └──────────────────────────────────────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 6.3 로그 (`LogPage`) — 풀-블리드 콘솔 존

외곽 카드 여백 없이 상단 미니 툴바(`40px`, `#14161A`)와 풀-블리드 다크 모노스페이스 콘솔(`#0A0B0D`)로 구성해 로그 가독 영역을 최대화한다.

```text
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│  실시간 이벤트 및 보드 통신 로그 (최대 1,000줄)   (#14161A, 40px)                   [ 복사 ]  [ 지우기 ] │
├────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│  20:01:02 Macropad 앱 시작 (설정: C:\Users\...\Macropad\config.json)      (#0A0B0D, 풀-블리드 콘솔)     │
│  20:01:02 USB 연결됨 (COM3)                                                                            │
│  20:01:03 보드 부팅 완료 (펌웨어 v1.2.0)                                                                │
│  20:01:15 KEY1 (Copy) -> keys ctrl+c                                                                   │
│                                                                                                        │
│                                                                                                        │
└────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 7. 전체 QSS 초안 (`app/theme.py`의 `DARK_QSS` 대체용)

> **`app/theme.py` 동반 변경 메모**:
> 1. `T` 딕셔너리를 섹션 1.1의 v2 컬러 토큰으로 교체한다.
> 2. `_icons()`의 `CHECK` 펜 색상을 `"#FFFFFF"`에서 **`T["accent_text_on"]` (`"#090B0E"`)**로 변경한다(`#00C2E0` 체크박스 위 9.9:1 대비).
> 3. `apply_theme()`의 `QPalette.HighlightedText`도 `QColor(T["accent_text_on"])`로 맞추면 시안 선택 영역 가독성이 완벽해진다.
> 4. `%ARROW_DOWN%`, `%ARROW_UP%`, `%CHECK%` 플레이스홀더는 기존 그대로 사용한다.

```css
/* =====================================================================
 * Macropad UI v2 — Frameless Hardware Studio (PySide6 / Qt 6 Fusion)
 * ===================================================================== */

* {
    font-family: "Segoe UI", "Malgun Gothic", sans-serif;
    outline: none;
}

QWidget {
    color: #F2F4F7;
    font-size: 13px;
}

QWidget#mainWindow, QDialog, QMessageBox, QInputDialog {
    background-color: #0D0E10;
}

/* ===== Frameless 외곽 1px 프레임 ===== */
QFrame#windowFrame {
    background-color: #0D0E10;
    border: 1px solid #262930;
}

QFrame#windowFrame[inactive="true"] {
    border: 1px solid #1A1C20;
}

QFrame#windowFrame[maximized="true"] {
    border: none;
}

/* ===== 텍스트 역할 ===== */
QLabel {
    background-color: transparent;
    color: #F2F4F7;
}

QLabel#brandTitle {
    font-size: 12px;
    font-weight: 700;
    color: #F2F4F7;
}

QLabel#brandDot {
    background-color: #00C2E0;
    border-radius: 3px;
    min-width: 6px;
    max-width: 6px;
    min-height: 6px;
    max-height: 6px;
}

QLabel[role="card-title"] {
    font-size: 15px;
    font-weight: 600;
    color: #F2F4F7;
}

QLabel[role="eyebrow"] {
    font-size: 11px;
    font-weight: 600;
    color: #666D7A;
}

QLabel[role="field-label"] {
    font-size: 12px;
    font-weight: 600;
    color: #9CA3AF;
}

QLabel[role="secondary"] {
    font-size: 13px;
    color: #9CA3AF;
}

QLabel[role="muted"] {
    font-size: 12px;
    color: #666D7A;
}

QLabel[role="section-prefix"] {
    font-size: 11px;
    font-weight: 600;
    color: #666D7A;
    padding-right: 6px;
}

QLabel[state="ok"] {
    font-size: 12px;
    font-weight: 600;
    color: #4ADE80;
}

QLabel[state="err"] {
    font-size: 12px;
    font-weight: 600;
    color: #F87171;
}

QLabel[state="info"] {
    font-size: 12px;
    color: #9CA3AF;
}

/* ===== 1단: 커스텀 타이틀바 & 섹션 내비게이션 ===== */
QFrame#titleBar {
    background-color: #111215;
    border: none;
    border-bottom: 1px solid #202329;
    min-height: 40px;
    max-height: 40px;
}

QFrame[vdivider="true"] {
    background-color: #262930;
    border: none;
    min-width: 1px;
    max-width: 1px;
    min-height: 14px;
    max-height: 14px;
}

QPushButton[role="nav-tab"] {
    background-color: transparent;
    color: #9CA3AF;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0px;
    padding: 0px 12px;
    min-height: 38px;
    max-height: 40px;
    font-size: 13px;
    font-weight: 400;
}

QPushButton[role="nav-tab"]:hover:!checked {
    color: #F2F4F7;
    background-color: rgba(255, 255, 255, 0.03);
}

QPushButton[role="nav-tab"]:checked {
    color: #F2F4F7;
    font-weight: 600;
    border-bottom: 2px solid #22D3EE;
}

/* ===== 2단: 프로필 컨텍스트 바 ===== */
QFrame#profileBar {
    background-color: #14161A;
    border: none;
    border-bottom: 1px solid #202329;
    min-height: 38px;
    max-height: 38px;
}

QTabBar#profileTabBar {
    background-color: transparent;
    border: none;
}

QTabBar#profileTabBar::tab {
    background-color: transparent;
    color: #9CA3AF;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 2px 6px 2px 10px;
    margin-right: 4px;
    min-height: 22px;
    max-height: 22px;
    font-size: 12.5px;
    font-weight: 500;
}

QTabBar#profileTabBar::tab:hover:!selected {
    background-color: #1D2026;
    color: #F2F4F7;
}

QTabBar#profileTabBar::tab:selected {
    background-color: rgba(0, 194, 224, 0.12);
    border: 1px solid rgba(0, 194, 224, 0.36);
    color: #F2F4F7;
    font-weight: 600;
}

QTabBar#profileTabBar QToolButton {
    background-color: #14161A;
    border: 1px solid #262930;
    border-radius: 4px;
}

QToolButton#profileCloseBtn {
    background-color: transparent;
    color: #666D7A;
    border: none;
    border-radius: 4px;
    font-size: 13px;
    font-weight: 600;
    min-width: 18px;
    max-width: 18px;
    min-height: 18px;
    max-height: 18px;
    padding: 0px;
    margin-right: 2px;
}

QToolButton#profileCloseBtn:hover {
    background-color: rgba(239, 68, 68, 0.16);
    color: #F87171;
}

QToolButton#profileAddBtn {
    background-color: transparent;
    color: #9CA3AF;
    border: 1px dashed #3F4552;
    border-radius: 6px;
    font-size: 14px;
    font-weight: 600;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
    padding: 0px;
}

QToolButton#profileAddBtn:hover {
    background-color: #1D2026;
    border: 1px solid #3F4552;
    color: #F2F4F7;
}

QToolButton#profileAddBtn:disabled {
    border-color: #262930;
    color: #464B56;
}

/* ===== 연결 상태 배지 & 칩 배지 ===== */
QLabel#statusBadge {
    font-size: 11.5px;
    font-weight: 600;
    padding: 0px 10px;
    border-radius: 12px;
    min-height: 24px;
    max-height: 24px;
}

QLabel#statusBadge[state="connected"] {
    background-color: rgba(34, 197, 94, 0.12);
    border: 1px solid rgba(34, 197, 94, 0.30);
    color: #4ADE80;
}

QLabel#statusBadge[state="disconnected"] {
    background-color: #1D2026;
    border: 1px solid #2C303A;
    color: #9CA3AF;
}

QLabel[badge="accent"] {
    background-color: rgba(0, 194, 224, 0.12);
    border: 1px solid rgba(0, 194, 224, 0.36);
    border-radius: 4px;
    color: #22D3EE;
    font-family: "Cascadia Mono", "Consolas", "Malgun Gothic", monospace;
    font-size: 12px;
    font-weight: 600;
    padding: 2px 8px;
}

QLabel[badge="neutral"] {
    background-color: #1D2026;
    border: 1px solid #2C303A;
    border-radius: 4px;
    color: #9CA3AF;
    font-family: "Cascadia Mono", "Consolas", "Malgun Gothic", monospace;
    font-size: 11.5px;
    padding: 2px 8px;
}

/* ===== 존(Zone) · 도킹 패널 · 플랫 카드 ===== */
QWidget#tabPage, QWidget#stagePane {
    background-color: #0D0E10;
}

QFrame#inspectorPanel, QFrame#previewDock {
    background-color: #15171B;
    border: none;
    border-left: 1px solid #202329;
    border-radius: 0px;
}

QFrame#logToolbar {
    background-color: #14161A;
    border: none;
    border-bottom: 1px solid #202329;
    min-height: 40px;
    max-height: 40px;
}

QFrame[card="true"] {
    background-color: #15171B;
    border: 1px solid #1F2228;
    border-radius: 8px;
}

QFrame[divider="true"] {
    background-color: #202329;
    border: none;
    min-height: 1px;
    max-height: 1px;
}

QStackedWidget, QStackedWidget > QWidget {
    background-color: transparent;
}

/* ===== 입력 컨트롤 ===== */
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #0F1114;
    color: #F2F4F7;
    border: 1px solid #2C303A;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #00C2E0;
    selection-color: #090B0E;
}

QLineEdit, QComboBox, QSpinBox {
    min-height: 20px;  /* padding 포함 전체 약 34px */
}

QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover, QSpinBox:hover {
    border-color: #3F4552;
}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #22D3EE;
    background-color: #111419;
}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {
    background-color: #121418;
    border-color: #202329;
    color: #464B56;
}

QLineEdit[mono="true"] {
    font-family: "Cascadia Mono", "Consolas", "Malgun Gothic", monospace;
    font-size: 13px;
}

QLineEdit[recording="true"] {
    background-color: rgba(239, 68, 68, 0.12);
    border: 1px solid #EF4444;
    color: #F87171;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: center right;
    border: none;
    width: 26px;
}

QComboBox::down-arrow {
    image: url(%ARROW_DOWN%);
    width: 10px;
    height: 6px;
    margin-right: 8px;
}

QComboBox QAbstractItemView {
    background-color: #1D2026;
    color: #F2F4F7;
    border: 1px solid #2C303A;
    border-radius: 6px;
    padding: 4px;
    selection-background-color: #00C2E0;
    selection-color: #090B0E;
}

QSpinBox {
    padding-right: 24px;
}

QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border;
    width: 22px;
    border-left: 1px solid #202329;
    background-color: #15171B;
}

QSpinBox::up-button {
    subcontrol-position: top right;
    border-bottom: 1px solid #202329;
    border-top-right-radius: 5px;
    margin: 1px 1px 0px 0px;
}

QSpinBox::down-button {
    subcontrol-position: bottom right;
    border-bottom-right-radius: 5px;
    margin: 0px 1px 1px 0px;
}

QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background-color: #252830;
}

QSpinBox::up-arrow { image: url(%ARROW_UP%); width: 8px; height: 4px; }
QSpinBox::down-arrow { image: url(%ARROW_DOWN%); width: 8px; height: 4px; }

QCheckBox {
    spacing: 8px;
    color: #F2F4F7;
    background-color: transparent;
}

QCheckBox:disabled {
    color: #464B56;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #3F4552;
    border-radius: 4px;
    background-color: #0F1114;
}

QCheckBox::indicator:hover {
    border-color: #22D3EE;
}

QCheckBox::indicator:checked {
    background-color: #00C2E0;
    border-color: #22D3EE;
    image: url(%CHECK%);
}

/* ===== 버튼 계층 ===== */
QPushButton {
    background-color: #1D2026;
    color: #F2F4F7;
    border: 1px solid #2C303A;
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 20px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #252830;
    border-color: #3F4552;
}

QPushButton:pressed {
    background-color: #1A1D23;
}

QPushButton:disabled {
    background-color: #15171B;
    border-color: #202329;
    color: #464B56;
}

QPushButton[variant="primary"] {
    background-color: #00C2E0;
    border: 1px solid #00C2E0;
    color: #090B0E;
    padding: 7px 18px;
    font-weight: 700;
}

QPushButton[variant="primary"]:hover {
    background-color: #22D6F2;
    border-color: #22D6F2;
}

QPushButton[variant="primary"]:pressed {
    background-color: #009EB8;
    border-color: #009EB8;
}

QPushButton[variant="primary"]:disabled {
    background-color: #162328;
    border-color: #1E3138;
    color: #48646E;
}

QPushButton[variant="ghost"] {
    background-color: transparent;
    border: 1px solid transparent;
    color: #9CA3AF;
    padding: 4px 10px;
    min-height: 18px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton[variant="ghost"]:hover {
    background-color: #252830;
    color: #F2F4F7;
}

QPushButton[variant="danger"] {
    background-color: #DC2626;
    border: 1px solid #EF4444;
    color: #FFFFFF;
}

QPushButton[variant="danger"]:hover {
    background-color: #EF4444;
}

QPushButton[variant="danger"]:pressed {
    background-color: #B91C1C;
}

QPushButton[recording="true"] {
    background-color: rgba(239, 68, 68, 0.16);
    border: 1px solid #EF4444;
    color: #F87171;
}

/* ===== 진행 막대 ===== */
QProgressBar {
    background-color: #0F1114;
    border: 1px solid #202329;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
    text-align: center;
}

QProgressBar::chunk {
    background-color: #00C2E0;
    border-radius: 2px;
}

/* ===== TFT 미리보기 & 풀-블리드 로그 콘솔 ===== */
QLabel#tftPreview {
    background-color: #050608;
    color: #666D7A;
    border: 2px solid #262A33;
    border-radius: 8px;
    font-size: 12px;
}

QPlainTextEdit#logView {
    background-color: #0A0B0D;
    color: #D1D5DB;
    border: none;
    border-radius: 0px;
    padding: 14px 20px;
    font-family: "Cascadia Mono", "Consolas", "Malgun Gothic", monospace;
    font-size: 12px;
}

/* ===== 슬림 스크롤바 ===== */
QScrollBar:vertical {
    background-color: transparent;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background-color: #2C303A;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background-color: #3F4552;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}

/* ===== 트레이 메뉴 / 툴팁 ===== */
QMenu {
    background-color: #15171B;
    border: 1px solid #2C303A;
    border-radius: 8px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 18px;
    border-radius: 4px;
    color: #F2F4F7;
}

QMenu::item:selected {
    background-color: #00C2E0;
    color: #090B0E;
}

QMenu::item:disabled {
    color: #666D7A;
}

QMenu::separator {
    height: 1px;
    background-color: #202329;
    margin: 4px 8px;
}

QToolTip {
    background-color: #1D2026;
    color: #F2F4F7;
    border: 1px solid #2C303A;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}
```

---

## 8. 구현 체크리스트 (Claude 전달용)

1. **`app/theme.py`**:
   - `T` 딕셔너리 및 `DARK_QSS`를 본 스펙 섹션 1.1·7 기준으로 교체.
   - `_icons()`의 `CHECK` 색상을 `T["accent_text_on"]` (`#090B0E`)으로, `apply_theme()`의 `QPalette.HighlightedText`를 `QColor(T["accent_text_on"])`로 변경.
2. **`app/ui.py`**:
   - `MainWindow`에 `Qt.FramelessWindowHint | Qt.Window` 적용, `QFrame#windowFrame` 최외곽 래퍼 추가, Windows 11 `DwmSetWindowAttribute(33, 2)` 선택 적용.
   - `WindowButton` (`46×40` 히트 영역, `10px` 벡터 선 아이콘) + `TitleBar` (`40px`, 브랜드 워드마크 + 4개 `QButtonGroup` 섹션 버튼 + 드래그/더블클릭 + 상태 배지 + 창 버튼 3개) 구현.
   - `6px` 가장자리 리사이즈 (`startSystemResize` + 커서 전환, 최대화 시 비활성 + `maximized` 프로퍼티로 외곽선 제거).
   - `ProfileTabs`를 `QFrame#profileBar` (`38px`)로 배치하고 `setUsesScrollButtons(True)` / `setElideMode(Qt.ElideRight)` 추가.
   - `QTabWidget#mainTabs` → `QStackedWidget#pageStack` 교체.
   - 키 설정(`stagePane` + `inspectorPanel` `372px`), 대기화면(좌측 캔버스 + `previewDock` `380px`), 설정(최대 폭 `820px` 중앙 정렬 + 플랫 카드 2개), 로그(`logToolbar` + 풀-블리드 `logView`) 반영.
   - 기존 `MainWindow` 외부 속성/메서드/시그널(`log_view`, `settings`, `idle_page`, `set_status`, `show_profile`, `flash_input`, `closeEvent` 숨김) 100% 유지.
3. **`app/device_view.py`**:
   - 무대 바탕 `#0D0E10` + 2중 `QRadialGradient` 글로우 + 3겹 부유 그림자 + 흑연 알루미늄 케이스/PBT 키캡/아노다이징 노브 적용.
   - 상시 핫스팟 도트 9개 + 활성 입력 1개 콜아웃 지시선 및 플로팅 라벨 구현(좁은 창 자동 폴백 및 클램프 포함).
   - `set_summaries(list[str])` 추가(선택 호출)로 콜아웃 2행에 동작 요약 표시.
