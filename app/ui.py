"""설정 창: 키 그리드 + 동작 편집 패널."""

from __future__ import annotations

import copy
import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QPointF, QRectF, QRegularExpression, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QIcon, QKeyEvent, QMovie, QPainter, QPainterPath, QPen,
                           QPixmap, QRegularExpressionValidator)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog, QMenu,
                               QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSlider,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QStackedWidget, QTabBar, QToolButton,
                               QProgressBar, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from . import actions, config, glyphs, imagestore, keyicon, media
from .device_view import DeviceView
from .library import LibraryPanel
from .theme import set_prop
from .titlebar import EdgeResizer, TitleBar, WindowButton, apply_win11_frame, toggle_maximize

ACTION_TYPES = [("keys", "단축키"), ("text", "텍스트 입력"), ("run", "프로그램/파일/URL 실행"),
                ("media", "미디어 키"), ("macro", "매크로"), ("none", "없음")]
MACRO_NAMES: dict[str, str] = {}  # 매크로 id -> 이름 (콜아웃 요약용, MainWindow가 갱신)
MEDIA_NAMES = [("vol_up", "볼륨 업"), ("vol_down", "볼륨 다운"), ("mute", "음소거"),
               ("play_pause", "재생/일시정지"), ("next", "다음 곡"), ("prev", "이전 곡"),
               ("stop", "정지")]

# Qt 키 → actions.KEYS 이름
_QT_KEYS = {
    Qt.Key_Return: "enter", Qt.Key_Enter: "enter", Qt.Key_Escape: "esc", Qt.Key_Tab: "tab",
    Qt.Key_Backspace: "backspace", Qt.Key_Space: "space", Qt.Key_Delete: "delete",
    Qt.Key_Insert: "insert", Qt.Key_Home: "home", Qt.Key_End: "end", Qt.Key_PageUp: "pageup",
    Qt.Key_PageDown: "pagedown", Qt.Key_Up: "up", Qt.Key_Down: "down", Qt.Key_Left: "left",
    Qt.Key_Right: "right", Qt.Key_Print: "printscreen",
}
_QT_KEYS.update({getattr(Qt, f"Key_F{i}"): f"f{i}" for i in range(1, 25)})
_QT_KEYS.update({getattr(Qt, f"Key_{c}"): c.lower() for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
_QT_KEYS.update({getattr(Qt, f"Key_{d}"): str(d) for d in range(10)})
_QT_KEYS.update({Qt.Key_Equal: "plus", Qt.Key_Plus: "plus", Qt.Key_Minus: "minus", Qt.Key_Underscore: "minus",
                 Qt.Key_Period: "period", Qt.Key_Greater: "period", Qt.Key_Comma: "comma", Qt.Key_Less: "comma",
                 Qt.Key_Semicolon: "semicolon", Qt.Key_Colon: "semicolon", Qt.Key_Slash: "slash",
                 Qt.Key_Question: "slash", Qt.Key_QuoteLeft: "backquote", Qt.Key_AsciiTilde: "backquote",
                 Qt.Key_BracketLeft: "lbracket", Qt.Key_BraceLeft: "lbracket", Qt.Key_Backslash: "backslash",
                 Qt.Key_Bar: "backslash", Qt.Key_BracketRight: "rbracket", Qt.Key_BraceRight: "rbracket",
                 Qt.Key_Apostrophe: "quote", Qt.Key_QuoteDbl: "quote"})
_MOD_KEYS = {Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta}
HINT = "예: ctrl+shift+p  (녹화 또는 직접 입력, 시스템 단축키는 직접 입력)"


def label(text: str, role: str | None = None, word_wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if role:
        lb.setProperty("role", role)
    lb.setWordWrap(word_wrap)
    return lb


def divider() -> QFrame:
    d = QFrame()
    d.setProperty("divider", True)
    return d


def card(title: str | None = None, badge: QLabel | None = None, margins: int = 20) -> tuple[QFrame, QVBoxLayout]:
    """카드 컨테이너(제목 + 구분선). 반환: (카드, 본문 레이아웃)."""
    f = QFrame()
    f.setProperty("card", True)
    lay = QVBoxLayout(f)
    lay.setContentsMargins(margins, margins - 2, margins, margins)
    lay.setSpacing(12)
    if title is not None:
        head = QHBoxLayout()
        head.addWidget(label(title, "card-title"))
        head.addStretch()
        if badge is not None:
            head.addWidget(badge)
        lay.addLayout(head)
        lay.addWidget(divider())
    return f, lay


def field(title: str, widget, hint: str | None = None) -> QVBoxLayout:
    """라벨(위) + 입력(아래) 묶음."""
    v = QVBoxLayout()
    v.setSpacing(6)
    head = QHBoxLayout()
    head.addWidget(label(title, "field-label"))
    if hint:
        head.addStretch()
        head.addWidget(label(hint, "muted"))
    v.addLayout(head)
    if isinstance(widget, QHBoxLayout):
        v.addLayout(widget)
    else:
        v.addWidget(widget)
    return v


def vdivider() -> QFrame:
    d = QFrame()
    d.setProperty("vdivider", True)
    return d


def panel_head(title: str, badge: QLabel | None = None) -> QHBoxLayout:
    head = QHBoxLayout()
    t = label(title, "card-title")
    t.setMinimumHeight(26)
    head.addWidget(t)
    head.addStretch()
    if badge is not None:
        head.addWidget(badge)
    return head


def action_summary(inp: dict | None) -> str:
    """콜아웃 2행에 보여 줄 짧은 동작 요약. 동작이 없으면 빈 문자열."""
    act = (inp or {}).get("action") or {}
    t, v = act.get("type", "none"), str(act.get("value", ""))
    if t == "keys":
        return v
    if t == "text":
        return '"' + v.replace("\n", " ").strip() + '"' if v.strip() else ""
    if t == "run":
        name = v.strip().strip('"').replace("\\", "/").rstrip("/").split("/")[-1]
        return name or v
    if t == "media":
        return dict(MEDIA_NAMES).get(v, v)
    if t == "macro":
        return "매크로 · " + MACRO_NAMES.get(v, "(삭제됨)")
    return ""


def variant(btn: QPushButton, v: str, min_w: int | None = None) -> QPushButton:
    btn.setProperty("variant", v)
    btn.setCursor(Qt.PointingHandCursor)
    if min_w:
        btn.setMinimumWidth(min_w)
    btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return btn


class KeyRecorder(QLineEdit):
    """녹화 중에 누른 키 조합을 'ctrl+shift+p' 형식으로 입력한다.

    Qt의 문자 키 값 대신 Windows 가상 키 코드(VK)로 읽는다. 그래서 한/영 상태(한글 입력 중),
    Shift로 바뀌는 기호(ctrl+shift+1 -> '!'), 넘버패드 키와 관계없이 같은 이름으로 녹화된다.
    """

    recording_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.recording = False
        self.setProperty("mono", True)
        self.setAttribute(Qt.WA_InputMethodEnabled, False)  # 단축키 이름은 영문: 한글 입력기 끔
        self.setPlaceholderText(HINT)
        self.setToolTip("Ctrl+Shift+Esc, Win+L 같은 Windows 시스템 단축키는 녹화되지 않습니다. "
                        "이 칸에 직접 입력하세요 (예: ctrl+shift+esc).")

    def start(self) -> None:
        if self.recording:  # 다시 누르면 취소
            self._set_recording(False)
            return
        self._set_recording(True)
        self.setText("")
        self.setFocus()

    def _set_recording(self, on: bool) -> None:
        self.recording = on
        self.setPlaceholderText("원하는 키 조합을 누르세요... (취소: 녹화 버튼 다시 누르기)" if on else HINT)
        set_prop(self, "recording", on)
        self.recording_changed.emit(on)

    def focusOutEvent(self, e) -> None:
        if self.recording:
            self._set_recording(False)
        super().focusOutEvent(e)

    @staticmethod
    def _mods(e: QKeyEvent) -> list[str]:
        m = e.modifiers()
        out = []
        if m & Qt.ControlModifier:
            out.append("ctrl")
        if m & Qt.ShiftModifier:
            out.append("shift")
        if m & Qt.AltModifier:
            out.append("alt")
        if m & Qt.MetaModifier:
            out.append("win")
        return out

    def _key_name(self, e: QKeyEvent) -> str | None:
        vk = e.nativeVirtualKey()
        if vk:
            return actions.VK_NAMES.get(vk)
        return _QT_KEYS.get(e.key())  # VK를 모르는 환경(테스트 등)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if not self.recording:
            return super().keyPressEvent(e)
        vk = e.nativeVirtualKey()
        if e.key() in _MOD_KEYS or vk in actions.MOD_VKS:
            # 누르고 있는 수식키를 바로 보여 준다 (방금 누른 수식키는 아직 modifiers에 없을 수 있음)
            mods = self._mods(e)
            just = actions.MOD_VKS.get(vk)
            if just and just not in mods:
                mods = [m for m in ("ctrl", "shift", "alt", "win") if m in mods or m == just]
            self.setPlaceholderText("+".join(mods) + " + ..." if mods else "원하는 키 조합을 누르세요...")
            return
        name = self._key_name(e)
        if not name:
            self.setPlaceholderText("이 키는 녹화할 수 없습니다. 다른 키를 누르거나 직접 입력하세요.")
            return
        self.setText("+".join(self._mods(e) + [name]))
        self._set_recording(False)

    def keyReleaseEvent(self, e: QKeyEvent) -> None:
        if self.recording and (e.key() in _MOD_KEYS or e.nativeVirtualKey() in actions.MOD_VKS):
            mods = [m for m in self._mods(e)]
            self.setPlaceholderText("+".join(mods) + " + ..." if mods else "원하는 키 조합을 누르세요...")
            return
        super().keyReleaseEvent(e)


class ActionFields(QWidget):
    """동작 하나(종류 + 내용)를 편집하는 위젯. 바뀔 때마다 changed (불러오는 중에는 보내지 않음)."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._loading = False
        self.type = QComboBox()
        for key, name in ACTION_TYPES:
            self.type.addItem(name, key)

        self.keys = KeyRecorder()
        rec = variant(QPushButton("녹화"), "secondary", 72)
        rec.clicked.connect(self.keys.start)
        self.keys.recording_changed.connect(lambda on: (rec.setText("취소" if on else "녹화"),
                                                        set_prop(rec, "recording", on)))
        keys_row = QHBoxLayout()
        keys_row.setSpacing(8)
        keys_row.addWidget(self.keys, 1)
        keys_row.addWidget(rec)
        keys_hint = label("Ctrl+Shift+Esc, Win+L 같은 Windows 시스템 단축키는 녹화되지 않습니다. "
                          "칸에 직접 입력하세요 (예: ctrl+shift+esc, win+l).", "muted", True)
        keys_page = QWidget()
        kl = QVBoxLayout(keys_page)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(6)
        kl.addLayout(keys_row)
        kl.addWidget(keys_hint)
        kl.addStretch(1)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("입력할 텍스트 (한글 가능)")
        self.text.setFixedHeight(84)

        self.run = QLineEdit()
        self.run.setPlaceholderText(r'예: notepad.exe  /  https://github.com  /  "C:\경로\a.exe" --옵션')
        browse = variant(QPushButton("찾기"), "secondary", 72)
        browse.clicked.connect(self._browse)
        run_page = QWidget()
        rl = QHBoxLayout(run_page)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        rl.addWidget(self.run)
        rl.addWidget(browse)

        self.media = QComboBox()
        for key, name in MEDIA_NAMES:
            self.media.addItem(name, key)

        self.macro = QComboBox()
        macro_page = QWidget()
        mpl = QVBoxLayout(macro_page)
        mpl.setContentsMargins(0, 0, 0, 0)
        mpl.setSpacing(6)
        mpl.addWidget(self.macro)
        self.macro_hint = label("매크로는 상단 [매크로] 탭에서 만들고 편집합니다.", "muted", True)
        mpl.addWidget(self.macro_hint)
        mpl.addStretch(1)

        self.stack = QStackedWidget()
        def top(w: QWidget) -> QWidget:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.addWidget(w, 0, Qt.AlignTop)
            return box

        self.pages = {"keys": keys_page, "text": top(self.text), "run": top(run_page), "media": top(self.media),
                      "macro": macro_page, "none": top(label("이 입력에는 동작이 없습니다.", "muted"))}
        for w in self.pages.values():
            self.stack.addWidget(w)
        self.type.currentIndexChanged.connect(self._page_changed)
        for sig in (self.type.currentIndexChanged, self.keys.textChanged, self.text.textChanged,
                    self.run.textChanged, self.media.currentIndexChanged, self.macro.currentIndexChanged):
            sig.connect(self._emit)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addLayout(field("동작 종류", self.type))
        lay.addLayout(field("내용", self.stack))
        lay.addStretch(1)

    def _page_changed(self) -> None:
        page = self.pages[self.type.currentData()]
        for w in self.pages.values():  # 현재 페이지만 크기를 차지 (잘림 없이 높이 맞춤)
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred) if w is page else \
                w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        # 텍스트 칸의 고정 높이가 다른 페이지(콤보박스 등)를 늘리지 않도록 현재일 때만 적용
        self.text.setMinimumHeight(84 if page is self.text else 0)
        self.text.setMaximumHeight(84 if page is self.text else 0)
        self.stack.setCurrentWidget(page)
        self.stack.adjustSize()
        self.stack.updateGeometry()
        self.updateGeometry()

    def _emit(self, *_) -> None:
        if not self._loading:
            self.changed.emit()

    def set_action(self, act: dict | None) -> None:
        self._loading = True
        try:
            self._set_action(act)
        finally:
            self._loading = False

    def _set_action(self, act: dict | None) -> None:
        act = act or {"type": "none", "value": ""}
        t, v = act.get("type", "none"), act.get("value", "")
        self.type.setCurrentIndex(max(0, self.type.findData(t)))
        self.keys.setText(v if t == "keys" else "")
        self.text.setPlainText(v if t == "text" else "")
        self.run.setText(v if t == "run" else "")
        self.media.setCurrentIndex(max(0, self.media.findData(v if t == "media" else "vol_up")))
        self.macro.setCurrentIndex(max(0, self.macro.findData(v)) if t == "macro" else 0)
        self._page_changed()

    def set_macros(self, macros: list[dict]) -> None:
        """매크로 목록이 바뀌면 선택지를 다시 채운다 (선택 유지)."""
        cur = self.macro.currentData()
        self._loading = True
        self.macro.blockSignals(True)
        self.macro.clear()
        for m in macros:
            self.macro.addItem(f"{m['name']}  ({len(m['steps'])}단계)", m["id"])
        self.macro.setCurrentIndex(max(0, self.macro.findData(cur)))
        self.macro.blockSignals(False)
        self._loading = False
        self.macro.setEnabled(bool(macros))
        self.macro_hint.setText("매크로는 상단 [매크로] 탭에서 만들고 편집합니다." if macros
                                else "아직 매크로가 없습니다. 상단 [매크로] 탭에서 먼저 만드세요.")

    def action(self) -> dict:
        t = self.type.currentData()
        v = {"keys": self.keys.text().strip(), "text": self.text.toPlainText(),
             "run": self.run.text().strip(), "media": self.media.currentData(),
             "macro": self.macro.currentData() or "", "none": ""}[t]
        return {"type": t, "value": v}

    @staticmethod
    def validate(act: dict) -> str | None:
        if act["type"] == "keys":
            if not act["value"]:
                return "단축키를 입력하세요."
            if act["value"].rstrip().endswith("+"):
                return "단축키를 끝까지 입력하세요 (예: ctrl+shift+s)."
            try:
                actions.parse_keys(act["value"])
            except ValueError as e:
                return str(e)
        if act["type"] in ("text", "run") and not act["value"]:
            return "내용을 입력하세요."
        if act["type"] == "macro" and not act["value"]:
            return "매크로를 선택하세요. 매크로는 상단 [매크로] 탭에서 만듭니다."
        return None

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "실행할 파일 선택")
        if path:
            self.run.setText(f'"{path}"' if " " in path else path)


class ColorButton(QPushButton):
    """색 견본 버튼. 클릭하면 색 선택 창."""

    color_changed = Signal(str)

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        self.setObjectName("swatch")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(26, 26)
        self.clicked.connect(self._pick)
        self.set_color("#FFFFFF")

    def set_color(self, c: str) -> None:
        self.color = QColor(c).name().upper()
        self._restyle()
        self.setToolTip(f"{self.title}: {self.color}")

    def _restyle(self) -> None:
        shown = self.color if self.isEnabled() else QColor(self.color).darker(260).name()
        self.setStyleSheet(f"QPushButton#swatch {{ background-color: {shown}; }}")

    def changeEvent(self, e) -> None:
        if e.type() == QEvent.EnabledChange:
            self._restyle()
        super().changeEvent(e)

    def _pick(self) -> None:
        c = QColorDialog.getColor(QColor(self.color), self, self.title)
        if c.isValid():
            self.set_color(c.name())
            self.color_changed.emit(self.color)


class IconPicker(QDialog):
    """키 이름 위에 넣을 기본 아이콘 고르기. 고르면 바로 닫힌다."""

    COLS = 9

    def __init__(self, parent: QWidget, current: str, auto_name: str | None, color: QColor) -> None:
        super().__init__(parent)
        self.setWindowTitle("아이콘 선택")
        self.choice: str | None = None
        self.search = QLineEdit()
        self.search.setPlaceholderText("검색 (예: 저장, 마이크, mail)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        auto = variant(QPushButton(" 자동으로 고르기" + (f" ({glyphs.KO[auto_name]})" if auto_name else "")), "secondary")
        if auto_name:
            auto.setIcon(QIcon(glyphs.pixmap(auto_name, color.name(), 48)))
        auto.setToolTip("키에 넣은 동작에 맞는 아이콘을 앱이 고릅니다. 동작을 바꾸면 아이콘도 바뀝니다.")
        auto.clicked.connect(lambda: self._pick("auto"))
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.search, 1)
        top.addWidget(auto)

        holder = QWidget()
        self.grid = QGridLayout(holder)
        self.grid.setContentsMargins(0, 0, 8, 0)
        self.grid.setSpacing(6)
        self.buttons: list[tuple[str, str, QToolButton]] = []
        for name, ko in glyphs.ICONS:
            b = QToolButton()
            b.setObjectName("iconChoice")
            b.setIcon(QIcon(glyphs.pixmap(name, "#F2F4F7", 72)))
            b.setIconSize(QSize(24, 24))
            b.setFixedSize(44, 44)
            b.setToolTip(ko)
            b.setAccessibleName(ko)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("current", name == current)
            b.clicked.connect(lambda _=False, n=name: self._pick(n))
            self.buttons.append((name, ko, b))
        self.empty = label("맞는 아이콘이 없습니다.", "muted")
        self.empty.setVisible(False)
        scroll = QScrollArea()
        scroll.setObjectName("plainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 14, 18)
        lay.setSpacing(14)
        lay.addLayout(top)
        lay.addWidget(self.empty)
        lay.addWidget(scroll, 1)
        self.setFixedSize(44 * self.COLS + 6 * (self.COLS - 1) + 48, 420)
        self._filter("")

    def _filter(self, text: str) -> None:
        q = text.strip().lower()
        shown = 0
        for name, ko, b in self.buttons:
            self.grid.removeWidget(b)
            ok = not q or q in name or q in ko.lower()
            b.setVisible(ok)
            if ok:
                self.grid.addWidget(b, shown // self.COLS, shown % self.COLS)
                shown += 1
        self.grid.setRowStretch(len(self.buttons), 1)
        self.grid.setColumnStretch(self.COLS, 1)
        self.empty.setVisible(shown == 0)

    def _pick(self, name: str) -> None:
        self.choice = name
        self.accept()


class DisplayFields(QWidget):
    """TFT 키 칸 표시: 이미지, 배경색, 글자색/크기/위치, 외곽선. 미리보기는 실제 51x48의 2배."""

    changed = Signal()
    glyph_changed = Signal(dict)  # 기본 아이콘 설정 {"on", "name"}

    def __init__(self) -> None:
        super().__init__()
        self._label = ""
        self._loading = False
        self._action: dict = {}
        self._color = glyphs.visible(None)
        self._glyphs_on = True  # 설정 탭의 전체 켜기/끄기
        self._glyph = dict(glyphs.DEFAULT)

        # 기본 아이콘: 이름 위에 그려지는 단색 그림
        self.glyph_on = QCheckBox("아이콘 표시")
        self.glyph_on.toggled.connect(self._glyph_toggled)
        self.glyph_btn = variant(QPushButton("자동"), "secondary")
        self.glyph_btn.setIconSize(QSize(18, 18))
        self.glyph_btn.setToolTip("아이콘 바꾸기")
        self.glyph_btn.clicked.connect(self._pick_glyph)
        self.glyph_note = label("", "muted", True)

        self.custom = QCheckBox("이미지로 칸 전체 꾸미기")
        self.preview = QLabel()
        self.preview.setObjectName("iconPreview")
        self.preview.setFixedSize(keyicon.CELL_W * 2 + 12, keyicon.CELL_H * 2 + 12)
        self.preview.setAlignment(Qt.AlignCenter)
        self.warn = label("", "muted", True)
        self.warn.setVisible(False)

        self.image = QLineEdit()
        self.image.setPlaceholderText("없음 (배경색 사용)")
        self.image.setMinimumWidth(60)
        self.image.setClearButtonEnabled(True)
        browse = variant(QPushButton("찾기"), "secondary", 56)
        browse.clicked.connect(self._browse)
        self.fit = QComboBox()
        self.fit.addItem("꽉 채우기", "cover")
        self.fit.addItem("전체 보이기", "contain")
        self.bg = ColorButton("배경색")
        self.fg = ColorButton("글자색")
        self.size = QSlider(Qt.Horizontal)
        self.size.setRange(keyicon.FONT_MIN, keyicon.FONT_MAX)
        self.size_lb = label("14px", "secondary")
        self.size_lb.setFixedWidth(40)
        self.pos = QComboBox()
        for k, n in (("top", "위"), ("center", "가운데"), ("bottom", "아래")):
            self.pos.addItem(n, k)
        self.show_text = QCheckBox("이름 표시")
        self.outline = QCheckBox("글자 외곽선")

        img_row = QHBoxLayout()
        img_row.setSpacing(6)
        img_row.addWidget(self.image, 1)
        img_row.addWidget(browse)
        color_row = QHBoxLayout()
        color_row.setSpacing(8)
        color_row.addWidget(self.bg)
        color_row.addWidget(label("배경", "secondary"))
        color_row.addSpacing(10)
        color_row.addWidget(self.fg)
        color_row.addWidget(label("글자", "secondary"))
        color_row.addStretch()
        size_row = QHBoxLayout()
        size_row.addWidget(self.size, 1)
        size_row.addWidget(self.size_lb)
        checks = QHBoxLayout()
        checks.addWidget(self.show_text)
        checks.addSpacing(12)
        checks.addWidget(self.outline)
        checks.addStretch()

        self.form = QWidget()
        g = QGridLayout(self.form)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        rows = [("이미지", img_row), ("맞춤", self.fit), ("색", color_row), ("글자 크기", size_row),
                ("글자 위치", self.pos), ("", checks)]
        for r, (name, w) in enumerate(rows):
            g.addWidget(label(name, "field-label"), r, 0)
            (g.addLayout if isinstance(w, QHBoxLayout) else g.addWidget)(w, r, 1)
        g.setColumnStretch(1, 1)

        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(self.preview, 0, Qt.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(4)
        side.addWidget(label(f"실제 {keyicon.CELL_W}×{keyicon.CELL_H}px · 2배 미리보기", "muted"))
        side.addWidget(label("변경하면 바로 저장됩니다.", "muted"))
        side.addWidget(self.warn)
        self.fw_note = label("보드 펌웨어를 0.9.0 이상으로 업데이트해야 TFT에 표시됩니다.", "muted", True)
        set_prop(self.fw_note, "state", "err")
        self.fw_note.setVisible(False)
        side.addWidget(self.fw_note)
        side.addStretch()
        top.addLayout(side, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addLayout(top)
        lay.addWidget(divider())
        glyph_row = QHBoxLayout()
        glyph_row.setSpacing(8)
        glyph_row.addWidget(self.glyph_on)
        glyph_row.addStretch()
        glyph_row.addWidget(self.glyph_btn)
        lay.addLayout(glyph_row)
        lay.addWidget(self.glyph_note)
        lay.addWidget(divider())
        lay.addWidget(self.custom)
        lay.addWidget(self.form)
        lay.addStretch()

        for sig in (self.custom.toggled, self.show_text.toggled, self.outline.toggled):
            sig.connect(self._changed)
        self.image.textChanged.connect(self._changed)
        self.fit.currentIndexChanged.connect(self._changed)
        self.pos.currentIndexChanged.connect(self._changed)
        self.size.valueChanged.connect(self._changed)
        self.bg.color_changed.connect(self._changed)
        self.fg.color_changed.connect(self._changed)
        self.set_display(None)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "키 아이콘 이미지 선택", "",
                                              "이미지 (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.ico)")
        if path:
            self.image.setText(imagestore.import_image(path))  # 앱 폴더로 복사한 경로를 쓴다

    def set_label(self, text: str) -> None:
        self._label = text
        self._render()

    # ---- 기본 아이콘 ----
    def set_look(self, color: QColor, enabled: bool) -> None:
        """프로필 강조색과 전체 켜기/끄기."""
        self._color, self._glyphs_on = color, enabled
        self._update_glyph()

    def set_action(self, act: dict | None) -> None:
        self._action = act or {}
        self._update_glyph()

    def set_glyph(self, inp: dict | None) -> None:
        self._glyph = glyphs.setting(inp)
        self.glyph_on.blockSignals(True)
        self.glyph_on.setChecked(bool(self._glyph["on"]))
        self.glyph_on.blockSignals(False)
        self._update_glyph()

    def glyph_icon(self) -> str | None:
        return glyphs.resolve({"action": self._action, "glyph": self._glyph}, self._glyphs_on)

    def _glyph_toggled(self, on: bool) -> None:
        self._glyph["on"] = on
        self._update_glyph()
        self.glyph_changed.emit(dict(self._glyph))

    def _pick_glyph(self) -> None:
        dlg = IconPicker(self.window(), self._glyph["name"], glyphs.auto(self._action), self._color)
        if dlg.exec() and dlg.choice:
            self._glyph["name"] = dlg.choice
            self._update_glyph()
            self.glyph_changed.emit(dict(self._glyph))

    def _update_glyph(self) -> None:
        custom = self.custom.isChecked()
        usable = self._glyphs_on and not custom
        self.glyph_on.setEnabled(usable)
        self.glyph_btn.setEnabled(usable and bool(self._glyph["on"]))
        auto = self._glyph["name"] == "auto"
        name = glyphs.auto(self._action) if auto else self._glyph["name"]
        self.glyph_btn.setIcon(QIcon(glyphs.pixmap(name, self._color.name(), 54)) if name else QIcon())
        self.glyph_btn.setText((" 자동 · " if auto else " ") + (glyphs.KO[name] if name else "없음"))
        self.glyph_note.setText("이미지로 칸 전체를 꾸미는 동안에는 표시되지 않습니다." if custom else
                                "설정 탭에서 전체 아이콘이 꺼져 있습니다." if not self._glyphs_on else "")
        self.glyph_note.setVisible(bool(self.glyph_note.text()))
        self._render()

    def set_display(self, d: dict | None) -> None:
        d = dict(keyicon.DEFAULT_DISPLAY, **(d or {}))
        self._loading = True
        self.custom.setChecked(bool(d["custom"]))
        self.image.setText(d["image"])
        self.fit.setCurrentIndex(max(0, self.fit.findData(d["fit"])))
        self.bg.set_color(d["bg"])
        self.fg.set_color(d["text_color"])
        self.size.setValue(int(d["font_px"]))
        self.pos.setCurrentIndex(max(0, self.pos.findData(d["text_pos"])))
        self.show_text.setChecked(bool(d["show_text"]))
        self.outline.setChecked(bool(d["outline"]))
        self._loading = False
        self._changed()

    def display(self) -> dict:
        return {"custom": self.custom.isChecked(), "image": self.image.text().strip(),
                "fit": self.fit.currentData(), "bg": self.bg.color, "text_color": self.fg.color,
                "font_px": self.size.value(), "text_pos": self.pos.currentData(),
                "show_text": self.show_text.isChecked(), "outline": self.outline.isChecked()}

    def _changed(self, *_) -> None:
        if self._loading:
            return
        self.form.setVisible(self.custom.isChecked())
        self.size_lb.setText(f"{self.size.value()}px")
        self._update_glyph()
        self.changed.emit()

    def _render(self) -> None:
        d = self.display()
        if d["custom"]:
            self.preview.setPixmap(QPixmap.fromImage(keyicon.render(d, self._label, 2)))
        else:
            self.preview.setPixmap(glyphs.cell_pixmap(self._label, self.glyph_icon(), self._color,
                                                      keyicon.CELL_W, keyicon.CELL_H))
        msg = ""
        if self.custom.isChecked() and d["show_text"] and not keyicon.label_fits(d, self._label):
            msg = "이름이 칸보다 깁니다. 글자 크기를 줄이세요."
        img_path = self.image.text().strip()
        if self.custom.isChecked() and img_path and not Path(img_path.strip('"')).is_file():
            msg = "이미지 파일을 찾을 수 없습니다."
        self.warn.setText(msg)
        self.warn.setVisible(bool(msg))
        set_prop(self.warn, "state", "err" if msg else "")


class ActionEditor(QFrame):
    """선택한 입력 하나의 이름, 동작, TFT 표시를 편집한다."""

    apply_requested = Signal(int, dict)  # (예전 [동작 적용]용, 지금은 쓰지 않음)
    action_changed = Signal(int, dict)   # 동작도 바로 저장 (입력이 올바를 때만)
    reset_requested = Signal(int)        # 이 키를 기본값으로
    preview_changed = Signal(int, object)  # 입력 번호, 표시 설정 (적용 전 미리보기)
    display_changed = Signal(int, dict)    # TFT 표시는 [적용] 없이 바로 저장
    label_changed = Signal(int, str)       # 화면 이름도 바로 저장
    glyph_changed = Signal(int, dict)      # 기본 아이콘 설정

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("inspectorPanel")
        self.setFixedWidth(372)
        self.idx = 0
        self.badge = QLabel("KEY1")
        self.badge.setProperty("badge", "accent")

        self.label = QLineEdit()
        self.label.setMaxLength(config.LABEL_MAX_LEN)
        self.label.setValidator(QRegularExpressionValidator(QRegularExpression(r"[\x20-\x7E]*")))
        self.label.setPlaceholderText("예: Copy")
        self.main = ActionFields()
        self.disp = DisplayFields()
        self.label.textChanged.connect(self.disp.set_label)
        self.disp.changed.connect(lambda: self.preview_changed.emit(self.idx, self._preview_input()))
        self.disp.changed.connect(lambda: self.display_changed.emit(self.idx, self.disp.display()))
        self.disp.glyph_changed.connect(lambda g: self.glyph_changed.emit(self.idx, g))
        self.label.textChanged.connect(lambda: self.preview_changed.emit(self.idx, self._preview_input()))
        self.label.textChanged.connect(lambda t: self.label_changed.emit(self.idx, t.strip()))

        # 세그먼트: 동작 / TFT 표시
        self.seg = QFrame()
        self.seg.setObjectName("segment")
        sl = QHBoxLayout(self.seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self.seg_group = QButtonGroup(self)
        self.pages = QStackedWidget()
        scroll = QScrollArea()
        scroll.setObjectName("plainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.disp)
        for i, (name, w) in enumerate((("동작", self.main), ("TFT 표시", scroll))):
            b = QPushButton(name)
            b.setProperty("role", "segment")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            self.seg_group.addButton(b, i)
            sl.addWidget(b, 1)
            self.pages.addWidget(w)
        self.seg_group.idClicked.connect(self._seg_changed)
        self.seg_group.button(0).setChecked(True)

        self.reset_btn = variant(QPushButton("초기화"), "ghost")
        self.reset_btn.setToolTip("이 입력을 처음 설정(기본값)으로 되돌립니다")
        self.reset_btn.clicked.connect(lambda: self.reset_requested.emit(self.idx))
        self.save_state = label("변경하면 자동 저장됩니다", "muted")
        self.main.changed.connect(self._action_edited)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(16)
        eyebrow = label("ASSIGNMENT", "eyebrow")
        lay.addWidget(eyebrow)
        lay.addSpacing(-14)
        lay.addLayout(panel_head("동작 편집", self.badge))
        lay.addWidget(divider())
        name_field = field("화면 이름", self.label, " ")
        self.name_hint = name_field.itemAt(0).layout().itemAt(2).widget()
        lay.addLayout(name_field)
        lay.addWidget(self.seg)
        lay.addWidget(self.pages, 1)
        self.btn_div = divider()
        lay.addWidget(self.btn_div)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addWidget(self.save_state, 1)
        btns.addWidget(self.reset_btn)
        lay.addLayout(btns)

    def load(self, idx: int, inp: dict | None, inherited: bool = False) -> None:
        self._show_state("변경하면 자동 저장됩니다", "")
        self.idx = idx
        self.badge.setText(config.INPUT_NAMES[idx])
        inp = inp or {}
        has_cell = idx < keyicon.KEY_CELLS
        tft_btn = self.seg_group.button(1)
        tft_btn.setEnabled(has_cell)  # 엔코더는 TFT 칸이 없다 (숨기지 않아 폼이 덜컹이지 않게)
        tft_btn.setToolTip("" if has_cell else "TFT 아이콘은 KEY1~6 전용입니다.")
        self.name_hint.setText(f"영문/숫자 최대 {config.LABEL_MAX_LEN}자 · "
                               + ("TFT 키 칸 표시" if has_cell else "TFT 하단 동작 표시"))
        if not has_cell:
            self.seg_group.button(0).setChecked(True)
            self._seg_changed(0)
        self.label.blockSignals(True)
        self.label.setText(inp.get("label", ""))
        self.label.blockSignals(False)
        self.disp.blockSignals(True)
        self.disp.set_label(self.label.text())
        self.disp.set_display(inp.get("display"))
        self.disp.set_action(inp.get("action"))
        self.disp.set_glyph(inp)
        self.disp.blockSignals(False)
        self.main.set_action(inp.get("action"))

    def _seg_changed(self, i: int) -> None:
        self.pages.setCurrentIndex(i)

    def _preview_input(self) -> dict:
        return {"label": self.label.text().strip(), "display": self.disp.display()}

    def current(self) -> dict:
        cur = {"label": self.label.text().strip(), "action": self.main.action()}
        if self.idx < keyicon.KEY_CELLS:
            cur["display"] = self.disp.display()
            cur["glyph"] = dict(self.disp._glyph)
        return cur

    def _show_state(self, text: str, state: str) -> None:
        self.save_state.setText(text)
        set_prop(self.save_state, "state", state)

    def _action_edited(self) -> None:
        """동작을 바꾸면 바로 저장. 아직 다 입력하지 않았으면 저장하지 않고 이유를 보여 준다."""
        act = self.main.action()
        err = ActionFields.validate(act)
        if err:
            self._show_state(f"저장 안 됨: {err}", "err")
            return
        self.disp.set_action(act)  # 자동 아이콘이 동작을 따라가게
        self.action_changed.emit(self.idx, act)
        self._show_state("✓ 자동 저장됨", "ok")

    def mark_saved(self) -> None:
        self._show_state("✓ 자동 저장됨", "ok")



class Toast(QFrame):
    """창 아래 가운데에 잠깐 뜨는 알림 + 버튼 (예: 삭제 되돌리기). 5초 뒤 사라진다."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.text = label("", "secondary")
        self.btn = variant(QPushButton(""), "ghost")
        self.btn.clicked.connect(self._clicked)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 8, 8, 8)
        lay.setSpacing(12)
        lay.addWidget(self.text)
        lay.addWidget(self.btn)
        self._cb = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, button: str = "", callback=None, ms: int = 5000) -> None:
        self.text.setText(text)
        self.btn.setText(button)
        self.btn.setVisible(bool(button))
        self._cb = callback
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start(ms)

    def reposition(self) -> None:
        par = self.parentWidget()
        if par:
            self.adjustSize()
            self.move((par.width() - self.width()) // 2, par.height() - self.height() - 24)

    def _clicked(self) -> None:
        cb, self._cb = self._cb, None
        self.hide()
        if cb:
            cb()


class ProfileTabs(QWidget):
    """브라우저처럼 프로필 탭 + [+] 버튼. 더블클릭 = 이름 변경, x = 삭제, 드래그 = 순서 변경."""

    activated = Signal(int)        # 탭 선택 (현재 프로필 변경)
    add_requested = Signal()
    rename_requested = Signal(int)
    close_requested = Signal(int)
    reset_requested = Signal(int)  # 프로필을 기본 키 설정으로
    moved = Signal(int, int)       # from, to
    color_picked = Signal(int, str)  # 프로필 번호, 색 (#RRGGBB)

    def __init__(self) -> None:
        super().__init__()
        self.bar = QTabBar()
        self.bar.setObjectName("profileTabBar")
        self.bar.setTabsClosable(False)
        self.bar.setDrawBase(False)
        self.bar.setMovable(True)
        self.bar.setExpanding(False)
        self.bar.setDocumentMode(True)
        self.bar.setUsesScrollButtons(True)
        self.bar.setElideMode(Qt.ElideNone)  # 줄여서 "Pr…"로 만들지 않고 스크롤 화살표로 넘긴다
        self.bar.currentChanged.connect(self._current_changed)
        self.bar.tabBarDoubleClicked.connect(lambda i: i >= 0 and self.rename_requested.emit(i))
        self.bar.tabMoved.connect(self.moved)
        self.bar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.bar.customContextMenuRequested.connect(self._context_menu)
        add = QToolButton(text="+")
        add.setObjectName("profileAddBtn")
        add.setToolTip("프로필 추가")
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(self.add_requested)
        self.add_btn = add
        # 프로필이 많을 때 전체 목록에서 바로 고르는 버튼
        self.list_btn = QToolButton(text="▾")
        self.list_btn.setObjectName("profileListBtn")
        self.list_btn.setToolTip("전체 프로필 목록")
        self.list_btn.setCursor(Qt.PointingHandCursor)
        self.list_btn.clicked.connect(self._show_list)
        self.list_btn.hide()
        # 현재 프로필의 강조색
        self.color_btn = QToolButton()
        self.color_btn.setObjectName("profileColorBtn")
        self.color_btn.setText(" 색")
        self.color_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.color_btn.setIconSize(QSize(14, 14))
        self.color_btn.setToolTip("TFT에 쓰는 이 프로필의 색")
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.color_btn.clicked.connect(lambda: self._color_menu(
            self.bar.currentIndex(), self.color_btn.mapToGlobal(self.color_btn.rect().bottomLeft())))
        self.colors: list[str] = []
        self.bar.setIconSize(QSize(9, 9))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(label("프로필", "section-prefix"))
        lay.addWidget(self.bar, 0)
        lay.addWidget(add)
        lay.addWidget(self.list_btn)
        lay.addSpacing(6)
        lay.addWidget(self.color_btn)
        lay.addStretch(1)

    LIST_BTN_FROM = 6  # 프로필이 이 개수 이상이면 [▾] 목록 버튼을 보인다

    def set_profiles(self, names: list[str], current: int, colors: list[str] | None = None) -> None:
        self.colors = list(colors or [glyphs.DEFAULT_COLOR] * len(names))
        self.bar.blockSignals(True)
        while self.bar.count():
            self.bar.removeTab(0)
        for n in names:
            i = self.bar.addTab(QIcon(glyphs.swatch(self.colors[self.bar.count()], 9)), n)
            self.bar.setTabToolTip(i, f"{n} · 더블클릭: 이름 변경 · 오른쪽 클릭: 메뉴 · 드래그: 순서 변경")
        self.bar.setCurrentIndex(current)
        self.bar.blockSignals(False)
        self.list_btn.setVisible(len(names) >= self.LIST_BTN_FROM)
        self._update_close_btn()
        self._update_color_btn()

    def _update_color_btn(self) -> None:
        i = self.bar.currentIndex()
        if 0 <= i < len(self.colors):
            self.color_btn.setIcon(QIcon(glyphs.swatch(self.colors[i])))

    def _color_menu(self, i: int, pos) -> None:
        if not 0 <= i < len(self.colors):
            return
        cur = QColor(self.colors[i]).name().upper()
        menu = QMenu(self)
        for name, c in glyphs.SWATCHES:
            menu.addAction(QIcon(glyphs.swatch(c)), name + ("  ✓" if c == cur else ""),
                           lambda c=c: self.color_picked.emit(i, c))
        menu.addSeparator()
        menu.addAction("직접 고르기...", lambda: self._custom_color(i))
        menu.exec(pos)

    def _custom_color(self, i: int) -> None:
        c = QColorDialog.getColor(QColor(self.colors[i]), self.window(), "프로필 색")
        if c.isValid():
            self.color_picked.emit(i, c.name().upper())

    def _current_changed(self, i: int) -> None:
        self._update_close_btn()
        self._update_color_btn()
        if i >= 0:
            self.activated.emit(i)

    def _update_close_btn(self) -> None:
        """삭제(x) 버튼은 선택된 탭에만 둔다 (탭 폭을 아껴 이름이 덜 잘리게). 프로필이 하나면 없음."""
        cur = self.bar.currentIndex()
        for i in range(self.bar.count()):
            old = self.bar.tabButton(i, QTabBar.RightSide)
            want = i == cur and self.bar.count() > 1
            if want and old is None:
                x = QToolButton(text="×")
                x.setObjectName("profileCloseBtn")
                x.setToolTip("프로필 삭제")
                x.setCursor(Qt.PointingHandCursor)
                x.clicked.connect(lambda _=False, b=x: self._close_clicked(b))
                self.bar.setTabButton(i, QTabBar.RightSide, x)
            elif not want and old is not None:
                self.bar.setTabButton(i, QTabBar.RightSide, None)
                old.deleteLater()

    def _show_list(self) -> None:
        menu = QMenu(self)
        cur = self.bar.currentIndex()
        for i in range(self.bar.count()):
            a = menu.addAction(f"{i + 1}. {self.bar.tabText(i)}", lambda i=i: self.bar.setCurrentIndex(i))
            a.setCheckable(True)
            a.setChecked(i == cur)
        menu.exec(self.list_btn.mapToGlobal(self.list_btn.rect().bottomLeft()))

    def _context_menu(self, pos) -> None:
        i = self.bar.tabAt(pos)
        if i < 0:
            return
        menu = QMenu(self)
        menu.addAction("이름 변경", lambda: self.rename_requested.emit(i))
        menu.addAction("색 바꾸기", lambda: self._color_menu(i, self.bar.mapToGlobal(pos)))
        menu.addAction("키 설정 초기화", lambda: self.reset_requested.emit(i))
        menu.addSeparator()
        d = menu.addAction("삭제", lambda: self.close_requested.emit(i))
        d.setEnabled(self.bar.count() > 1)
        menu.exec(self.bar.mapToGlobal(pos))

    def _close_clicked(self, btn: QToolButton) -> None:
        # 드래그로 순서가 바뀌어도 버튼이 붙은 탭의 현재 위치를 찾는다
        for i in range(self.bar.count()):
            if self.bar.tabButton(i, QTabBar.RightSide) is btn:
                self.close_requested.emit(i)
                return

    def set_current(self, i: int) -> None:
        self.bar.blockSignals(True)
        self.bar.setCurrentIndex(i)
        self.bar.blockSignals(False)
        self._update_close_btn()
        self._update_color_btn()


FIRMWARE_DEFAULT = Path(__file__).resolve().parent.parent / "firmware" / ".pio" / "build" / "esp32dev" / "firmware.bin"

OSS_LICENSES = """\
PC 앱
- Qt for Python (PySide6) — LGPL v3 (https://www.qt.io/qt-for-python)
- Qt 6 — LGPL v3 (https://www.qt.io/licensing)
- Pillow — MIT-CMU (HPND) (https://python-pillow.org)
- pySerial — BSD 3-Clause (https://github.com/pyserial/pyserial)
- Python — PSF License (https://www.python.org)

보드 펌웨어
- Arduino-Pico (earlephilhower) — LGPL v2.1 (https://github.com/earlephilhower/arduino-pico)
- Raspberry Pi Pico SDK — BSD 3-Clause
- TinyUSB — MIT
- Arduino-ESP32 — LGPL v2.1 (ESP32 시제품)
- TFT_eSPI (Bodmer) — FreeBSD / MIT (https://github.com/Bodmer/TFT_eSPI)
- AnimatedGIF (bitbank2) — Apache 2.0 (https://github.com/bitbank2/AnimatedGIF)
- ESP32 BLE Keyboard (T-vK) — MIT, NimBLE-Arduino — Apache 2.0 (ESP32 시제품)
- ESP32Encoder — MIT (ESP32 시제품)

아이콘과 글꼴
- Lucide — ISC (https://lucide.dev)
- GNU FreeFont — GPL v3 + 글꼴 예외 (TFT 글자)

LGPL 라이브러리는 동적 링크로 사용하며, 소스는 위 주소에서 받을 수 있습니다.
"""


class SettingsPage(QWidget):
    """설정 탭: 장치(엔코더, TFT 밝기), 펌웨어 업데이트, Windows, 정보."""

    ota_requested = Signal(str)        # 펌웨어 파일 경로 (고급: 직접 선택)
    update_requested = Signal()        # 앱에 들어 있는 최신 펌웨어로 업데이트
    accel_changed = Signal(bool)
    volume_style_changed = Signal(str)  # dial / bars
    glyphs_changed = Signal(bool)       # 키 아이콘 전체 켜기/끄기
    brightness_changed = Signal(int)   # 0~100
    blank_changed = Signal(bool)       # PC 잠금/화면 꺼짐 시 TFT 끄기
    autostart_changed = Signal(bool)
    admin_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("tabPage")
        self.platform = "esp32"
        self.board_ver = ""

        # ---- 장치 및 동작 ----
        self.board_version = QLabel("보드 펌웨어: -")
        self.board_version.setProperty("badge", "neutral")
        self.accel = QCheckBox("엔코더 가속 사용")
        self.accel.toggled.connect(self.accel_changed)
        dev, dl = card("장치 및 동작", self.board_version)
        hint = label("왼쪽 엔코더를 빠르게 돌리면 등록된 동작을 2~3회 연속 실행합니다.", "muted", True)
        hint.setContentsMargins(25, 0, 0, 0)
        accel_box = QVBoxLayout()
        accel_box.setSpacing(4)
        accel_box.addWidget(self.accel)
        accel_box.addWidget(hint)
        dl.addLayout(accel_box)
        dl.addWidget(divider())
        self.glyphs = QCheckBox("키 이름 위에 아이콘 표시")
        self.glyphs.setToolTip("키마다 따로 끄거나 바꾸려면 키 설정 > TFT 표시를 쓰세요 (펌웨어 0.13.0 이상)")
        self.glyphs.toggled.connect(self.glyphs_changed)
        dl.addWidget(self.glyphs)
        dl.addWidget(divider())
        self.volume_style = QComboBox()
        self.volume_style.addItem("다이얼", "dial")
        self.volume_style.addItem("막대", "bars")
        self.volume_style.setToolTip("바꾸면 보드 화면에 잠깐 보여 줍니다 (펌웨어 0.11.0 이상)")
        self.volume_style.currentIndexChanged.connect(
            lambda _: self.volume_style_changed.emit(self.volume_style.currentData()))
        dl.addLayout(field("TFT 볼륨 화면", self.volume_style))
        dl.addWidget(divider())
        self.brightness = QSlider(Qt.Horizontal)
        self.brightness.setRange(10, 100)
        self.brightness.setSingleStep(5)
        self.brightness.setPageStep(10)
        self.brightness.setValue(100)
        self.bright_lb = label("100%", "secondary")
        self.bright_lb.setFixedWidth(44)
        self._bright_timer = QTimer(self)  # 슬라이더를 끄는 동안 명령이 몰리지 않게
        self._bright_timer.setSingleShot(True)
        self._bright_timer.setInterval(150)
        self._bright_timer.timeout.connect(lambda: self.brightness_changed.emit(self.brightness.value()))
        self.brightness.valueChanged.connect(lambda v: (self.bright_lb.setText(f"{v}%"), self._bright_timer.start()))
        bright_row = QHBoxLayout()
        bright_row.addWidget(self.brightness, 1)
        bright_row.addWidget(self.bright_lb)
        dl.addLayout(field("TFT 화면 밝기", bright_row))
        self.blank = QCheckBox("PC가 잠기거나 모니터가 꺼지면 TFT 화면 끄기")
        self.blank.toggled.connect(self.blank_changed)
        dl.addWidget(self.blank)
        self.bl_note = label("", "muted", True)
        self.bl_note.setVisible(False)
        dl.addWidget(self.bl_note)

        # ---- 펌웨어 업데이트 ----
        fw, fl = card("펌웨어 업데이트")
        self.fw_status = label("보드를 연결하면 펌웨어 버전을 확인합니다.", "secondary", True)
        fl.addWidget(self.fw_status)
        self.update_btn = variant(QPushButton("최신 펌웨어로 업데이트"), "primary", 180)
        self.update_btn.setEnabled(False)
        self.update_btn.clicked.connect(self._start_bundled)
        self.adv_btn = variant(QPushButton("고급: 파일 직접 선택"), "ghost")
        self.adv_btn.setCheckable(True)
        btns = QHBoxLayout()
        btns.addWidget(self.update_btn)
        btns.addStretch()
        btns.addWidget(self.adv_btn)
        fl.addLayout(btns)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.result = label("", "secondary", True)
        self.result.setVisible(False)
        fl.addWidget(self.progress)
        fl.addWidget(self.result)
        self.recovery = label("", "muted", True)
        self.recovery.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.recovery.setVisible(False)
        self.recovery_btn = variant(QPushButton("복구용 파일 폴더 열기"), "secondary")
        self.recovery_btn.clicked.connect(self._open_recovery)
        self.recovery_btn.setVisible(False)
        fl.addWidget(self.recovery)
        fl.addWidget(self.recovery_btn, 0, Qt.AlignLeft)
        # 고급 (접힘): 직접 고른 .bin
        self.adv = QWidget()
        al = QVBoxLayout(self.adv)
        al.setContentsMargins(0, 4, 0, 0)
        al.setSpacing(8)
        self.fw_path = QLineEdit(str(FIRMWARE_DEFAULT))
        browse = variant(QPushButton("찾기"), "secondary", 72)
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.fw_path, 1)
        row.addWidget(browse)
        f = field("펌웨어 파일 (.bin)", row)
        self.fw_info = label("", "muted")
        f.addWidget(self.fw_info)
        al.addLayout(f)
        self.manual_btn = variant(QPushButton("이 파일로 업데이트"), "secondary")
        self.manual_btn.clicked.connect(self._start_manual)
        al.addWidget(self.manual_btn, 0, Qt.AlignLeft)
        self.adv.setVisible(False)
        self.adv_btn.toggled.connect(self.adv.setVisible)
        fl.addWidget(self.adv)

        # ---- Windows ----
        win, wl = card("Windows")
        self.autostart = QCheckBox("Windows를 시작할 때 Macropad 자동 실행")
        self.autostart.toggled.connect(self.autostart_changed)
        wl.addWidget(self.autostart)
        wl.addWidget(divider())
        self.admin_state = label("", "secondary", True)
        wl.addWidget(self.admin_state)
        wl.addWidget(label("작업 관리자나 관리자 권한으로 실행된 게임·프로그램에는 Windows 보안 정책 때문에 "
                           "일반 권한 앱의 키 입력이 전달되지 않습니다. 그런 프로그램에서 쓰려면 Macropad도 "
                           "관리자 권한으로 실행하세요.", "muted", True))
        self.admin_btn = variant(QPushButton("관리자 권한으로 다시 실행"), "secondary")
        self.admin_btn.clicked.connect(self.admin_requested)
        wl.addWidget(self.admin_btn, 0, Qt.AlignLeft)

        # ---- 정보 ----
        about, ab = card("정보")
        self.about_text = label("", "secondary", True)
        ab.addWidget(self.about_text)
        lic = variant(QPushButton("오픈소스 라이선스"), "ghost")
        lic.clicked.connect(self._show_licenses)
        ab.addWidget(lic, 0, Qt.AlignLeft)

        column = QWidget()
        column.setObjectName("settingsColumn")
        column.setMaximumWidth(820)
        cl = QVBoxLayout(column)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(16)
        for w in (dev, fw, win, about):
            cl.addWidget(w)
        cl.addStretch()
        scroll = QScrollArea()
        scroll.setObjectName("plainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(32, 24, 32, 24)
        hl.addStretch(0)
        hl.addWidget(column, 1)
        hl.addStretch(0)
        scroll.setWidget(holder)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll)
        self.fw_path.textChanged.connect(self._show_info)
        self._show_info()
        self.set_about()

    # ---- App이 호출 ----
    def set_about(self, board: str = "") -> None:
        from . import __version__
        self.about_text.setText(f"Macropad 앱 {__version__}\n보드 펌웨어 {board or '-'}\n"
                                f"설정 파일: {config.CONFIG_PATH}")

    def set_admin(self, admin: bool) -> None:
        self.admin_state.setText("현재 관리자 권한으로 실행 중입니다." if admin else "현재 일반 권한으로 실행 중입니다.")
        self.admin_btn.setVisible(not admin)

    def set_board_version(self, v: str) -> None:
        self.board_version.setText(f"보드 펌웨어: {v or '-'}")
        self.set_about(v)

    def set_firmware_state(self, platform: str | None, board_ver: str | None, latest: str | None,
                           newer: bool) -> None:
        """platform None = 연결 안 됨."""
        self.platform = platform or "esp32"
        self.board_ver = board_ver or ""
        name = {"esp32": "ESP32 시제품", "rp2040": "Macropad"}.get(self.platform, self.platform)
        if not platform:
            self.fw_status.setText("보드를 연결하면 펌웨어 버전을 확인합니다.")
            self.update_btn.setEnabled(False)
        elif not latest:
            self.fw_status.setText(f"{name} 보드 · 펌웨어 {board_ver or '?'}. 이 보드용 펌웨어가 앱에 들어 있지 않습니다.")
            self.update_btn.setEnabled(False)
        elif newer:
            self.fw_status.setText(f"{name} 보드 · 펌웨어 {board_ver} → 새 버전 {latest}을(를) 설치할 수 있습니다.")
            self.update_btn.setEnabled(True)
            self.update_btn.setText(f"{latest}(으)로 업데이트")
        else:
            self.fw_status.setText(f"{name} 보드 · 펌웨어 {board_ver} (최신)")
            self.update_btn.setEnabled(False)
            self.update_btn.setText("최신 상태입니다")
        rp = self.platform == "rp2040"
        self.bl_note.setText("" if rp else "밝기 조절과 화면 끄기는 Macropad(RP2040) 보드에서 동작합니다. "
                                         "ESP32 시제품은 백라이트가 항상 켜져 있습니다.")
        self.bl_note.setVisible(bool(platform) and not rp)

    # ---- 내부 ----
    def _show_licenses(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("오픈소스 라이선스")
        box.setText("Macropad는 다음 오픈소스 소프트웨어를 사용합니다.")
        box.setDetailedText(OSS_LICENSES)
        box.setInformativeText(OSS_LICENSES)
        box.exec()

    def _open_recovery(self) -> None:
        from . import fwbundle
        os.startfile(str(fwbundle.recovery_dir()))

    def _show_info(self) -> None:
        p = Path(self.fw_path.text().strip().strip('"'))
        if p.is_file():
            t = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            self.fw_info.setText(f"{p.stat().st_size:,} 바이트 · {t}")
        else:
            self.fw_info.setText("파일이 없습니다.")

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "펌웨어 파일 선택", str(Path(self.fw_path.text()).parent),
                                              "펌웨어 (*.bin)")
        if path:
            self.fw_path.setText(path)

    def _confirm(self, what: str) -> bool:
        return QMessageBox.question(self, "펌웨어 업데이트",
                                    f"{what}(으)로 업데이트할까요?\n진행 중(약 1분)에는 USB를 뽑지 마세요.\n"
                                    "실패해도 기존 펌웨어가 그대로 남습니다.") == QMessageBox.Yes

    def _start_bundled(self) -> None:
        if self._confirm("최신 펌웨어"):
            self.update_requested.emit()

    def _start_manual(self) -> None:
        p = Path(self.fw_path.text().strip().strip('"'))
        if not p.is_file():
            QMessageBox.warning(self, "Macropad", "펌웨어 파일이 없습니다.")
            return
        if self._confirm(p.name):
            self.ota_requested.emit(str(p))

    # ---- 진행 상태 (App이 호출) ----
    def ota_started(self, total: int) -> None:
        self.update_btn.setEnabled(False)
        self.manual_btn.setEnabled(False)
        self.recovery.setVisible(False)
        self.recovery_btn.setVisible(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, total)
        self.progress.setValue(0)
        set_prop(self.result, "state", "info")
        self.result.setText("전송 중... USB를 뽑지 마세요.")
        self.result.setVisible(True)

    def ota_progress(self, sent: int, total: int) -> None:
        self.progress.setValue(sent)
        self.result.setText(f"전송 중... {sent * 100 // max(total, 1)}% ({sent // 1024:,} / {total // 1024:,} KB)"
                            " · USB를 뽑지 마세요.")

    def ota_done(self, ok: bool, msg: str) -> None:
        self.manual_btn.setEnabled(True)
        self.progress.setVisible(False)
        set_prop(self.result, "state", "ok" if ok else "err")
        self.result.setText(msg if ok else f"업데이트 실패: {msg}")
        self.result.setVisible(True)
        if ok:
            return
        self.update_btn.setEnabled(True)
        if self.platform == "rp2040":
            self.recovery.setText(
                "다시 시도해도 안 되면 복구 모드로 설치하세요:\n"
                "1. USB 케이블을 뽑습니다.\n"
                "2. 보드 위쪽 가장자리의 BOOTSEL 버튼을 누른 채 USB를 다시 꽂습니다.\n"
                "3. PC에 'RPI-RP2' 드라이브가 나타나면 아래 [복구용 파일 폴더 열기]의 rp2040.uf2를 그 드라이브로 복사합니다.\n"
                "4. 복사가 끝나면 보드가 자동으로 다시 시작합니다.")
            self.recovery_btn.setVisible(True)
        else:
            self.recovery.setText("USB 케이블을 다시 꽂은 뒤 다시 시도하세요. 계속 실패하면 다른 USB 포트나 "
                                  "데이터 전송이 되는 케이블을 써 보세요.")
        self.recovery.setVisible(True)


class IdlePreview(QLabel):
    """대기화면 미리보기: 이미지/GIF 위에 시계를 겹쳐 그린다 (펌웨어 ui.cpp 대기화면과 같은 배치)."""

    def __init__(self) -> None:
        super().__init__()
        self.clock = True
        self.pos = "center"
        self.accent = glyphs.visible(None)
        self._timer = QTimer(self, interval=1000)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def set_clock(self, on: bool, pos: str) -> None:
        self.clock, self.pos = on, pos
        self._sync_text()
        self.update()

    def _sync_text(self) -> None:
        if self.movie() is None:
            self.setText("" if self.clock else "이미지를 선택하세요")

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        if not self.clock:
            return
        now = datetime.now()
        k = (self.width() - 4) / 160
        top = {"top": 4, "bottom": 128 - 70 - 2}.get(self.pos, (128 - 70) // 2)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(2, 2)
        p.scale(k, k)
        image = self.movie() is not None
        wday = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")[now.weekday()]
        for text, px, bold, cy, sp in ((f"{now:%H:%M}", 50, True, 21, 1.5), (f"{now.month}.{now:%d}  {wday}", 17, False, 54, 0.5)):
            f = QFont("Arial")
            f.setPixelSize(px)
            f.setBold(bold)
            f.setLetterSpacing(QFont.AbsoluteSpacing, sp)
            fm = QFontMetricsF(f)
            path = QPainterPath()
            path.addText(QPointF(80 - (fm.horizontalAdvance(text) - sp) / 2, top + cy + fm.capHeight() / 2), f, text)
            if image:
                p.strokePath(path, QPen(QColor(0, 0, 0, 170), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.fillPath(path, QColor("#FFFFFF" if bold else "#F2F4F7"))
        p.fillRect(QRectF(40, top + 65, 80, 3), QColor(0, 0, 0, 170) if image else QColor("#1E222A"))
        p.fillRect(QRectF(40, top + 65, 80 * now.second / 59, 3), self.accent)
        p.end()


class IdlePage(QWidget):
    """대기화면 탭: 이미지/GIF 선택, 160x128 미리보기, 대기 시간, 보드로 전송."""

    send_requested = Signal(bytes)     # 변환된 GIF
    preview_requested = Signal()       # 보드에서 지금 대기화면 보기
    reset_requested = Signal()         # 설정 초기화 + 보드에 저장된 대기화면 지우기
    settings_changed = Signal()        # 대기 시간/깨우기 설정 변경 (cfg["idle"] 갱신됨)

    MODES = [("fit", "맞춤 (전체가 보이게, 남는 부분 검정)"), ("fill", "채우기 (화면을 꽉 채우고 넘치는 부분 자름)")]

    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self.cfg = cfg
        self.idle = cfg.setdefault("idle", {})
        self.gif: bytes | None = None
        self._movie: QMovie | None = None
        self._buffer: QBuffer | None = None

        self.path = QLineEdit(self.idle.get("media", ""))
        self.path.setFocusPolicy(Qt.ClickFocus)  # 탭 진입 시 경로 전체 선택 하이라이트 방지
        self.path.setPlaceholderText("이미지 또는 GIF 파일 (png, jpg, gif, bmp, webp)")
        browse = variant(QPushButton("찾기"), "secondary", 72)
        browse.clicked.connect(self._browse)
        self.mode = QComboBox()
        for k, name in self.MODES:
            self.mode.addItem(name, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.idle.get("mode", "fit"))))
        self.mode.currentIndexChanged.connect(self._convert)
        self.path.editingFinished.connect(self._convert)

        self.preview = IdlePreview()
        self.preview.setObjectName("tftPreview")
        self.preview.setFixedSize(324, 260)  # 160x128의 2배 + 테두리
        self.preview.setAlignment(Qt.AlignCenter)
        self.info = label("", "muted")
        self.info.setProperty("badge", "neutral")
        self.info.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.info.setVisible(False)

        # 대기 시간: 분 단위, 최소 1분 (너무 자주 대기화면에 들어가지 않도록). 사용 여부는 체크박스로.
        secs = int(self.idle.get("seconds", 300))
        self.enabled = QCheckBox("대기화면 사용")
        self.enabled.setChecked(secs > 0)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 60)
        self.minutes.setSuffix(" 분")
        self.minutes.setFixedWidth(84)
        self.minutes.setValue(max(1, min(60, round(secs / 60) if secs > 0 else 5)))
        self.minutes.setEnabled(secs > 0)
        self.enabled.toggled.connect(self.minutes.setEnabled)
        self.enabled.toggled.connect(self._settings)
        self.minutes.valueChanged.connect(self._settings)
        idle_row = QHBoxLayout()
        idle_row.setSpacing(8)
        idle_row.addWidget(self.enabled)
        idle_row.addSpacing(8)
        idle_row.addWidget(self.minutes)
        idle_row.addWidget(label("동안 입력이 없으면 표시", "secondary"))
        idle_row.addStretch()

        self.clock = QCheckBox("시계와 날짜 표시")
        self.clock.setChecked(bool(self.idle.get("clock", True)))
        self.clock_pos = QComboBox()
        for k, n in (("top", "위"), ("center", "가운데"), ("bottom", "아래")):
            self.clock_pos.addItem(n, k)
        self.clock_pos.setCurrentIndex(max(0, self.clock_pos.findData(self.idle.get("clock_pos", "center"))))
        self.clock_pos.setFixedWidth(110)
        self.clock.toggled.connect(self._settings)
        self.clock_pos.currentIndexChanged.connect(self._settings)
        clock_row = QHBoxLayout()
        clock_row.setSpacing(8)
        clock_row.addWidget(self.clock)
        clock_row.addSpacing(8)
        clock_row.addWidget(self.clock_pos)
        clock_row.addStretch()

        self.send_btn = variant(QPushButton("보드로 전송"), "primary", 120)
        self.send_btn.clicked.connect(self._send)
        self.show_btn = variant(QPushButton("지금 대기화면 보기"), "secondary")
        self.show_btn.clicked.connect(self.preview_requested)
        self.reset_btn = variant(QPushButton("초기화"), "ghost")
        self.reset_btn.setToolTip("대기화면 설정을 처음 상태로 되돌리고 보드에 저장된 이미지도 지웁니다")
        self.reset_btn.clicked.connect(self._reset)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.result = label("", "secondary")
        self.result.setVisible(False)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.path, 1)
        row.addWidget(browse)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(28, 22, 28, 22)
        ll.setSpacing(16)
        ll.addLayout(panel_head("대기화면 설정"))
        ll.addWidget(divider())
        ll.addLayout(field("이미지 / GIF 파일", row))
        ll.addLayout(field("크기 맞춤", self.mode))
        clock_field = field("시계", clock_row)
        self.clock_note = label("", "muted", True)
        clock_field.addWidget(self.clock_note)
        ll.addLayout(clock_field)
        ll.addLayout(field("대기 전환 조건", idle_row))
        ll.addStretch(1)
        ll.addWidget(divider())
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addWidget(self.send_btn)
        btns.addWidget(self.show_btn)
        btns.addStretch()
        btns.addWidget(self.reset_btn)
        ll.addLayout(btns)
        ll.addWidget(self.progress)
        ll.addWidget(self.result)

        right = QFrame()
        right.setObjectName("previewDock")
        right.setFixedWidth(392)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(24, 22, 24, 22)
        rl.setSpacing(16)
        size_badge = QLabel("160×128 · 2×")
        size_badge.setProperty("badge", "neutral")
        rl.addLayout(panel_head("TFT 미리보기", size_badge))
        rl.addWidget(divider())
        bezel = QFrame()
        bezel.setObjectName("tftBezel")
        bz = QVBoxLayout(bezel)
        bz.setContentsMargins(6, 6, 6, 6)
        bz.addWidget(self.preview)
        rl.addWidget(bezel, 0, Qt.AlignHCenter)
        rl.addWidget(self.info)
        rl.addWidget(label("이미지는 보드에 저장되어 PC 없이도 재생됩니다. 시계는 앱과 한 번 연결된 뒤부터 나옵니다.", "muted", True))
        rl.addStretch()

        self.setObjectName("tabPage")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(left, 1)
        lay.addWidget(right)

        self._show_clock()
        if self.path.text():
            self._convert()

    # ---- 내부 ----
    def _show_clock(self) -> None:
        on = self.clock.isChecked()
        self.clock_pos.setEnabled(on)
        nothing = not on and not self.path.text().strip()
        self.clock_note.setText(
            "시계를 끄고 이미지도 없으면 보여 줄 것이 없어 대기화면으로 바뀌지 않습니다. 이미지를 골라 보드로 전송하세요." if nothing else
            "이미지나 GIF 위에 겹쳐 보여 줍니다. 이미지가 없으면 시계만 나옵니다. 바로 저장됩니다." if on else
            "시계 없이 이미지만 보여 줍니다. 바로 저장됩니다.")
        set_prop(self.clock_note, "state", "err" if nothing else "")
        self.preview.set_clock(self.clock.isChecked(), self.clock_pos.currentData())

    def _reset(self) -> None:
        if QMessageBox.question(self, "대기화면 초기화",
                                "대기화면 설정을 처음 상태로 되돌리고, 보드에 저장된 대기화면 이미지도 지울까요?"
                                ) != QMessageBox.Yes:
            return
        self.idle.clear()
        self.idle.update(copy.deepcopy(config.DEFAULT_CONFIG["idle"]))
        for w in (self.path, self.mode, self.enabled, self.minutes, self.clock, self.clock_pos):
            w.blockSignals(True)
        self.path.setText("")
        self.mode.setCurrentIndex(max(0, self.mode.findData("fit")))
        secs = int(self.idle.get("seconds", 300))
        self.enabled.setChecked(secs > 0)
        self.minutes.setValue(max(1, min(60, round(secs / 60))))
        self.minutes.setEnabled(secs > 0)
        self.clock.setChecked(True)
        self.clock_pos.setCurrentIndex(self.clock_pos.findData("center"))
        self.clock_pos.setEnabled(True)
        for w in (self.path, self.mode, self.enabled, self.minutes, self.clock, self.clock_pos):
            w.blockSignals(False)
        self.gif = None
        if self._movie:
            self._movie.stop()
        self.preview.setMovie(None)
        self._show_clock()
        self.info.setVisible(False)
        set_prop(self.result, "state", "info")
        self.result.setText("초기화했습니다.")
        self.result.setVisible(True)
        self.reset_requested.emit()
        self.settings_changed.emit()

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "대기화면 이미지 선택", "",
                                              "이미지 (*.gif *.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            self.path.setText(path)
            self._convert()

    def _convert(self) -> None:
        p = self.path.text().strip().strip('"')
        self.gif = None
        if not p:
            self._show_clock()
            return
        try:
            self.gif, info = media.convert(p, self.mode.currentData())
        except Exception as e:  # noqa: BLE001 - 잘못된 파일 등
            self.info.setText(f"변환 실패: {e}")
            self.info.setVisible(True)
            self.preview.setMovie(None)
            self.preview.set_clock(self.clock.isChecked(), self.clock_pos.currentData())
            return
        stored = imagestore.import_image(p)  # 원본을 지우거나 옮겨도 다시 보낼 수 있게 앱 폴더로 복사
        if stored != p:
            self.path.blockSignals(True)
            self.path.setText(stored)
            self.path.blockSignals(False)
        self._show_clock()
        self.idle["media"] = stored
        self.idle["mode"] = self.mode.currentData()
        self.settings_changed.emit()
        self.info.setText(f"{info['frames']}프레임 · {info['bytes'] / 1024:.0f}KB · {info['colors']}색"
                          + (f" · 프레임 1/{info['step']}로 줄임" if info["step"] > 1 else ""))
        self.info.setVisible(True)
        self._buffer = QBuffer()
        self._buffer.setData(QByteArray(self.gif))
        self._buffer.open(QIODevice.ReadOnly)
        self._movie = QMovie(self._buffer, QByteArray(b"gif"))
        self._movie.setScaledSize(self.preview.size() - QSize(4, 4))
        self.preview.setMovie(self._movie)
        self._movie.start()

    def _settings(self) -> None:
        self.idle["seconds"] = self.minutes.value() * 60 if self.enabled.isChecked() else 0
        self.idle["clock"] = self.clock.isChecked()
        self.idle["clock_pos"] = self.clock_pos.currentData()
        self._show_clock()
        self.settings_changed.emit()

    def _send(self) -> None:
        if not self.gif:
            QMessageBox.warning(self, "Macropad", "먼저 이미지를 선택하세요.")
            return
        self.send_requested.emit(self.gif)

    # ---- 진행 상태 (App이 호출) ----
    def started(self, total: int) -> None:
        self.send_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, total)
        self.progress.setValue(0)
        set_prop(self.result, "state", "info")
        self.result.setText("전송 중...")
        self.result.setVisible(True)

    def on_progress(self, sent: int, total: int) -> None:
        self.progress.setValue(sent)
        self.result.setText(f"전송 중... {sent * 100 // max(total, 1)}% ({sent // 1024:,} / {total // 1024:,} KB)")

    def on_done(self, ok: bool, msg: str) -> None:
        self.send_btn.setEnabled(True)
        self.progress.setVisible(False)
        set_prop(self.result, "state", "ok" if ok else "err")
        self.result.setText(msg)
        self.result.setVisible(True)


class MainWindow(QWidget):
    config_changed = Signal()
    profile_activated = Signal(int)
    ota_requested = Signal(str)
    hidden_to_tray = Signal()  # 창을 닫아 트레이로 갔을 때 (첫 1회 안내용)

    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle("Macropad")
        self.setObjectName("mainWindow")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint
                            | Qt.WindowMaximizeButtonHint)
        self.resize(1280, 740)
        self.setMinimumSize(1070, 620)
        self._native_frame = None
        self._resizer = EdgeResizer(self)

        # ---- 1단: 커스텀 타이틀바 (워드마크 + 섹션 + 상태 + 창 버튼) ----
        self.status = QLabel("○&nbsp;&nbsp;연결 안 됨")
        self.status.setTextFormat(Qt.RichText)
        self.status.setObjectName("statusBadge")
        self.status.setProperty("state", "disconnected")
        symbol = QLabel()
        symbol.setObjectName("brandSymbol")
        symbol.setFixedSize(18, 18)
        sym_path = Path(__file__).resolve().parent / "assets" / "macropad_symbol.svg"
        if sym_path.exists():
            pm = QPixmap(54, 54)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            QSvgRenderer(str(sym_path)).render(p)
            p.end()
            pm.setDevicePixelRatio(3.0)
            symbol.setPixmap(pm)
        brand = QLabel("MACROPAD")
        brand.setObjectName("brandTitle")
        bf = QFont("Segoe UI")
        bf.setPixelSize(12)
        bf.setBold(True)
        bf.setLetterSpacing(QFont.AbsoluteSpacing, 1.4)
        brand.setFont(bf)

        self.pages = QStackedWidget()
        self.pages.setObjectName("pageStack")
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        self.nav.idClicked.connect(self.pages.setCurrentIndex)

        title = TitleBar()
        title.setObjectName("titleBar")
        tl = QHBoxLayout(title)
        tl.setContentsMargins(16, 0, 0, 0)
        tl.setSpacing(0)
        tl.addWidget(symbol)
        tl.addSpacing(8)
        tl.addWidget(brand)
        tl.addSpacing(16)
        tl.addWidget(vdivider())
        tl.addSpacing(8)
        for i, name in enumerate(["키 설정", "대기화면", "매크로", "설정"]):
            if i == 3:
                tl.addSpacing(4)
                tl.addWidget(vdivider())
                tl.addSpacing(4)
            b = QPushButton(name)
            b.setProperty("role", "nav-tab")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            self.nav.addButton(b, i)
            tl.addWidget(b)
        tl.addStretch(1)
        tl.addWidget(self.status)
        tl.addSpacing(12)
        self.min_btn = WindowButton("min")
        self.min_btn.clicked.connect(self.showMinimized)
        self.max_btn = WindowButton("max")
        self.max_btn.clicked.connect(lambda: toggle_maximize(self))
        close_btn = WindowButton("close")
        close_btn.clicked.connect(self.close)
        for b in (self.min_btn, self.max_btn, close_btn):
            tl.addWidget(b, 0, Qt.AlignTop)

        # ---- 2단: 프로필 컨텍스트 바 ----
        self.tabs_bar = ProfileTabs()
        self.tabs_bar.activated.connect(self.profile_activated)
        self.tabs_bar.add_requested.connect(self._add_profile)
        self.tabs_bar.rename_requested.connect(self._rename_profile)
        self.tabs_bar.close_requested.connect(self._delete_profile)
        self.tabs_bar.reset_requested.connect(self._reset_profile)
        self.tabs_bar.moved.connect(self._move_profile)
        self.tabs_bar.color_picked.connect(self._set_profile_color)
        profile_bar = QFrame()
        profile_bar.setObjectName("profileBar")
        pl = QHBoxLayout(profile_bar)
        pl.setContentsMargins(16, 0, 16, 0)
        pl.addWidget(self.tabs_bar, 1)

        # ---- 키 설정: 장치 무대 + 우측 인스펙터 ----
        self.grid = DeviceView()  # 완성품 모양 그래픽 (device_layout.json)
        self.editor = ActionEditor()
        self.grid.selected.connect(self._load_editor)
        self.editor.apply_requested.connect(self._apply)
        self.editor.preview_changed.connect(self._preview_icon)
        self.editor.display_changed.connect(self._save_display)
        self.editor.label_changed.connect(self._save_label)
        self.editor.glyph_changed.connect(self._save_glyph)
        self.editor.action_changed.connect(self._save_action)
        self.editor.reset_requested.connect(self._reset_input)
        self._save_timer = QTimer(self)  # 슬라이더를 끄는 동안 저장/전송이 몰리지 않게
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self.config_changed)
        self.library = LibraryPanel()
        self.library.assign_requested.connect(lambda d: self._assign_preset(d, None))
        self.grid.action_dropped.connect(lambda i, d: self._assign_preset(d, i))

        stage = QWidget()
        stage.setObjectName("stagePane")
        sl = QVBoxLayout(stage)
        sl.setContentsMargins(0, 0, 0, 14)
        sl.setSpacing(0)
        sl.addWidget(self.grid, 1)
        hint = QLabel("키 또는 왼쪽 엔코더를 클릭해 편집 · 오른쪽 엔코더는 프로필 전환 전용")
        hint.setObjectName("stageHint")
        sl.addWidget(hint, 0, Qt.AlignHCenter)
        keys_tab = QWidget()
        keys_tab.setObjectName("tabPage")
        kl = QHBoxLayout(keys_tab)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(0)
        kl.addWidget(self.library)
        kl.addWidget(stage, 1)
        kl.addWidget(self.editor)

        self.settings = SettingsPage()
        self.settings.ota_requested.connect(self.ota_requested)
        self.idle_page = IdlePage(self.cfg)
        from .macros import MacroPage  # macros.py가 이 모듈의 위젯을 쓰므로 여기서 불러온다
        self.macro_page = MacroPage(self.cfg)
        self.macro_page.changed.connect(self._macros_changed)
        self.macro_page.deleted.connect(self._macro_deleted)
        for w in (keys_tab, self.idle_page, self.macro_page, self.settings):
            self.pages.addWidget(w)
        self.nav.button(0).setChecked(True)
        self.pages.currentChanged.connect(lambda i: profile_bar.setVisible(i == 0))

        # ---- 최외곽 프레임 ----
        self.frame = QFrame()
        self.frame.setObjectName("windowFrame")
        fl = QVBoxLayout(self.frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        fl.addWidget(title)
        fl.addWidget(profile_bar)
        fl.addWidget(self.pages, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.frame)
        self.toast = Toast(self.frame)

        self._sync_macros()
        self.reload_profiles()
        self.grid.select(0)

    @property
    def active(self) -> int:
        return self.cfg["active"]

    # ---- 외부에서 호출 ----
    def reload_profiles(self) -> None:
        self.tabs_bar.set_profiles([p["name"] for p in self.cfg["profiles"]], self.active,
                                   [glyphs.profile_color(p).name().upper() for p in self.cfg["profiles"]])
        full = len(self.cfg["profiles"]) >= config.MAX_PROFILES
        self.tabs_bar.add_btn.setEnabled(not full)
        self.tabs_bar.add_btn.setToolTip(f"프로필은 최대 {config.MAX_PROFILES}개" if full else "프로필 추가")
        self.refresh()

    def show_profile(self, i: int) -> None:
        """엔코더 등으로 현재 프로필이 바뀌었을 때 탭과 그래픽을 맞춘다."""
        self.tabs_bar.set_current(i)
        self.refresh()

    def refresh(self) -> None:
        self.grid.set_labels([config.label_for(self.cfg, self.active, i)
                              for i in range(config.INPUT_COUNT)])
        self.grid.set_summaries([action_summary(config.resolve_input(self.cfg, self.active, i))
                                 for i in range(config.INPUT_COUNT)])
        self.grid.set_icons([self._icon_image(config.resolve_input(self.cfg, self.active, i))
                             for i in range(keyicon.KEY_CELLS)])
        self._update_look()
        self.grid.set_screen(
            profile=config.profile(self.cfg, self.active)["name"],
            prof_page=(self.active, len(self.cfg["profiles"])),
        )
        self._load_editor(self.grid.current)

    def _update_look(self) -> None:
        """기본 아이콘과 프로필 강조색을 미리보기에 반영."""
        color = glyphs.profile_color(config.profile(self.cfg, self.active))
        on = bool(self.cfg.get("tft_glyphs", True))
        self.grid.set_look([glyphs.resolve(config.resolve_input(self.cfg, self.active, i), on)
                            for i in range(keyicon.KEY_CELLS)], color)
        self.editor.disp.set_look(color, on)
        self.idle_page.preview.accent = color

    def _set_profile_color(self, i: int, color: str) -> None:
        if not 0 <= i < len(self.cfg["profiles"]):
            return
        self.cfg["profiles"][i]["color"] = color
        self.reload_profiles()
        self._save_timer.stop()
        self.config_changed.emit()

    def _save_glyph(self, idx: int, g: dict) -> None:
        if not 0 <= idx < keyicon.KEY_CELLS:
            return
        inputs = config.profile(self.cfg, self.active).setdefault("inputs", {})
        inp = inputs.setdefault(str(idx), {"label": self.editor.label.text().strip(),
                                           "action": {"type": "none", "value": ""}})
        inp["glyph"] = dict(g)
        self._update_look()
        self._save_timer.start()

    def set_status(self, text: str, conn: str = "") -> None:
        dot = '<span style="color:#22C55E">●</span>' if conn else "○"
        self.status.setText(f"{dot}&nbsp;&nbsp;{text}")
        set_prop(self.status, "state", "connected" if conn else "disconnected")
        self.grid.set_screen(conn=conn)

    def flash_input(self, idx: int) -> None:
        self.grid.flash(idx)

    # ---- 프로필 탭 ----
    def _add_profile(self) -> None:
        if len(self.cfg["profiles"]) >= config.MAX_PROFILES:
            QMessageBox.information(self, "Macropad",
                                    f"프로필은 최대 {config.MAX_PROFILES}개까지 만들 수 있습니다.")
            return
        name, ok = QInputDialog.getText(self, "프로필 추가", "프로필 이름:",
                                        text=config.unique_name(self.cfg))
        name = name.strip()
        if not ok or not name:
            return
        self.cfg["profiles"].append(config.new_profile(self.cfg, name))
        self.cfg["active"] = len(self.cfg["profiles"]) - 1
        self.reload_profiles()
        self.profile_activated.emit(self.active)

    def _rename_profile(self, i: int) -> None:
        prof = self.cfg["profiles"][i]
        name, ok = QInputDialog.getText(self, "이름 변경", "프로필 이름:", text=prof["name"])
        name = name.strip()
        if ok and name:
            prof["name"] = name
            self.reload_profiles()
            self.config_changed.emit()

    def _delete_profile(self, i: int) -> None:
        """확인 창 없이 바로 지우고, 5초 동안 [되돌리기]를 보여 준다."""
        if len(self.cfg["profiles"]) <= 1:
            QMessageBox.information(self, "Macropad", "프로필은 최소 1개가 있어야 합니다.")
            return
        prev_active = self.active
        removed = self.cfg["profiles"].pop(i)
        if self.active > i or self.active >= len(self.cfg["profiles"]):
            self.cfg["active"] = max(0, self.active - 1)
        self.reload_profiles()
        self.profile_activated.emit(self.active)

        def undo() -> None:
            if len(self.cfg["profiles"]) >= config.MAX_PROFILES:
                return
            self.cfg["profiles"].insert(min(i, len(self.cfg["profiles"])), removed)
            self.cfg["active"] = prev_active
            self.reload_profiles()
            self.profile_activated.emit(self.active)

        self.toast.show_message(f"'{removed['name']}' 프로필을 삭제했습니다.", "되돌리기", undo)

    def _reset_profile(self, i: int) -> None:
        prof = self.cfg["profiles"][i]
        if QMessageBox.question(self, "키 설정 초기화",
                                f"'{prof['name']}' 프로필의 키 설정을 처음 상태로 되돌릴까요?\n"
                                "(이름, 동작, TFT 표시 모두)") != QMessageBox.Yes:
            return
        before = copy.deepcopy(prof.get("inputs", {}))
        prof["inputs"] = copy.deepcopy(config.DEFAULT_CONFIG["profiles"][0]["inputs"])
        self._after_reset()

        def undo() -> None:
            prof["inputs"] = before
            self._after_reset()

        self.toast.show_message(f"'{prof['name']}' 프로필을 초기화했습니다.", "되돌리기", undo)

    def _reset_input(self, idx: int) -> None:
        prof = config.profile(self.cfg, self.active)
        inputs = prof.setdefault("inputs", {})
        before = copy.deepcopy(inputs.get(str(idx)))
        default = config.DEFAULT_CONFIG["profiles"][0]["inputs"].get(str(idx))
        if default:
            inputs[str(idx)] = copy.deepcopy(default)
        else:
            inputs.pop(str(idx), None)
        self._after_reset()

        def undo() -> None:
            if before is None:
                inputs.pop(str(idx), None)
            else:
                inputs[str(idx)] = before
            self._after_reset()

        self.toast.show_message(f"{config.INPUT_NAMES[idx]}을(를) 초기화했습니다.", "되돌리기", undo)

    def _after_reset(self) -> None:
        self.refresh()
        self._save_timer.stop()
        self.config_changed.emit()

    def _move_profile(self, frm: int, to: int) -> None:
        profs = self.cfg["profiles"]
        active_prof = profs[self.active]
        profs.insert(to, profs.pop(frm))
        self.cfg["active"] = profs.index(active_prof)
        self.config_changed.emit()

    # ---- 키 편집 ----
    def _load_editor(self, idx: int) -> None:
        self.library.set_target(config.INPUT_NAMES[idx])
        self.editor.load(idx, config.resolve_input(self.cfg, self.active, idx), False)

    def _apply(self, idx: int, inp: dict) -> None:
        prof = config.profile(self.cfg, self.active)
        prof.setdefault("inputs", {})[str(idx)] = copy.deepcopy(inp)
        self.refresh()
        self.grid.flash(idx)
        self._save_timer.stop()
        self.config_changed.emit()

    # ---- 동작 라이브러리 / TFT 아이콘 ----
    @staticmethod
    def _icon_image(inp: dict | None):
        d = keyicon.display_of(inp)
        return keyicon.render(d, (inp or {}).get("label", "")) if d.get("custom") else None

    def _preview_icon(self, idx: int, inp: dict) -> None:
        if idx < keyicon.KEY_CELLS:
            self.grid.set_icon(idx, self._icon_image(inp))

    def flush_save(self) -> None:
        """자동 저장 대기 중이면 바로 저장 (앱 종료 시)."""
        if self._save_timer.isActive():
            self._save_timer.stop()
            self.config_changed.emit()

    def set_icon_support(self, ok: bool | None) -> None:
        self.editor.disp.fw_note.setVisible(ok is False)

    # ---- 매크로 ----
    def _sync_macros(self) -> None:
        """매크로 목록을 실행부, 동작 편집기, 라이브러리, 요약에 반영."""
        macros = self.cfg.setdefault("macros", [])
        actions.set_macros(macros)
        MACRO_NAMES.clear()
        MACRO_NAMES.update({m["id"]: m["name"] for m in macros})
        self.editor.main.set_macros(macros)
        self.library.set_macros(macros)

    def _macros_changed(self) -> None:
        self._sync_macros()
        self.grid.set_summaries([action_summary(config.resolve_input(self.cfg, self.active, i))
                                 for i in range(config.INPUT_COUNT)])
        self._save_timer.start()

    def _macro_deleted(self, macro_id: str) -> None:
        """삭제된 매크로를 쓰던 키는 '동작 없음'으로."""
        for prof in self.cfg["profiles"]:
            for inp in prof.get("inputs", {}).values():
                act = inp.get("action") or {}
                if act.get("type") == "macro" and act.get("value") == macro_id:
                    inp["action"] = {"type": "none", "value": ""}
        self.refresh()

    def _save_display(self, idx: int, d: dict) -> None:
        if not 0 <= idx < keyicon.KEY_CELLS:
            return
        inputs = config.profile(self.cfg, self.active).setdefault("inputs", {})
        inp = inputs.setdefault(str(idx), {"label": self.editor.label.text().strip(),
                                           "action": {"type": "none", "value": ""}})
        d = copy.deepcopy(d)
        if d.get("image") and not imagestore.in_store(d["image"]):  # 직접 입력한 경로도 복사본으로
            stored = imagestore.import_image(d["image"])
            if stored != d["image"]:
                d["image"] = stored
                self.editor.disp.image.blockSignals(True)
                self.editor.disp.image.setText(stored)
                self.editor.disp.image.blockSignals(False)
        inp["display"] = d
        self._save_timer.start()

    def _save_action(self, idx: int, act: dict) -> None:
        inputs = config.profile(self.cfg, self.active).setdefault("inputs", {})
        inp = inputs.setdefault(str(idx), {"label": self.editor.label.text().strip()})
        if inp.get("action") == act:
            return
        inp["action"] = copy.deepcopy(act)
        self._update_look()
        self.grid.set_summaries([action_summary(config.resolve_input(self.cfg, self.active, i))
                                 for i in range(config.INPUT_COUNT)])
        self._save_timer.start()

    def _save_label(self, idx: int, text: str) -> None:
        inputs = config.profile(self.cfg, self.active).setdefault("inputs", {})
        inp = inputs.get(str(idx))
        if inp is None:
            if not text:
                return
            inp = inputs[str(idx)] = {"label": "", "action": {"type": "none", "value": ""}}
        if inp.get("label", "") == text:
            return
        inp["label"] = text
        self.grid.set_labels([config.label_for(self.cfg, self.active, i) for i in range(config.INPUT_COUNT)])
        self._save_timer.start()

    def _assign_preset(self, data: dict, idx: int | None) -> None:
        """라이브러리 동작을 입력에 할당 (표시 설정은 유지)."""
        idx = self.grid.current if idx is None else idx
        if not 0 <= idx < config.INPUT_COUNT:
            return
        prof = config.profile(self.cfg, self.active)
        old = prof.setdefault("inputs", {}).get(str(idx)) or {}
        new = copy.deepcopy(data)
        if "display" in old:
            new["display"] = old["display"]
        if "glyph" in old:  # 켜기/끄기는 유지하고, 아이콘은 새 동작에 맞춰 자동으로
            new["glyph"] = {"on": glyphs.setting(old)["on"], "name": "auto"}
        prof["inputs"][str(idx)] = new
        self.grid.select(idx)
        self.refresh()
        self.grid.flash(idx)
        self._save_timer.stop()  # 지금 저장하므로 대기 중인 자동 저장은 불필요
        self.config_changed.emit()

    def show_page(self, i: int) -> None:
        self.nav.button(i).setChecked(True)
        self.pages.setCurrentIndex(i)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if self._native_frame is None:  # Win11: DWM 둥근 모서리 + 외곽선 (QSS 외곽선은 끔)
            self._native_frame = apply_win11_frame(self)
            set_prop(self.frame, "native", self._native_frame)

    def changeEvent(self, e) -> None:
        if e.type() == QEvent.WindowStateChange:
            set_prop(self.frame, "maximized", self.isMaximized())
            self.max_btn.set_kind("restore" if self.isMaximized() else "max")
        elif e.type() == QEvent.ActivationChange:
            set_prop(self.frame, "inactive", not self.isActiveWindow())
            if self._native_frame:
                apply_win11_frame(self, "#262930" if self.isActiveWindow() else "#1A1C20")
        super().changeEvent(e)

    def closeEvent(self, e) -> None:  # 창을 닫아도 트레이에 남는다
        e.ignore()
        self.hide()
        self.hidden_to_tray.emit()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if hasattr(self, "toast"):
            self.toast.reposition()
