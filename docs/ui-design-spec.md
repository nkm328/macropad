# Macropad PC 앱 UI 디자인 리뷰 및 디자인 스펙

- **대상**: `app/` (Python 3.12 + PySide6 / Qt 6 위젯 앱, Windows 트레이 상주)
- **리뷰 기준**: `app/ui.py`, `app/device_view.py`, `app/main.py`, `app/device_layout.json` 및 캡처 4종(`keys_before.png`, `idle_before.png`, `settings_before.png`, `log_before.png`)
- **목표**: Qt 기본 위젯 중심의 투박한 화면을 **하드웨어 컨트롤러 유틸리티에 어울리는 정돈된 다크 UI**로 개편한다.
- **구현 제약**:
  - PySide6 Qt 스타일시트(QSS) + `QPalette` + `QPainter`로만 구현한다(웹 전용 CSS 속성인 `box-shadow`, `backdrop-filter`, `transition`, `gap`, `border-radius: 50%` 등 사용 금지).
  - 외부 이미지/아이콘 파일(SVG/PNG)에 의존하지 않는다(유니코드 기호, Qt `Fusion` 벡터 프리미티브, 또는 `QPainter` 직접 그리기로 해결).

---

## 1. 현재 UI 디자인 리뷰 (문제점 분석)

### 1.1 핵심 문제점 Top 5

| 순위 | 영역 | 현재 문제점 | 사용자 체감 영향 | 개선 방향 |
|---|---|---|---|---|
| 1 | 내비게이션 / 위계 | 프로필 탭(`ProfileTabs`)과 섹션 탭(`QTabWidget`)이 동일한 Qt 기본 사각형 탭으로 바로 위아래에 겹침. 닫기(`x`)가 큰 빨간/회색 네모 아이콘으로 노출되고 `+` 버튼은 클릭 가능해 보이지 않음 | 프로필 전환과 화면(기능) 이동의 계층이 헷갈리고 상단이 산만함 | 프로필 바는 **상단 칩(Chip)형 바**, 섹션 탭은 **언더라인(Underline) 탭**으로 조형 분리 + 커스텀 `×` / `+` 버튼 |
| 2 | 색·테마·상태 | 창 전체는 기본 라이트 회색(`#f0f0f0`)인데 왼쪽 `DeviceView`와 대기화면 미리보기는 다크 톤이라 이질감이 큼. 우측 상단 연결 상태(`USB 연결됨 (COM3)`)도 일반 검정 텍스트라 상태 인지가 안 됨 | 하드웨어 앱 특유의 완성도가 떨어지고 연결 여부를 한눈에 파악하기 어려움 | 저채도 슬레이트 **다크 테마** 통일 + 시맨틱 컬러 **상태 배지(점+필)** 도입 + 하드코딩 색상(`gray/green/red`) 제거 |
| 3 | 정렬·여백·버튼 크기 | `ActionEditor`가 `QFormLayout` 2개로 분리되어(`ui.py:130, 197`) 라벨·입력창 시작선이 어긋남. `IdlePage`·`SettingsPage`는 `QProgressBar`가 숨겨지면 액션 버튼이 가로 250~850px의 얇은 막대로 팽창 | 정렬 불량과 비정상적인 버튼 비율이 "개발자 테스트 화면" 인상을 줌 | 카드(`QFrame`) 기반 여백 체계 정립, 편집 패널 **라벨 상단 배치** 통일, 버튼 폭 고정 + 진행 막대 별도 행 분리 |
| 4 | `DeviceView` 그래픽 | 케이스·노브가 플랫 단색이고, 편집 불가 오른쪽 엔코더가 고채도 보라(`#a78bfa`)라 편집 가능 왼쪽 엔코더 회색(`#9ca3af`)보다 더 눈에 띔. 회전 `current`와 `hover` 색이 같아(`device_view.py:212`) 상태 구분 불가 | 클릭 가능한 요소와 고정 요소의 어포던스가 역전되고, 선택 상태 피드백이 약함 | 다크 PBT 키캡 + 그라데이션 케이스/노브 + 방향 삼각형 아크 + 3상태(기본/호버/선택) 분리 + TFT 선택 셀 연동 |
| 5 | 피드백·로그 가독성 | `KeyRecorder`가 녹화 대기 중일 때 시각적 강조가 없고, 로그 뷰(`log_view`)는 가변폭 폰트(`맑은 고딕`)로 타임스탬프 열이 어긋나며 지우기/복사 수단이 없음 | 단축키 녹화 상태 파악이 어렵고 로그 판독성이 낮음 | 녹화 중 강조 테두리/배경 상태 추가, 로그 탭에 **고정폭 폰트 + 미니 툴바** 적용 |

### 1.2 화면별·코드별 세부 문제점

- **공통 상단 (`MainWindow`, `ProfileTabs`, `ui.py:236-280, 532-586`)**
  - `MainWindow`의 최상위 `QVBoxLayout`이 기본 마진/간격만 사용하여 프로필 탭 바, 섹션 탭, 본문 경계가 모호하다.
  - `self.status` (`ui.py:544`)는 단순 `QLabel`이며 `set_status(text, conn)`에서 연결/해제 상태를 스타일링할 동적 프로퍼티가 없다.
- **키 설정 탭 (`ActionEditor`, `ActionFields`, `ui.py:40-234`)**
  - `QGroupBox("편집: KEY1")`는 상단 선을 텍스트가 가로지르는 구식 스타일이며 내부 여백이 좁다.
  - `name_form`(화면 이름)과 `ActionFields` 내부 `form`(동작 종류, 내용)이 분리되어 라벨 열 폭이 불일치한다.
  - 입력 영역 아래 `addStretch()`로 인해 카드 중앙에 큰 빈 공간이 생기고, `테스트 실행` / `적용` 버튼은 하단 구분선 없이 동떨어져 있다.
  - `keys_hint.setStyleSheet("color: gray")` (`ui.py:96`)처럼 인라인 색상이 하드코딩되어 다크 테마 전환 시 대비가 깨진다.
  - `ActionFields._page_changed()` (`ui.py:138`)의 `setFixedHeight(page.sizeHint().height())`는 폰트 크기나 패딩이 커지면 내용이 잘릴 위험이 있다.
- **대기화면 탭 (`IdlePage`, `ui.py:377-530`)**
  - `btns` 레이아웃(`ui.py:449-452`)에 `send_btn`, `show_btn`, 숨겨진 `progress(stretch=1)`가 함께 들어 있어 평상시 버튼 2개가 왼쪽 영역 폭을 절반씩 꽉 채우며 지나치게 넓어진다.
  - `보드로 전송`(주 액션)과 `지금 대기화면 보기`(보조 액션)의 시각적 위계가 동일하다.
  - 우측 미리보기(`320×256`)는 생 검정 사각형(`border: 1px solid #444`)만 놓여 있어 TFT 화면이라는 맥락(캡션, 베젤, 해상도 안내)이 부족하다.
- **설정 탭 (`SettingsPage`, `ui.py:285-375`)**
  - `board_version`, `accel` 체크박스는 카드 밖 상단에 여백 없이 나열되어 있고, `펌웨어 업데이트 (USB)`만 `QGroupBox`로 감싸져 있어 구조가 비대칭이다.
  - `update_btn`이 `btns` 레이아웃(`ui.py:315-318`)에서 `progress` 숨김 시 창 전체 너비(~850px)로 늘어난다.
  - `ota_done` (`ui.py:373`), `on_done` (`ui.py:528`)에서 원색 `"color: green"` / `"color: red"`를 직접 넣어 가독성과 톤이 거칠다.
- **로그 탭 (`log_view`, `ui.py:566-578`)**
  - `QTabWidget`에 `QPlainTextEdit`를 여백 없이 직접 끼워 넣어 창 테두리와 붙어 보이고, 고정폭 폰트·복사·지우기 버튼이 없다.
- **디바이스 그래픽 (`DeviceView`, `device_view.py:20-283`)**
  - 밝은 회색 키캡(`#e9ebee`)은 다크 UI 안에서 지나치게 밝아 시선을 과도하게 끌어당긴다.
  - 선택 외곽선(`C_ACCENT`, 3px)이 키캡 외곽(`r.adjusted(-1, -1, 1, 1)`)에 밀착되어 답답하고, 호버의 점선(`Qt.DashLine`)은 정교함이 떨어진다.
  - TFT 미리보기(`_draw_screen`, `device_view.py:274-280`)에 현재 선택된 키(`self.current`) 강조가 없어 키캡↔TFT 매핑이 바로 드러나지 않는다.

---

## 2. 디자인 토큰 (Design Tokens)

### 2.1 다크 테마 색 토큰

하드웨어 케이스의 무광 블랙/다크 슬레이트 톤과 자연스럽게 이어지는 **쿨 슬레이트 다크 팔레트**를 기본 테마로 사용한다. 순수 검정(`#000000`)은 TFT 스크린 내부에만 제한하고, UI 배경은 눈부심과 암부 뭉개짐이 적은 `#12151A`~`#232934` 계조로 4단계 표면을 구성한다.

> **라이트 테마 확장 메모 (선택)**: 모든 QSS 색상값을 `app/theme.py`의 `DARK_TOKENS: dict[str, str]` 딕셔너리에서 `.format(**tokens)`로 치환해 생성하면, 추후 `LIGHT_TOKENS`만 추가해 무리 없이 라이트 테마로 확장할 수 있다.

| 토큰명 | Hex / RGBA | 용도 | 비고 |
|---|---|---|---|
| `bg_base` | `#12151A` | 창 최하단 배경, 탭 콘텐츠 바깥 여백 | 앱 전체 베이스 |
| `bg_header` | `#171B22` | 상단 헤더(프로필 바 + 상태 배지) 및 섹션 탭 바 배경 | 본문과 은은하게 분리 |
| `bg_surface` | `#1B2028` | 카드(`QFrame[card="true"]`), 패널, 다이얼로그 기본 표면 | 주요 컨테이너 |
| `bg_surface_2` | `#232934` | 보조 버튼 기본, 칩/배지 기본, 드롭다운 메뉴, 툴팁 | 2차 상승 표면 |
| `bg_input` | `#14181F` | `QLineEdit`, `QPlainTextEdit`, `QComboBox`, `QSpinBox`, 로그 배경 | 표면보다 살짝 들어간 깊이감 |
| `bg_hover` | `#2B3340` | 보조 버튼·탭·콤보 항목 호버 | 상태 변화 명확화 |
| `bg_pressed` | `#1E242E` | 보조 버튼 눌림 | 눌림 깊이 표현 |
| `border_subtle` | `#262D38` | 카드 외곽, 섹션 구분선, 헤더 하단선 | 저대비 구조선 |
| `border_default` | `#323B49` | 입력창·보조 버튼·콤보박스 기본 테두리 | 컨트롤 경계 |
| `border_strong` | `#465266` | 입력창 호버, `+` 점선 버튼, 비활성 강조 테두리 | 인터랙션 힌트 |
| `text_primary` | `#EEF2F7` | 제목, 본문, 입력값, 활성 탭 | `#1B2028` 대비 약 14.2:1 |
| `text_secondary` | `#A3AEBF` | 필드 라벨, 보조 설명, 비활성 탭 | `#1B2028` 대비 약 7.1:1 |
| `text_muted` | `#707D91` | 힌트, placeholder, 메타 정보(파일 크기/빌드 시각) | `#1B2028` 대비 약 4.1:1 |
| `text_disabled` | `#4D5768` | 비활성 버튼·입력 텍스트 | 명확한 비활성 구분 |
| `accent` | `#0284C7` | Primary 버튼 기본 배경, 체크박스/진행 막대 채움 | 흰 글씨와 4.3:1+ 안정적 가독성 |
| `accent_hover` | `#0EA5E9` | Primary 버튼 호버 배경 | 기존 시안 포인트 계승 |
| `accent_pressed` | `#0369A1` | Primary 버튼 눌림 배경 | 짙은 시안 |
| `accent_bright` | `#38BDF8` | 활성 탭 언더라인, 포커스 테두리, 선택 배지 텍스트, DeviceView 선택 링 | 다크 배경 위 선명한 하이라이트 |
| `accent_soft` | `rgba(56, 189, 248, 0.14)` | 활성 프로필 탭/선택 키 배지 배경 | 과하지 않은 면 강조 |
| `accent_border` | `rgba(56, 189, 248, 0.38)` | 활성 프로필 탭/선택 키 배지 테두리 | — |
| `success` | `#22C55E` | 연결 상태 점(Dot), 성공 아이콘/지표 | — |
| `success_text` | `#4ADE80` | 연결됨 배지 텍스트, 전송/OTA 성공 메시지 | 다크 배경 고가독성 |
| `success_soft` | `rgba(34, 197, 94, 0.14)` | 연결됨 배지 배경 | — |
| `success_border` | `rgba(34, 197, 94, 0.34)` | 연결됨 배지 테두리 | — |
| `warning` | `#F59E0B` | 경고 지표, 주의 상태 | — |
| `warning_text` | `#FBBF24` | 경고 안내 문구 | — |
| `warning_soft` | `rgba(245, 158, 11, 0.14)` | 경고 배지 배경 | — |
| `danger` | `#DC2626` | Danger 버튼 기본 배경 | 파괴적 액션 |
| `danger_hover` | `#EF4444` | Danger 버튼 호버, 녹화 중 강조 테두리 | — |
| `danger_pressed` | `#B91C1C` | Danger 버튼 눌림 | — |
| `danger_text` | `#F87171` | 오류 결과 메시지, 닫기 호버 텍스트 | 다크 배경 고가독성 |
| `danger_soft` | `rgba(239, 68, 68, 0.14)` | 녹화 중 입력창 배경, 닫기 버튼 호버 배경 | — |

### 2.2 글꼴 체계 (Typography)

Windows 기본 글꼴만 사용한다. `"Segoe UI"`를 앞에 두고 `"Malgun Gothic"`을 폴백으로 두면 영문·숫자·단축키 표기(`KEY1`, `ctrl+c`, `COM3`)는 Segoe UI로, 한글은 맑은 고딕으로 깔끔하게 렌더링된다.

- **UI 기본 폰트**: `"Segoe UI", "Malgun Gothic", sans-serif`
- **고정폭 폰트 (로그·경로·단축키 배지)**: `"Cascadia Mono", "Consolas", "Malgun Gothic", monospace`

| 단계 | 용도 | 크기 | 굵기 (`font-weight`) | 색상 토큰 |
|---|---|---|---|---|
| `title-card` | 카드 헤더 제목 (`동작 편집`, `펌웨어 업데이트 (USB)`) | `14px` | `600` (DemiBold) | `text_primary` |
| `tab-section` | 섹션 탭 (`키 설정`, `대기화면`, `설정`, `로그`) | `13px` | 활성 `600` / 비활성 `500` | `text_primary` / `text_secondary` |
| `body` | 일반 본문, 체크박스, 설명 문장 | `13px` | `400` (Normal) | `text_primary` / `text_secondary` |
| `control` | 입력창, 콤보박스, 스핀박스, 버튼 텍스트 | `13px` | 입력 `400` / 버튼 `600` | `text_primary` |
| `field-label` | 폼 필드 라벨 (`화면 이름`, `동작 종류`, `내용`) | `12px` | `600` (DemiBold) | `text_secondary` |
| `caption` | 힌트 문구, 파일 크기/빌드 시각, 변환 정보, 하단 안내 | `11.5px` (`12px`) | `400` | `text_muted` |
| `badge` | 연결 상태 배지, 입력 번호 칩(`KEY1`), 프로필 탭 | `12px` | `600` | 상태별 토큰 |
| `mono` | 로그 뷰 본문, `KeyRecorder` 단축키 입력 | `12px` | `400` | `text_primary` |

> **Qt 6 DPI 주의**: QSS에서는 `pt` 대신 `px`로 통일하고, `QApplication.setFont(QFont("Segoe UI", 9))`를 함께 지정해 QSS 미적용 시스템 다이얼로그에서도 크기가 튀지 않게 맞춘다.

### 2.3 간격·크기·모서리·테두리 체계

**4px 최소 단위, 8px 주 그리드**를 적용한다.

| 항목 | 값 | 적용 대상 |
|---|---|---|
| `space-1` | `4px` | 라벨↔입력창 최소 간격, 아이콘/점↔텍스트 간격 |
| `space-2` | `8px` | 인접 버튼 간격, 입력창↔`찾기`/`녹화` 버튼 간격, 체크박스 간격 |
| `space-3` | `12px` | 카드 내부 요소 간 세로 간격, 프로필 탭 내부 좌우 여백 |
| `space-4` | `16px` | 탭 콘텐츠 외부 마진, 좌우 카드 사이 간격, 카드 내부 패딩(기본) |
| `space-5` | `20px` | 주요 편집/설정 카드 내부 패딩 |
| `space-6` | `24px` | 카드 간 대형 섹션 간격 |
| `radius-xs` | `4px` | 체크박스 인디케이터, 진행 막대, 미니 뱃지 |
| `radius-sm` | `6px` | 입력창, 콤보박스, 스핀박스, 버튼, 프로필 탭 |
| `radius-md` | `8px` | 로그 뷰 박스, TFT 미리보기 프레임 |
| `radius-lg` | `12px` | 카드 컨테이너(`QFrame[card="true"]`) |
| `radius-pill` | `13px` | 높이 `26px` 상태 배지 (`height / 2`로 픽셀 명시) |
| `border-width` | `1px` / `2px` | 기본 테두리 `1px`, 활성 섹션 탭 언더라인·강조 포커스 `2px` |
| `control-height` | `32px` (주요 버튼 `34px`, 컴팩트 `28px`) | 입력창/콤보/스핀/보조 버튼 `32px`, 프로필 탭/`+` 버튼 `28px` |

---

## 3. 컴포넌트별 디자인 스펙

### 3.1 창 전체 레이아웃 (`MainWindow`)
- **기본 창 크기**: `960 × 600` (기존 `900 × 560`에서 여백 확보를 위해 소폭 확대), **최소 크기**: `860 × 540`.
- **구조**: 최상위 `QVBoxLayout` 마진 `0`, 간격 `0`.
  1. **상단 헤더 바** (`QFrame#topHeader`, 높이 `46px`, 배경 `bg_header`, 좌우 패딩 `16px`, 하단 `1px solid border_subtle`): 왼쪽 `ProfileTabs`, 오른쪽 `StatusBadge`.
  2. **섹션 탭 영역** (`QTabWidget#mainTabs`): 탭 바 배경 `bg_header`, 하단 `1px solid border_subtle`, 탭 바 좌측 여백 `16px`. 각 탭 페이지 컨테이너의 외부 마진은 `16px`.

### 3.2 프로필 탭 바 (`ProfileTabs`)
- 섹션 탭(언더라인형)과 시각적 계층을 완전히 분리하기 위해 **컴팩트한 칩(Chip)형 탭**으로 구성한다.
- 왼쪽에 `프로필` 마이크로 라벨(`11px`, `text_muted`, `600`, 우측 여백 `6px`)을 두어 이 줄의 역할을 명시한다.
- **탭 형태**: 높이 `28px`, `border-radius: 6px`, 탭 간 간격 `4px`.
  - 비활성 탭: 배경 `transparent` (호버 시 `bg_hover`), 테두리 `1px solid transparent`, 텍스트 `text_secondary`.
  - 활성 탭: 배경 `accent_soft`, 테두리 `1px solid accent_border`, 텍스트 `text_primary`, `font-weight: 600`.
- **닫기 버튼 (`×`)**:
  - Qt 기본 `setTabsClosable(True)`의 사각형 빨간/회색 아이콘 대신 `setTabsClosable(False)`로 두고, 각 탭 생성 시 `bar.setTabButton(i, QTabBar.RightSide, btn)`으로 `18×18` 투명 `QToolButton("×")`을 넣는다.
  - 기본: 배경 투명, 글자 `text_muted`. 호버: 배경 `danger_soft`, 글자 `danger_text`, `border-radius: 4px`.
  - 프로필이 1개뿐이면 닫기 버튼을 숨겨 오조작과 시각 노이즈를 줄인다.
- **`+` 추가 버튼**: `28×28` `QToolButton("+")`, `border-radius: 6px`, 기본 `border: 1px dashed border_strong` + `text_secondary`, 호버 시 `bg_hover` + `border-color: border_strong` + `text_primary`.
- **툴팁**: 각 탭에 `"더블클릭: 이름 변경 · 드래그: 순서 변경"` 툴팁 부여.

### 3.3 연결 상태 표시 (`StatusBadge`)
- `QFrame#statusBadge` 안에 점(`●`) + 상태 텍스트를 배치하거나, 동적 프로퍼티 `state` (`"connected"` / `"disconnected"`)를 가진 `QLabel#statusBadge` 하나로 구현한다.
- 높이 `26px`, `border-radius: 13px`, 좌우 패딩 `10px`, `12px SemiBold`.
- **연결됨 (`state="connected"`)**: `● USB 연결됨 · COM3` — 점 `#22C55E`, 텍스트 `success_text`(`#4ADE80`), 배경 `success_soft`, 테두리 `success_border`.
- **연결 안 됨 (`state="disconnected"`)**: `○ 연결 안 됨` — 점 `text_muted`, 텍스트 `text_secondary`, 배경 `bg_surface_2`, 테두리 `border_default`.
- `MainWindow.set_status(text, conn)`에서 `conn`이 비어 있지 않으면 `connected`, 비어 있으면 `disconnected`로 프로퍼티를 갱신한다.

### 3.4 섹션 탭 (`QTabWidget#mainTabs`)
- `tabs.setDocumentMode(True)` 유지, **언더라인 탭 스타일**:
  - 탭 높이 `38px`, 좌우 패딩 `14px`, 탭 간 간격 `4px`.
  - 비활성: 배경 투명, 텍스트 `text_secondary`, 하단 `2px solid transparent` (호버 시 텍스트 `text_primary`).
  - 활성: 배경 투명, 텍스트 `text_primary`, `font-weight: 600`, 하단 `2px solid accent_bright` (`#38BDF8`).
  - `QTabWidget::pane`: 상단 `1px solid border_subtle`, 나머지 테두리 없음, 배경 `bg_base`.

### 3.5 카드 패널 (`QFrame[card="true"]`)
- 기존 `QGroupBox`의 테두리 관통 제목을 폐기하고 `QFrame` + `setProperty("card", True)`로 대체한다.
- 배경 `bg_surface` (`#1B2028`), 테두리 `1px solid border_subtle`, `border-radius: 12px`, 내부 패딩 `16px~20px`.
- 카드 헤더: `QHBoxLayout` (좌: `title-card` `QLabel`, 우: 선택적 배지/상태) + 아래 `1px` 구분선(`QFrame` `HLine`, `background: border_subtle`, `max-height: 1px`).

### 3.6 동작 편집 패널 (`ActionEditor` & `ActionFields`)
- **라벨 상단 배치(Vertical Stack)로 전면 통일**: 기존 이중 `QFormLayout`(`ui.py:130, 197`)을 제거한다. 우측 패널 폭(약 360~400px)에서 라벨을 위에 두면 입력창 가로 폭이 넓어지고 정렬이 절대 어긋나지 않는다.
- **카드 헤더**: 좌측 `"동작 편집"` (`14px SemiBold`), 우측 입력 식별 배지 예: `KEY1`, `ENC CW` (`QLabel[badge="accent"]`, 고정폭 `12px SemiBold`, `accent_soft` 배경, `accent_bright` 글자, 패딩 `2px 8px`, `border-radius: 4px`).
- **필드 구성** (필드 간 간격 `14px`, 라벨↔입력창 간격 `6px`):
  1. `화면 이름` (`QLineEdit`, 우측 라벨 옆에 `"영문/숫자 최대 7자 · TFT 표시"` 보조 캡션 배치)
  2. `동작 종류` (`QComboBox`, 전체 폭)
  3. `내용` (`QStackedWidget` — 각 페이지: 단축키 입력+`녹화` 버튼+힌트 / 텍스트 `QPlainTextEdit` 높이 `84px` / 실행 경로+`찾기` 버튼 / 미디어 `QComboBox` / 없음 안내 배지)
- **`QStackedWidget` 높이 처리 개선**: `setFixedHeight(page.sizeHint().height())` 대신, 페이지 전환 시 현재 위젯만 `QSizePolicy(Expanding, Preferred)`, 나머지 비활성 페이지는 `QSizePolicy(Ignored, Ignored)`로 설정한 뒤 `stack.adjustSize()`를 호출하면 폰트/패딩이 달라져도 내용이 잘리지 않는다.
- **`KeyRecorder` 녹화 중 상태**:
  - `start()` 호출 시 `self.setProperty("recording", True)` + polish, `녹화` 버튼 텍스트를 `"대기 중..."`으로 전환(다시 누르거나 `Esc` 외부 클릭 시 취소 가능하도록 보강 권장).
  - 녹화 중 스타일: 테두리 `1.5px solid danger_hover` (`#EF4444`), 배경 `danger_soft`, placeholder `"원하는 키 조합을 누르세요..."`.
- **하단 액션 바**: `addStretch(1)` → `1px` 구분선(`border_subtle`) → 우측 정렬 `[ 테스트 실행 (secondary) ]` + `8px` + `[ 적용 (primary) ]`. 버튼 최소 폭 `92px`, 높이 `34px`.

### 3.7 입력창·콤보박스·스핀박스·체크박스
- **공통 규칙**: 높이 `32px`, 배경 `bg_input` (`#14181F`), 테두리 `1px solid border_default` (`#323B49`), `border-radius: 6px`, 좌우 패딩 `10px`.
  - Hover: `border-color: border_strong` (`#465266`).
  - Focus: `border: 1.5px solid accent_bright` (`#38BDF8`), `padding` 0.5px 보정 또는 `1px solid accent_bright` 유지로 텍스트 흔들림 방지(권장: **`1px solid #38BDF8`** + `background-color: #161C26`으로 흔들림 0).
- **외부 아이콘 없는 Qt 6 벡터 처리 전략 (중요)**:
  - 앱 시작 시 **`qapp.setStyle("Fusion")`**과 다크 `QPalette`를 반드시 먼저 적용한다. Windows 기본 `windowsvista` 스타일은 QSS를 부분 무시하거나 콤보박스·체크박스·탭을 구식으로 그린다.
  - `QComboBox`: `::drop-down`의 border만 제거(`border: none; width: 28px;`)하고 `::down-arrow`를 덮어쓰지 않으면 Fusion 엔진이 High-DPI 벡터 화살표를 `QPalette.ButtonText` 색으로 깔끔하게 그려준다.
  - `QCheckBox`: `::indicator`에 QSS `background/border`를 쓰면 기본 체크마크가 사라지므로, **방법 A(권장)**: `QPalette.Accent` / `QPalette.Highlight`를 `#0284C7`, `QPalette.Base`를 `#14181F`로 두고 `QCheckBox { spacing: 8px; }`만 QSS로 지정해 Fusion 벡터 체크마크를 유지하거나, **방법 B**: `QCheckBox::indicator:checked`에 `QPainter`로 런타임 생성한 체크 `QPixmap`을 `QIcon` 또는 임시 리소스로 적용한다. 본 스펙은 파일 의존성 없는 **방법 A**를 기본 권장한다.
  - `QSpinBox`: 최소 폭 `88px`, 높이 `32px`, `::up-button` / `::down-button` 폭 `20px` + `border-left: 1px solid border_subtle`.

### 3.8 버튼 계층 (4종 Variant)
Qt 동적 프로퍼티 `btn.setProperty("variant", "...")`로 구분하며, 버튼은 항상 내용 폭 기준(`QSizePolicy.Maximum` 또는 레이아웃 내 `addStretch()`)으로 배치해 불필요한 가로 팽창을 막는다.

| Variant | 용도 | 배경 (기본 / 호버 / 눌림) | 테두리 | 텍스트 | 최소 크기 |
|---|---|---|---|---|---|
| `primary` | 핵심 확정 액션 (`적용`, `보드로 전송`, `펌웨어 업데이트`) | `#0284C7` / `#0EA5E9` / `#0369A1` | `1px solid #0EA5E9` | `#FFFFFF` (`600`) | `min-width: 96px; height: 34px` |
| `secondary` (기본) | 보조 액션 (`테스트 실행`, `찾기`, `녹화`, `지금 대기화면 보기`) | `#232934` / `#2B3340` / `#1E242E` | `1px solid #323B49` | `#EEF2F7` (`600`) | `min-width: 72px; height: 32px` |
| `ghost` | 툴바/부가 액션 (`복사`, `지우기`, `+` 버튼) | `transparent` / `#2B3340` / `#1E242E` | `1px solid transparent` | `#A3AEBF` (호버 `#EEF2F7`) | `height: 28px` |
| `danger` | 파괴적 확인 액션(필요 시) | `#DC2626` / `#EF4444` / `#B91C1C` | `1px solid #EF4444` | `#FFFFFF` (`600`) | `min-width: 88px; height: 32px` |

- **Disabled 공통**: 배경 `#1B2028`, 테두리 `1px solid #262D38`, 텍스트 `#4D5768`.

### 3.9 진행 막대 (`QProgressBar`)
- **배치**: 액션 버튼 행과 분리된 **전용 하단 행**에 놓아 표시/숨김 시 버튼 폭이 절대 변하지 않게 한다.
- **스타일**: `setTextVisible(False)`, 높이 `8px`, `border-radius: 4px`, 트랙 `bg_input` + `1px solid border_subtle`, 채움(`::chunk`) `accent` (`#0EA5E9`), `border-radius: 3px`.
- 진행률 텍스트(예: `"전송 중... 42% (302 / 711 KB)"`)는 진행 막대 위 또는 아래 `result` 라벨에 표시한다.

### 3.10 로그 뷰 (`LogPage` / `log_view`)
- 기존 단독 `QPlainTextEdit`를 카드 컨테이너로 감싸고 상단 미니 툴바를 추가한다.
- **상단 바**: 좌측 `"실시간 통신 및 입력 로그 (최대 1,000줄)"` (`12px`, `text_muted`), 우측 `[ 복사 ]` `[ 지우기 ]` (`ghost` 버튼, `28px`).
- **본문 `QPlainTextEdit`**: 배경 `bg_input` (`#14181F`), 테두리 `1px solid border_subtle`, `border-radius: 8px`, 패딩 `10px`, 고정폭 폰트 `"Cascadia Mono", "Consolas", "Malgun Gothic"` `12px`, 텍스트 `#D5DDE8`, 다크 슬림 스크롤바(`8px`).

---

## 4. 키 설정 그래픽 (`app/device_view.py`) 개선안

`device_layout.json`의 mm 좌표계와 `image` 커스텀 배경 호환성을 100% 유지하면서, `QPainter` 렌더링을 다크 하드웨어 실물 톤으로 끌어올린다.

### 4.1 컬러 및 재질 팔레트 변경표

| 요소 | 현재 (`device_view.py`) | 개선안 | 구현 방식 (`QPainter`) |
|---|---|---|---|
| **케이스 그림자** | 없음 | 2겹 소프트 바닥 그림자 | 케이스 아래 `dy=+2px` (`rgba(0,0,0,0.32)`), `dy=+6px` (`rgba(0,0,0,0.16)`) 라운드 사각 |
| **케이스 바디** | 단색 `#2B2F36`, 테두리 `#1B1E23` | `#242A34` → `#1A1F27` 수직 그라데이션 + 외곽 `#0E1116` `1.5px` + 내부 상단 베벨 `rgba(255,255,255,0.06)` `1px` | `QLinearGradient` + `case.adjusted(1,1,-1,-1)` 1px 펜 |
| **키캡 베이스(스커트)** | `#B9BDC4` (밝은 회색) | `#151920` (어두운 스위치 웰) + `#232934` 측면 | 다크 PBT 실물감, 눈부심 제거 |
| **키캡 탑면 (기본)** | `#E9EBEE` (거의 흰색) | `#323A48` → `#29303C` 수직 그라데이션 + 상단 1px 하이라이트 `rgba(255,255,255,0.08)` | `QLinearGradient`, 텍스트 `#EEF2F7` (빈 값 `"-"`는 `#64748B`) |
| **키캡 (호버)** | 점선 `#0EA5E9.lighter(140)` | 탑면 `#3C4657`으로 밝아짐 + 외곽 `1.5px` 실선 `rgba(56, 189, 248, 0.55)` | 점선 제거, 자연스러운 하이라이트 |
| **키캡 (선택 `current`)** | 키캡 밀착 `3px #0EA5E9` | 외곽 `2px` 띄운 2겹 링: 바깥 `5px rgba(56,189,248,0.22)` + 안쪽 `2px #38BDF8`, 탑면 살짝 밝은 `#364050` | 글로우 느낌을 QPainter 2패스 펜으로 구현 |
| **키캡 (눌림 `flash`)** | `#0E7490` | `#0284C7` → `#0369A1`, 텍스트 `#FFFFFF`, 탑면 Y 오프셋 `+1.2*s` 하강 | 물리적 눌림 피드백 강화 |
| **노브 (엔코더)** | 단색 `#4B5563` / `#6B7280` | 외곽 `#13161C` 그림자 링 + 바디 `#2A313D` + 상판 `QRadialGradient` (`#454F61` → `#2C3340`, 중심 살짝 상단 오프셋) + `1px` 내부 림 `rgba(255,255,255,0.09)` | 알루미늄 아노다이징 다이얼 질감 |
| **노브 인디케이터** | `#D1D5DB` 직선 | 기본 `#CBD5E1`, 선택 시 `#38BDF8`, `RoundCap` | 상태 연동 |
| **좌측 엔코더 아크 (편집 가능)** | 기본 `#9CA3AF`, 선택=호버 `#0EA5E9` | **3상태 분리**: 기본 `#64748B`(라벨 `#94A3B8`) / 호버 `#7DD3FC` / 선택 `#38BDF8`(`+0.8px` 굵기, 라벨 `SemiBold`) / 눌림 `#0284C7` | 선택 vs 호버 명확 구분 |
| **아크 끝 화살표** | 원형 점(`drawEllipse`) | 아크 접선 방향의 **작은 삼각형 화살표(`QPolygonF`)** | 시계/반시계 회전 직관성 향상 |
| **우측 엔코더 (`fixed=true`)** | 고채도 보라 `#A78BFA` | 저채도 슬레이트 `#556073`(라벨 `#7A869A`), 눌림(프로필 전환 시)만 `#818CF8` 플래시 + 노브 위 소형 `PROFILE` 캡션(`#64748B`, `8~9px`) | 편집 불가 어포던스 정립 |
| **TFT 베젤/화면** | 베젤 `#111318`, 셀 `#202020` | 베젤 `#0D1016` + 1px 외곽선 `#2E3644`, 화면 `#06080C`, 셀 기본 `#1C222D` | 실제 LCD 모듈 느낌 |
| **TFT 선택 키 연동** | 없음 | `i == self.current`인 TFT 셀(0~5)에 **`1.2px #38BDF8` 테두리** 추가 | 키캡과 TFT 라벨의 1:1 대응 즉시 인지 |
| **TFT 연결 표시 색** | USB `#F59E0B` / BLE `#22C55E` | USB `#38BDF8` (또는 `#4ADE80`) / BLE `#4ADE80` / 미연결 `#64748B` | 상단 상태 배지와 시맨틱 일관성 유지 |

### 4.2 `DeviceView` 컨테이너 및 안내 문구
- `DeviceView`를 좌측 카드(`QFrame[card="true"]`) 안에 넣고, 카드 하단에 1줄 보조 캡션(`11.5px`, `text_muted`, 가운데 정렬)을 배치한다:
  - `"키 또는 왼쪽 엔코더(노브·회전)를 클릭해 편집 · 오른쪽 엔코더는 프로필 전환 전용"`
- `device_layout.json`에 `image` 경로가 지정된 경우에는 케이스 그라데이션·그림자를 생략하고 기존처럼 `drawPixmap`을 우선 그려 호환성을 유지한다.

---

## 5. 탭별 레이아웃 개선안 (ASCII 와이어프레임)

### 5.1 공통 상단 프레임 (`MainWindow`)

```text
+------------------------------------------------------------------------------------------------+
|  프로필  [ Default × ]  [ Profile 2 × ]  [ + ]                      ( ● USB 연결됨 · COM3 )    |  <- bg_header (46px)
+------------------------------------------------------------------------------------------------+
|   키 설정       대기화면       설정       로그                                                 |  <- bg_header (38px)
|  ═════════                                                                                     |  <- 2px #38BDF8 underline
+------------------------------------------------------------------------------------------------+
|                                                                                                |
|   (탭 본문 영역 — bg_base, 외부 마진 16px)                                                     |
|                                                                                                |
+------------------------------------------------------------------------------------------------+
```

### 5.2 탭 1: 키 설정 (`keys_tab`)
- 좌우 비율: `DeviceView` 카드 `stretch=11` (약 55%), `ActionEditor` 카드 `stretch=9` (약 45%, 최소 폭 `340px`), 사이 간격 `16px`.

```text
+--------------------------------------------------+  +------------------------------------------+
|  ┌────────────────────────────────────────────┐  |  |  동작 편집                     [ KEY1 ]  |
|  │                                            │  |  |  ──────────────────────────────────────  |
|  │    ( ◒ )   ┌──────────────┐   ( ◒ )        │  |  |                                          |
|  │    Mute    │Default    USB│   Home         │  |  |  화면 이름        영문/숫자 7자 · TFT 표시 |
|  │  ◀Vol- Vol+▶│[Copy][Past] │ ◀Prev Next▶    │  |  |  [ Copy                              ]  |
|  │            │[Prev][Play]  │  PROFILE       │  |  |                                          |
|  │            │    Ready     │                │  |  |  동작 종류                                |
|  │            └──────────────┘                │  |  |  [ 단축키                            ▼ ]  |
|  │                                            │  |  |                                          |
|  │        [ Copy ] [ Paste ] [ Undo ]         │  |  |  내용                                    |
|  │        [ Prev ] [ Play  ] [ Next ]         │  |  |  [ ctrl+c                    ] [ 녹화 ]  |
|  │                                            │  |  |  Ctrl+Shift+Esc, Win+L 같은 시스템       |
|  └────────────────────────────────────────────┘  |  |  단축키는 칸에 직접 입력하세요.          |
|                                                  |  |                                          |
|   키 또는 왼쪽 엔코더를 클릭해 편집 · 우측 고정   |  |  ──────────────────────────────────────  |
|                                                  |  |                 [ 테스트 실행 ] [ 적용 ] |
+--------------------------------------------------+  +------------------------------------------+
```

### 5.3 탭 2: 대기화면 (`IdlePage`)
- 좌측 설정 카드(`stretch=1`) + 우측 미리보기 카드(`고정 폭 360px`, `320×256` 2x TFT 포함), 간격 `16px`.
- 버튼은 고정/최소 폭으로 좌측 정렬(`addStretch()` 추가)하고, `QProgressBar`와 결과 메시지는 버튼 아래 **별도 행**에 배치한다.

```text
+---------------------------------------------------+  +-----------------------------------------+
|  대기화면 설정                                    |  |  TFT 미리보기 (160×128 · 2배 확대)      |
|  ───────────────────────────────────────────────  |  |  ─────────────────────────────────────  |
|                                                   |  |                                         |
|  이미지 / GIF 파일                                |  |  ┌───────────────────────────────────┐  |
|  [ C:\images\cat.gif                  ] [ 찾기 ]  |  |  │                                   │  |
|                                                   |  |  │                                   │  |
|  크기 맞춤                                        |  |  │             320 × 256             │  |
|  [ 맞춤 (전체가 보이게, 남는 부분 검정)      ▼ ]  |  |  │           (TFT 베젤 프레임)       │  |
|                                                   |  |  │                                   │  |
|  대기 전환 조건                                   |  |  │                                   │  |
|  [✓] 대기화면 사용   [  5 분 ↕ ] 동안 입력 없음   |  |  └───────────────────────────────────┘  |
|  [ ] 대기 중 첫 입력도 동작 실행 (끄면 깨우기만)  |  |                                         |
|                                                   |  |  24프레임 · 148KB · 128색              |
|  ───────────────────────────────────────────────  |  |  변환 후 보드 플래시에 저장됩니다.       |
|  [ 보드로 전송 ]  [ 지금 대기화면 보기 ]          |  |                                         |
|  ▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░  (전송 시 표시)     |  |                                         |
|  전송 완료                                        |  |                                         |
+---------------------------------------------------+  +-----------------------------------------+
```

### 5.4 탭 3: 설정 (`SettingsPage`)
- 단일 컬럼이지만 내용이 지나치게 좌우로 퍼지지 않도록 상단/하단 **2개의 명확한 카드**로 분리하고, 최대 폭을 제한(예: `max-width: 760px` 또는 카드 내 정돈된 패딩)해도 좋다.
- `펌웨어 업데이트` 버튼은 **좌측 정렬 고정 폭(`min-width: 148px`)**으로 변경하고, `QProgressBar`와 `result`는 별도 행에 둔다.

```text
+------------------------------------------------------------------------------------------------+
|  장치 및 동작                                                        [ 보드 펌웨어: v1.2.0 ]   |
|  ────────────────────────────────────────────────────────────────────────────────────────────  |
|  [✓] 엔코더 가속 사용                                                                          |
|      왼쪽 엔코더를 빠르게 돌리면 등록된 동작을 2~3회 연속 실행합니다.                          |
+------------------------------------------------------------------------------------------------+

+------------------------------------------------------------------------------------------------+
|  펌웨어 업데이트 (USB)                                                                         |
|  ────────────────────────────────────────────────────────────────────────────────────────────  |
|  PlatformIO로 빌드한 firmware.bin을 USB로 전송해 업데이트합니다.                               |
|  BOOT 버튼 조작은 필요 없으며, 실패 시 기존 펌웨어가 안전하게 유지됩니다.                      |
|                                                                                                |
|  펌웨어 파일 (.bin)                                                                            |
|  [ D:\Projects\macropad\firmware\.pio\build\esp32dev\firmware.bin                 ]  [ 찾기 ]  |
|  711,808 바이트 · 빌드 2026-12-01 22:18                                                        |
|                                                                                                |
|  ────────────────────────────────────────────────────────────────────────────────────────────  |
|  [ 펌웨어 업데이트 ]                                                                           |
|  ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░░░░░░░░░░░░  (전송 중일 때만 표시)                                |
|  전송 중... 52%                                                                                |
+------------------------------------------------------------------------------------------------+
```

### 5.5 탭 4: 로그 (`LogPage`)
- 카드 1개 구조: 상단 컴팩트 툴바 + 하단 전체를 채우는 다크 모노스페이스 로그 영역.

```text
+------------------------------------------------------------------------------------------------+
|  실시간 이벤트 및 보드 통신 로그 (최대 1,000줄)                           [ 복사 ]  [ 지우기 ]  |
|  ────────────────────────────────────────────────────────────────────────────────────────────  |
|  ┌──────────────────────────────────────────────────────────────────────────────────────────┐  |
|  │ 20:01:02 Macropad 앱 시작 (설정: C:\Users\...\Macropad\config.json)                      │  |
|  │ 20:01:02 USB 연결됨 (COM3)                                                               │  |
|  │ 20:01:03 보드 부팅 완료 (펌웨어 v1.2.0)                                                  │  |
|  │ 20:01:15 KEY1 (Copy) -> keys ctrl+c                                                      │  |
|  │                                                                                          │  |
|  └──────────────────────────────────────────────────────────────────────────────────────────┘  |
+------------------------------------------------------------------------------------------------+
```

---

## 6. 바로 옮겨 쓸 수 있는 QSS 및 PySide6 구현 가이드

### 6.1 앱 초기화 (`app/main.py` 또는 `app/theme.py`)

반드시 `MainWindow` 생성 전에 `Fusion` 스타일 + 다크 `QPalette` + 전역 QSS를 적용한다.

```python
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QWidget


def apply_theme(qapp: QApplication) -> None:
    qapp.setStyle("Fusion")
    qapp.setFont(QFont("Segoe UI", 9))

    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#12151A"))
    pal.setColor(QPalette.WindowText, QColor("#EEF2F7"))
    pal.setColor(QPalette.Base, QColor("#14181F"))
    pal.setColor(QPalette.AlternateBase, QColor("#1B2028"))
    pal.setColor(QPalette.ToolTipBase, QColor("#232934"))
    pal.setColor(QPalette.ToolTipText, QColor("#EEF2F7"))
    pal.setColor(QPalette.Text, QColor("#EEF2F7"))
    pal.setColor(QPalette.PlaceholderText, QColor("#707D91"))
    pal.setColor(QPalette.Button, QColor("#232934"))
    pal.setColor(QPalette.ButtonText, QColor("#EEF2F7"))
    pal.setColor(QPalette.Highlight, QColor("#0284C7"))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#4D5768"))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#4D5768"))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor("#4D5768"))
    qapp.setPalette(pal)

    qapp.setStyleSheet(DARK_QSS)


def set_prop(widget: QWidget, name: str, value) -> None:
    """동적 프로퍼티 변경 후 QSS를 즉시 다시 평가한다."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
```

### 6.2 전역 QSS 예시 조각 (`DARK_QSS`)

아래 QSS는 PySide6 Qt 6 + `Fusion` 기준으로 검증된 순수 Qt 스타일시트 문법만 사용한다.

```css
/* ===== 기본 전역 ===== */
* {
    font-family: "Segoe UI", "Malgun Gothic", sans-serif;
    outline: none;
}

QWidget {
    color: #EEF2F7;
    font-size: 13px;
}

MainWindow, QDialog, QMessageBox, QInputDialog {
    background-color: #12151A;
}

QLabel {
    background-color: transparent;
    color: #EEF2F7;
}

QLabel[role="card-title"] {
    font-size: 14px;
    font-weight: 600;
    color: #EEF2F7;
}

QLabel[role="field-label"] {
    font-size: 12px;
    font-weight: 600;
    color: #A3AEBF;
}

QLabel[role="secondary"] {
    font-size: 12.5px;
    color: #A3AEBF;
}

QLabel[role="muted"] {
    font-size: 12px;
    color: #707D91;
}

QLabel[role="section-prefix"] {
    font-size: 11px;
    font-weight: 600;
    color: #707D91;
    padding-right: 4px;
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
    color: #A3AEBF;
}

/* ===== 상단 헤더 & 프로필 탭 ===== */
QFrame#topHeader {
    background-color: #171B22;
    border: none;
    border-bottom: 1px solid #262D38;
}

QTabBar#profileTabBar {
    background-color: transparent;
    border: none;
}

QTabBar#profileTabBar::tab {
    background-color: transparent;
    color: #A3AEBF;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 10px;
    margin-right: 4px;
    min-height: 20px;
    font-size: 12.5px;
    font-weight: 500;
}

QTabBar#profileTabBar::tab:hover:!selected {
    background-color: #232934;
    color: #EEF2F7;
}

QTabBar#profileTabBar::tab:selected {
    background-color: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.38);
    color: #EEF2F7;
    font-weight: 600;
}

QToolButton#profileCloseBtn {
    background-color: transparent;
    color: #707D91;
    border: none;
    border-radius: 4px;
    font-size: 13px;
    font-weight: 600;
    min-width: 18px;
    max-width: 18px;
    min-height: 18px;
    max-height: 18px;
    padding: 0px;
}

QToolButton#profileCloseBtn:hover {
    background-color: rgba(239, 68, 68, 0.18);
    color: #F87171;
}

QToolButton#profileAddBtn {
    background-color: transparent;
    color: #A3AEBF;
    border: 1px dashed #465266;
    border-radius: 6px;
    font-size: 15px;
    font-weight: 600;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
    padding: 0px;
}

QToolButton#profileAddBtn:hover {
    background-color: #232934;
    border: 1px solid #465266;
    color: #EEF2F7;
}

/* ===== 연결 상태 배지 & 칩 배지 ===== */
QLabel#statusBadge {
    font-size: 12px;
    font-weight: 600;
    padding: 4px 11px;
    border-radius: 13px;
    min-height: 18px;
}

QLabel#statusBadge[state="connected"] {
    background-color: rgba(34, 197, 94, 0.14);
    border: 1px solid rgba(34, 197, 94, 0.34);
    color: #4ADE80;
}

QLabel#statusBadge[state="disconnected"] {
    background-color: #232934;
    border: 1px solid #323B49;
    color: #A3AEBF;
}

QLabel[badge="accent"] {
    background-color: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.36);
    border-radius: 5px;
    color: #38BDF8;
    font-family: "Cascadia Mono", "Consolas", "Malgun Gothic", monospace;
    font-size: 12px;
    font-weight: 600;
    padding: 2px 8px;
}

QLabel[badge="neutral"] {
    background-color: #232934;
    border: 1px solid #323B49;
    border-radius: 5px;
    color: #A3AEBF;
    font-family: "Cascadia Mono", "Consolas", "Malgun Gothic", monospace;
    font-size: 12px;
    padding: 2px 8px;
}

/* ===== 섹션 탭 (언더라인) ===== */
QTabWidget#mainTabs {
    background-color: #171B22;
}

QTabWidget#mainTabs::pane {
    background-color: #12151A;
    border: none;
    border-top: 1px solid #262D38;
}

QTabWidget#mainTabs::tab-bar {
    left: 16px;
}

QTabWidget#mainTabs > QTabBar {
    background-color: #171B22;
}

QTabWidget#mainTabs > QTabBar::tab {
    background-color: transparent;
    color: #A3AEBF;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 9px 14px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 500;
}

QTabWidget#mainTabs > QTabBar::tab:hover:!selected {
    color: #EEF2F7;
}

QTabWidget#mainTabs > QTabBar::tab:selected {
    color: #EEF2F7;
    font-weight: 600;
    border-bottom: 2px solid #38BDF8;
}

/* ===== 카드 & 구분선 ===== */
QFrame[card="true"] {
    background-color: #1B2028;
    border: 1px solid #262D38;
    border-radius: 12px;
}

QFrame[divider="true"] {
    background-color: #262D38;
    border: none;
    min-height: 1px;
    max-height: 1px;
}

/* ===== 입력 컨트롤 ===== */
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #14181F;
    color: #EEF2F7;
    border: 1px solid #323B49;
    border-radius: 6px;
    padding: 5px 10px;
    selection-background-color: #0284C7;
    selection-color: #FFFFFF;
}

QLineEdit, QComboBox, QSpinBox {
    min-height: 20px;  /* padding 포함 전체 약 32px */
}

QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover, QSpinBox:hover {
    border-color: #465266;
}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #38BDF8;
    background-color: #161C26;
}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {
    background-color: #171B22;
    border-color: #262D38;
    color: #4D5768;
}

/* KeyRecorder 녹화 대기 상태 */
QLineEdit[recording="true"] {
    background-color: rgba(239, 68, 68, 0.12);
    border: 1px solid #EF4444;
    color: #F87171;
}

QComboBox::drop-down {
    border: none;
    width: 26px;
}

QComboBox QAbstractItemView {
    background-color: #232934;
    color: #EEF2F7;
    border: 1px solid #323B49;
    border-radius: 6px;
    padding: 4px;
    selection-background-color: #0284C7;
    selection-color: #FFFFFF;
}

QSpinBox {
    padding-right: 24px;
}

QSpinBox::up-button, QSpinBox::down-button {
    width: 20px;
    border-left: 1px solid #262D38;
    background-color: #1B2028;
}

QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background-color: #2B3340;
}

QCheckBox {
    spacing: 8px;
    color: #EEF2F7;
    background-color: transparent;
}

QCheckBox:disabled {
    color: #4D5768;
}

/* ===== 버튼 계층 ===== */
QPushButton {
    background-color: #232934;
    color: #EEF2F7;
    border: 1px solid #323B49;
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 20px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #2B3340;
    border-color: #465266;
}

QPushButton:pressed {
    background-color: #1E242E;
}

QPushButton:disabled {
    background-color: #1B2028;
    border-color: #262D38;
    color: #4D5768;
}

QPushButton[variant="primary"] {
    background-color: #0284C7;
    border: 1px solid #0EA5E9;
    color: #FFFFFF;
    padding: 7px 16px;
}

QPushButton[variant="primary"]:hover {
    background-color: #0EA5E9;
    border-color: #38BDF8;
}

QPushButton[variant="primary"]:pressed {
    background-color: #0369A1;
    border-color: #0284C7;
}

QPushButton[variant="primary"]:disabled {
    background-color: #1E2936;
    border-color: #263242;
    color: #5B6B7F;
}

QPushButton[variant="ghost"] {
    background-color: transparent;
    border: 1px solid transparent;
    color: #A3AEBF;
    padding: 4px 10px;
    min-height: 18px;
    font-size: 12px;
}

QPushButton[variant="ghost"]:hover {
    background-color: #2B3340;
    color: #EEF2F7;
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

/* ===== 진행 막대 ===== */
QProgressBar {
    background-color: #14181F;
    border: 1px solid #262D38;
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
    text-align: center;
}

QProgressBar::chunk {
    background-color: #0EA5E9;
    border-radius: 3px;
}

/* ===== TFT 대기화면 미리보기 프레임 & 로그 뷰 ===== */
QLabel#tftPreview {
    background-color: #06080C;
    color: #707D91;
    border: 2px solid #2E3644;
    border-radius: 8px;
    font-size: 12px;
}

QPlainTextEdit#logView {
    background-color: #14181F;
    color: #D5DDE8;
    border: 1px solid #262D38;
    border-radius: 8px;
    padding: 8px;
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
    background-color: #323B49;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background-color: #465266;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}

/* ===== 트레이 메뉴 / 툴팁 / 다이얼로그 ===== */
QMenu {
    background-color: #1B2028;
    border: 1px solid #323B49;
    border-radius: 8px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 18px;
    border-radius: 4px;
    color: #EEF2F7;
}

QMenu::item:selected {
    background-color: #0284C7;
    color: #FFFFFF;
}

QMenu::item:disabled {
    color: #707D91;
}

QMenu::separator {
    height: 1px;
    background-color: #262D38;
    margin: 4px 8px;
}

QToolTip {
    background-color: #232934;
    color: #EEF2F7;
    border: 1px solid #323B49;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}
```

### 6.3 구현 시 코드 마이그레이션 체크리스트

1. **하드코딩 인라인 스타일 제거 (`app/ui.py`)**:
   - `keys_hint.setStyleSheet("color: gray")` (`ui.py:96`) → `setProperty("role", "muted")`
   - `fw_info.setStyleSheet("color: gray")` (`ui.py:297`) → `setProperty("role", "muted")`
   - `result.setStyleSheet("color: green" if ok else "color: red")` (`ui.py:373, 528`) → `set_prop(self.result, "state", "ok" if ok else "err")`
   - `preview.setStyleSheet("background: black; ...")` (`ui.py:408`) → `preview.setObjectName("tftPreview")`
   - `info.setStyleSheet("color: gray")` (`ui.py:410`) → `setProperty("role", "muted")`
2. **프로필 탭 커스텀 닫기 버튼 (`ProfileTabs.set_profiles`)**:
   - `self.bar.setTabsClosable(False)`로 바꾸고, 프로필이 2개 이상일 때만 각 탭에 `QToolButton("×")` (`objectName="profileCloseBtn"`)를 `setTabButton(i, QTabBar.RightSide, btn)`으로 부착한다. (드래그 이동 시 인덱스가 바뀔 수 있으므로 클릭 핸들러에서 `self.bar.tabAt(btn.pos())` 또는 버튼 참조로 현재 탭 인덱스를 조회한다.)
3. **버튼 가로 팽창 방지 (`IdlePage`, `SettingsPage`)**:
   - `btns` 레이아웃 끝마다 `btns.addStretch()`를 추가하고, `QProgressBar`는 `btns`가 아닌 다음 행(`QVBoxLayout`)에 배치한다.
4. **`DeviceView` 인터랙션 및 시각 보강 (`app/device_view.py`)**:
   - `_draw_encoder`에서 `self.current`와 `self.hover` 분기를 분리해 각각 다른 색/두께 적용.
   - 아크 끝 원형 점(`drawEllipse`)을 접선 방향 `QPolygonF` 삼각형 화살표로 교체.
   - `_draw_screen`의 6개 키 셀 루프에서 `if i == self.current:` 조건으로 `1.2px #38BDF8` 테두리 추가.
5. **시각 검증**:
   - 수정 후 4개 탭(`키 설정`, `대기화면`, `설정`, `로그`) + 연결됨/연결 안 됨 상태 + `KeyRecorder` 녹화 중 상태 + 전송 중(`QProgressBar` 표시) 상태를 캡처해 텍스트 대비, 버튼 정렬, 탭 계층 분리를 확인한다.
