"""앱 테마: Fusion 스타일 + 다크 팔레트 + 전역 QSS (docs/ui-design-spec-v2.md 기준)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

# 색 토큰 (QPainter 그래픽에서도 사용)
T = {
    "bg_base": "#0D0E10", "bg_titlebar": "#111215", "bg_header": "#14161A", "bg_surface": "#15171B",
    "bg_surface_2": "#1D2026", "bg_input": "#0F1114", "bg_hover": "#252830", "border_window": "#262930",
    "border_subtle": "#202329", "border_default": "#2C303A", "border_strong": "#3F4552",
    "text_primary": "#F2F4F7", "text_secondary": "#9CA3AF", "text_muted": "#666D7A", "text_disabled": "#464B56",
    "accent": "#00C2E0", "accent_hover": "#22D6F2", "accent_pressed": "#009EB8", "accent_text_on": "#090B0E",
    "accent_bright": "#22D3EE", "success": "#22C55E", "success_text": "#4ADE80", "warning": "#F59E0B",
    "danger": "#DC2626", "danger_text": "#F87171",
}

DARK_QSS = r"""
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

QLabel#brandSymbol {
    background-color: transparent;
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
    padding: 2px 12px 0px 12px;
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
    padding: 2px 8px 2px 10px;
    margin-right: 4px;
    min-width: 48px;
    max-width: 136px;
    min-height: 22px;
    max-height: 22px;
    font-size: 12px;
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
    background-color: #1D2026;
    border: 1px solid #262930;
    border-radius: 4px;
    min-width: 20px;
    max-width: 20px;
    min-height: 24px;
    max-height: 24px;
}

QTabBar#profileTabBar QToolButton:hover {
    background-color: #252830;
}

QTabBar#profileTabBar QToolButton#profileCloseBtn {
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

QTabBar#profileTabBar QToolButton#profileCloseBtn:hover {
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

QToolButton#profileListBtn {
    background-color: transparent;
    color: #9CA3AF;
    border: 1px solid #3F4552;
    border-radius: 6px;
    font-size: 11px;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
    padding: 0px;
}

QToolButton#profileListBtn:hover {
    background-color: #1D2026;
    color: #F2F4F7;
}

QToolButton#profileListBtn::menu-indicator {
    image: none;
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
    background-color: rgba(34, 197, 94, 0.08);
    border: 1px solid rgba(34, 197, 94, 0.22);
    color: #D1D5DB;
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

QCheckBox::indicator:disabled {
    background-color: #121418;
    border-color: #262930;
}

QCheckBox::indicator:checked:disabled {
    background-color: #1E3138;
    border-color: #253D46;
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

QPushButton[variant="success"] {
    background-color: #16A34A;
    border: 1px solid #22C55E;
    color: #FFFFFF;
    padding: 7px 18px;
    font-weight: 700;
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
    border: 1px solid #090A0D;
    border-radius: 8px;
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

/* ===== 구현 보조 규칙 ===== */
QLabel[badge="profile"] {
    background-color: #1D2026; border: 1px solid #2C303A; border-radius: 4px;
    color: #666D7A; font-size: 11px; font-weight: 600; padding: 1px 6px;
}
QLabel#stageHint { font-size: 12px; color: #666D7A; padding-top: 4px; }
QTabBar#profileTabBar QToolButton::left-arrow { image: url(%ARROW_LEFT%); width: 6px; height: 10px; }
QTabBar#profileTabBar QToolButton::right-arrow { image: url(%ARROW_RIGHT%); width: 6px; height: 10px; }
QWidget#settingsColumn { background-color: transparent; }
QFrame#windowFrame[native="true"] { border: none; }
QFrame#tftBezel { background-color: #1B1E25; border: 1px solid #2A2E38; border-radius: 10px; }
QFrame#toast {
    background-color: #1D2026;
    border: 1px solid #3F4552;
    border-radius: 8px;
}
QFrame#toast QPushButton[variant="ghost"] { color: #22D3EE; }

/* ===== 동작 라이브러리 (좌측 패널) ===== */
QFrame#libraryPanel {
    background-color: #111215;
    border: none;
    border-right: 1px solid #202329;
}
QTreeWidget#libraryTree {
    color: #D1D5DB;
    background-color: transparent;
    border: none;
    outline: none;
    font-size: 13px;
}
QTreeWidget#libraryTree::item {
    padding: 6px 12px 6px 8px;
    border-radius: 6px;
}
QTreeWidget#libraryTree::item:hover {
    background-color: #1D2026;
    color: #F2F4F7;
}
QTreeWidget#libraryTree::item:selected {
    background-color: rgba(0, 194, 224, 0.12);
    color: #F2F4F7;
}
QPushButton[role="segment"]:disabled { color: #464B56; }
QTreeWidget#libraryTree::branch { background: transparent; image: none; border: none; }

/* ===== 매크로 탭 ===== */
QFrame#macroListPanel {
    background-color: #111215;
    border: none;
    border-right: 1px solid #202329;
}
QListWidget#macroList, QListWidget#stepList {
    background-color: transparent;
    border: none;
    outline: none;
    font-size: 13px;
}
QListWidget#stepList {
    background-color: #0F1114;
    border: 1px solid #2C303A;
    border-radius: 6px;
    padding: 4px;
}
QListWidget#macroList::item, QListWidget#stepList::item {
    padding: 6px 10px;
    border-radius: 6px;
    color: #D1D5DB;
}
QListWidget#macroList::item:hover, QListWidget#stepList::item:hover { background-color: #1D2026; }
QListWidget#macroList::item:selected, QListWidget#stepList::item:selected {
    background-color: rgba(0, 194, 224, 0.12);
    color: #F2F4F7;
}
QFrame#stepCard {
    background-color: #15171B;
    border: 1px solid #202329;
    border-radius: 6px;
}
QLabel#macroFooter { font-size: 11.5px; }
QToolButton#addStepBtn {
    background-color: #1D2026;
    color: #F2F4F7;
    border: 1px solid #2C303A;
    border-radius: 6px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
}
QToolButton#addStepBtn:hover { background-color: #252830; border-color: #3F4552; }
QToolButton#addStepBtn::menu-indicator { image: none; width: 0px; }

/* ===== 인스펙터 세그먼트 (동작 / TFT 표시) ===== */
QFrame#segment {
    background-color: #0F1114;
    border: 1px solid #2C303A;
    border-radius: 8px;
}
QPushButton[role="segment"] {
    background-color: transparent;
    border: none;
    border-radius: 6px;
    color: #9CA3AF;
    padding: 5px 12px;
    min-height: 18px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton[role="segment"]:hover:!checked { color: #F2F4F7; }
QPushButton[role="segment"]:checked { background-color: #252830; color: #F2F4F7; }

/* ===== TFT 아이콘 편집 ===== */
QLabel#iconPreview {
    background-color: #050608;
    border: 1px solid #2A2E38;
    border-radius: 8px;
}
QToolButton#iconChoice {
    background-color: #181B20;
    border: 1px solid #262930;
    border-radius: 6px;
}
QToolButton#iconChoice:hover { background-color: #23272F; border-color: #3F4552; }
QToolButton#iconChoice:focus { border-color: #22D3EE; }
QToolButton#iconChoice[current="true"] { background-color: rgba(0, 194, 224, 0.16); border-color: #22D3EE; }

QToolButton#profileColorBtn {
    background-color: transparent;
    color: #9CA3AF;
    border: 1px solid #3F4552;
    border-radius: 6px;
    font-size: 12px;
    min-height: 26px;
    max-height: 26px;
    padding: 0px 10px 0px 8px;
}
QToolButton#profileColorBtn:hover { background-color: #1D2026; color: #F2F4F7; }

QPushButton#swatch {
    min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px;
    border: 1px solid #3F4552;
    border-radius: 6px;
    padding: 0px;
}
QPushButton#swatch:hover { border-color: #22D3EE; }
QPushButton#swatch:disabled { border-color: #202329; }
QScrollArea#plainScroll, QScrollArea#plainScroll > QWidget > QWidget { background: transparent; }
QSlider::groove:horizontal {
    height: 4px;
    background-color: #2C303A;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background-color: #00C2E0; border-radius: 2px; }
QSlider::sub-page:horizontal:disabled { background-color: #3F4552; }
QSlider::handle:horizontal {
    background-color: #F2F4F7;
    width: 14px;
    height: 14px;
    margin: -5px 0px;
    border-radius: 7px;
}
QSlider::handle:horizontal:disabled { background-color: #464B56; }
"""


def _icons() -> dict[str, str]:
    """QSS용 작은 아이콘을 QPainter로 그려 임시 PNG로 저장 (외부 이미지 파일 없이)."""
    d = Path(tempfile.gettempdir()) / "macropad_ui"
    d.mkdir(exist_ok=True)
    out = {}

    def make(name, w, h, draw):
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        draw(p)
        p.end()
        path = d / f"{name}.png"
        pm.save(str(path))
        out[name] = path.as_posix()

    def tri(points, color):
        def f(p):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        return f

    make("ARROW_DOWN", 20, 12, tri([(2, 2), (18, 2), (10, 11)], T["text_secondary"]))
    make("ARROW_UP", 20, 12, tri([(2, 10), (18, 10), (10, 1)], T["text_secondary"]))
    make("ARROW_LEFT", 12, 20, tri([(10, 2), (10, 18), (1, 10)], T["text_secondary"]))
    make("ARROW_RIGHT", 12, 20, tri([(2, 2), (2, 18), (11, 10)], T["text_secondary"]))

    def check(p):
        pen = QPen(QColor(T["accent_text_on"]), 3.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawPolyline(QPolygonF([QPointF(7, 16.5), QPointF(13, 22), QPointF(25, 9)]))
    make("CHECK", 32, 32, check)
    return out


def apply_theme(qapp: QApplication) -> None:
    qapp.setStyle("Fusion")
    qapp.setFont(QFont("Segoe UI", 9))
    pal = QPalette()
    for role, key in ((QPalette.Window, "bg_base"), (QPalette.WindowText, "text_primary"),
                      (QPalette.Base, "bg_input"), (QPalette.AlternateBase, "bg_surface"),
                      (QPalette.ToolTipBase, "bg_surface_2"), (QPalette.ToolTipText, "text_primary"),
                      (QPalette.Text, "text_primary"), (QPalette.PlaceholderText, "text_muted"),
                      (QPalette.Button, "bg_surface_2"), (QPalette.ButtonText, "text_primary"),
                      (QPalette.Highlight, "accent"), (QPalette.Accent, "accent")):
        pal.setColor(role, QColor(T[key]))
    pal.setColor(QPalette.HighlightedText, QColor(T["accent_text_on"]))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        pal.setColor(QPalette.Disabled, role, QColor(T["text_disabled"]))
    qapp.setPalette(pal)
    qss = DARK_QSS
    for name, path in _icons().items():
        qss = qss.replace(f"%{name}%", path)
    qapp.setStyleSheet(qss)


def set_prop(widget: QWidget, name: str, value) -> None:
    """동적 프로퍼티를 바꾸고 QSS를 즉시 다시 적용한다."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
