"""설정 창: 키 그리드 + 동작 편집 패널 + 로그."""

from __future__ import annotations

import copy
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QRegularExpression, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMovie, QPainter, QPixmap, QRegularExpressionValidator
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog,
                               QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSlider,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QStackedWidget, QTabBar, QToolButton,
                               QProgressBar, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from . import actions, config, keyicon, media
from .device_view import DeviceView
from .library import LibraryPanel
from .theme import set_prop
from .titlebar import EdgeResizer, TitleBar, WindowButton, apply_win11_frame, toggle_maximize

ACTION_TYPES = [("keys", "단축키"), ("text", "텍스트 입력"), ("run", "프로그램/파일/URL 실행"),
                ("media", "미디어 키"), ("none", "없음")]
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
    return ""


def variant(btn: QPushButton, v: str, min_w: int | None = None) -> QPushButton:
    btn.setProperty("variant", v)
    btn.setCursor(Qt.PointingHandCursor)
    if min_w:
        btn.setMinimumWidth(min_w)
    btn.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return btn


class KeyRecorder(QLineEdit):
    """녹화 중에 누른 키 조합을 'ctrl+shift+p' 형식으로 입력한다."""

    recording_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.recording = False
        self.setProperty("mono", True)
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
        self.setPlaceholderText("원하는 키 조합을 누르세요..." if on else HINT)
        set_prop(self, "recording", on)
        self.recording_changed.emit(on)

    def focusOutEvent(self, e) -> None:
        if self.recording:
            self._set_recording(False)
        super().focusOutEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        if not self.recording:
            return super().keyPressEvent(e)
        if e.key() in _MOD_KEYS:
            return
        name = _QT_KEYS.get(e.key())
        if not name:
            return
        mods = []
        m = e.modifiers()
        if m & Qt.ControlModifier:
            mods.append("ctrl")
        if m & Qt.ShiftModifier:
            mods.append("shift")
        if m & Qt.AltModifier:
            mods.append("alt")
        if m & Qt.MetaModifier:
            mods.append("win")
        self.setText("+".join(mods + [name]))
        self._set_recording(False)


class ActionFields(QWidget):
    """동작 하나(종류 + 내용)를 편집하는 위젯. 짧게 누름/길게 누름에서 같이 쓴다."""

    def __init__(self) -> None:
        super().__init__()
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

        self.stack = QStackedWidget()
        def top(w: QWidget) -> QWidget:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.addWidget(w, 0, Qt.AlignTop)
            return box

        self.pages = {"keys": keys_page, "text": top(self.text), "run": top(run_page), "media": top(self.media),
                      "none": top(label("이 입력에는 동작이 없습니다.", "muted"))}
        for w in self.pages.values():
            self.stack.addWidget(w)
        self.type.currentIndexChanged.connect(self._page_changed)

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

    def set_action(self, act: dict | None) -> None:
        act = act or {"type": "none", "value": ""}
        t, v = act.get("type", "none"), act.get("value", "")
        self.type.setCurrentIndex(max(0, self.type.findData(t)))
        self.keys.setText(v if t == "keys" else "")
        self.text.setPlainText(v if t == "text" else "")
        self.run.setText(v if t == "run" else "")
        self.media.setCurrentIndex(max(0, self.media.findData(v if t == "media" else "vol_up")))
        self._page_changed()

    def action(self) -> dict:
        t = self.type.currentData()
        v = {"keys": self.keys.text().strip(), "text": self.text.toPlainText(),
             "run": self.run.text().strip(), "media": self.media.currentData(), "none": ""}[t]
        return {"type": t, "value": v}

    @staticmethod
    def validate(act: dict) -> str | None:
        if act["type"] == "keys":
            if not act["value"]:
                return "단축키를 입력하세요."
            try:
                actions.parse_keys(act["value"])
            except ValueError as e:
                return str(e)
        if act["type"] in ("text", "run") and not act["value"]:
            return "내용을 입력하세요."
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


class DisplayFields(QWidget):
    """TFT 키 칸 표시: 이미지, 배경색, 글자색/크기/위치, 외곽선. 미리보기는 실제 51x38의 3배."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._label = ""
        self._loading = False
        self.custom = QCheckBox("사용자 지정 아이콘 사용")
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
        side.addWidget(self.custom)
        side.addWidget(label(f"실제 {keyicon.CELL_W}×{keyicon.CELL_H}px · 2배 미리보기", "muted"))
        side.addWidget(label("변경하면 바로 저장됩니다.", "muted"))
        side.addWidget(self.warn)
        self.fw_note = label("보드 펌웨어를 0.7.0 이상으로 업데이트해야 TFT에 표시됩니다.", "muted", True)
        set_prop(self.fw_note, "state", "err")
        self.fw_note.setVisible(False)
        side.addWidget(self.fw_note)
        side.addStretch()
        top.addLayout(side, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addLayout(top)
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
            self.image.setText(path)

    def set_label(self, text: str) -> None:
        self._label = text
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
        self.form.setEnabled(self.custom.isChecked())
        self.size_lb.setText(f"{self.size.value()}px")
        self._render()
        self.changed.emit()

    def _render(self) -> None:
        d = self.display()
        if not d["custom"]:  # 보드 기본 표시를 흉내 (회색 칸 + 흰 글자 16px)
            d = dict(keyicon.DEFAULT_DISPLAY, custom=True, bg="#202020", font_px=15, outline=False, image="")
        img = keyicon.render(d, self._label, 2)
        self.preview.setPixmap(QPixmap.fromImage(img))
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

    apply_requested = Signal(int, dict)  # 입력 번호, {"label", "action", "display"}
    test_requested = Signal(dict)        # action
    preview_changed = Signal(int, object)  # 입력 번호, 표시 설정 (적용 전 미리보기)
    display_changed = Signal(int, dict)    # TFT 표시는 [적용] 없이 바로 저장
    label_changed = Signal(int, str)       # 화면 이름도 바로 저장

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

        self.test_btn = variant(QPushButton("테스트 실행"), "secondary", 92)
        self.test_btn.clicked.connect(self._test)
        apply_btn = variant(QPushButton("동작 적용"), "primary", 104)
        apply_btn.setDefault(True)
        apply_btn.clicked.connect(self._apply)
        self.apply_btn = apply_btn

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
        btns.addStretch()
        btns.addWidget(self.test_btn)
        btns.addWidget(apply_btn)
        lay.addLayout(btns)

    def load(self, idx: int, inp: dict | None, inherited: bool = False) -> None:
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
        self.disp.blockSignals(False)
        self.main.set_action(inp.get("action"))

    def _seg_changed(self, i: int) -> None:
        self.pages.setCurrentIndex(i)
        for w in (self.test_btn, self.apply_btn, self.btn_div):  # TFT 표시는 자동 저장이라 버튼 불필요
            w.setVisible(i == 0)

    def _preview_input(self) -> dict:
        return {"label": self.label.text().strip(), "display": self.disp.display()}

    def current(self) -> dict:
        cur = {"label": self.label.text().strip(), "action": self.main.action()}
        if self.idx < keyicon.KEY_CELLS:
            cur["display"] = self.disp.display()
        return cur

    def _apply(self) -> None:
        inp = self.current()
        err = ActionFields.validate(inp["action"])
        if err:
            self.seg_group.button(0).setChecked(True)
            self.pages.setCurrentIndex(0)
            QMessageBox.warning(self, "Macropad", err)
            return
        self.apply_requested.emit(self.idx, inp)

    def _test(self) -> None:
        act = self.main.action()
        err = ActionFields.validate(act)
        if err:
            QMessageBox.warning(self, "Macropad", err)
            return
        self.test_requested.emit(act)


class ProfileTabs(QWidget):
    """브라우저처럼 프로필 탭 + [+] 버튼. 더블클릭 = 이름 변경, x = 삭제, 드래그 = 순서 변경."""

    activated = Signal(int)        # 탭 선택 (현재 프로필 변경)
    add_requested = Signal()
    rename_requested = Signal(int)
    close_requested = Signal(int)
    moved = Signal(int, int)       # from, to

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
        self.bar.setElideMode(Qt.ElideRight)
        self.bar.currentChanged.connect(lambda i: i >= 0 and self.activated.emit(i))
        self.bar.tabBarDoubleClicked.connect(lambda i: i >= 0 and self.rename_requested.emit(i))
        self.bar.tabMoved.connect(self.moved)
        add = QToolButton(text="+")
        add.setObjectName("profileAddBtn")
        add.setToolTip("프로필 추가")
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(self.add_requested)
        self.add_btn = add
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(label("프로필", "section-prefix"))
        lay.addWidget(self.bar, 0)
        lay.addWidget(add)
        lay.addStretch(1)

    def set_profiles(self, names: list[str], current: int) -> None:
        self.bar.blockSignals(True)
        while self.bar.count():
            self.bar.removeTab(0)
        for n in names:
            i = self.bar.addTab(n)
            self.bar.setTabToolTip(i, "더블클릭: 이름 변경 · 드래그: 순서 변경")
            if len(names) > 1:  # 프로필이 하나면 삭제 버튼을 숨김
                x = QToolButton(text="×")
                x.setObjectName("profileCloseBtn")
                x.setToolTip("프로필 삭제")
                x.setCursor(Qt.PointingHandCursor)
                x.clicked.connect(lambda _=False, b=x: self._close_clicked(b))
                self.bar.setTabButton(i, QTabBar.RightSide, x)
        self.bar.setCurrentIndex(current)
        self.bar.blockSignals(False)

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


FIRMWARE_DEFAULT = Path(__file__).resolve().parent.parent / "firmware" / ".pio" / "build" / "esp32dev" / "firmware.bin"


class SettingsPage(QWidget):
    """설정 탭: 펌웨어 업데이트."""

    ota_requested = Signal(str)  # 펌웨어 파일 경로
    accel_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("tabPage")
        self.fw_path = QLineEdit(str(FIRMWARE_DEFAULT))
        browse = variant(QPushButton("찾기"), "secondary", 72)
        browse.clicked.connect(self._browse)
        self.fw_info = label("", "muted")
        self.update_btn = variant(QPushButton("펌웨어 업데이트"), "primary", 148)
        self.update_btn.clicked.connect(self._start)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.result = label("", "secondary")
        self.result.setVisible(False)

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

        fw, fl = card("펌웨어 업데이트 (USB)")
        fl.addWidget(label("PlatformIO로 빌드한 firmware.bin을 USB로 전송해 업데이트합니다. "
                           "BOOT 버튼 조작은 필요 없으며, 실패하면 기존 펌웨어가 그대로 유지됩니다.",
                           "secondary", True))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.fw_path, 1)
        row.addWidget(browse)
        f = field("펌웨어 파일 (.bin)", row)
        f.addWidget(self.fw_info)
        fl.addLayout(f)
        fl.addWidget(divider())
        btns = QHBoxLayout()
        btns.addWidget(self.update_btn)
        btns.addStretch()
        fl.addLayout(btns)
        fl.addWidget(self.progress)
        fl.addWidget(self.result)

        column = QWidget()
        column.setObjectName("settingsColumn")
        column.setMaximumWidth(820)
        cl = QVBoxLayout(column)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(16)
        cl.addWidget(dev)
        cl.addWidget(fw)
        cl.addStretch()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(32, 24, 32, 24)
        lay.addStretch(0)
        lay.addWidget(column, 1)
        lay.addStretch(0)
        self.fw_path.textChanged.connect(self._show_info)
        self._show_info()

    def set_board_version(self, v: str) -> None:
        self.board_version.setText(f"보드 펌웨어: {v or '-'}")

    def _show_info(self) -> None:
        p = Path(self.fw_path.text().strip().strip('"'))
        if p.is_file():
            t = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            self.fw_info.setText(f"{p.stat().st_size:,} 바이트 · 빌드 {t}")
        else:
            self.fw_info.setText("파일이 없습니다. 먼저 pio run -e esp32dev 로 빌드하세요.")

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "펌웨어 파일 선택", str(FIRMWARE_DEFAULT.parent),
                                              "펌웨어 (*.bin)")
        if path:
            self.fw_path.setText(path)

    def _start(self) -> None:
        p = Path(self.fw_path.text().strip().strip('"'))
        if not p.is_file():
            QMessageBox.warning(self, "Macropad", "펌웨어 파일이 없습니다.")
            return
        if QMessageBox.question(self, "펌웨어 업데이트",
                                f"{p.name}로 업데이트할까요?\n진행 중에는 USB를 뽑지 마세요.") != QMessageBox.Yes:
            return
        self.ota_requested.emit(str(p))

    # ---- 진행 상태 (App이 호출) ----
    def ota_started(self, total: int) -> None:
        self.update_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, total)
        self.progress.setValue(0)
        set_prop(self.result, "state", "info")
        self.result.setText("전송 중...")
        self.result.setVisible(True)

    def ota_progress(self, sent: int, total: int) -> None:
        self.progress.setValue(sent)
        self.result.setText(f"전송 중... {sent * 100 // max(total, 1)}% ({sent // 1024:,} / {total // 1024:,} KB)")

    def ota_done(self, ok: bool, msg: str) -> None:
        self.update_btn.setEnabled(True)
        self.progress.setVisible(False)
        set_prop(self.result, "state", "ok" if ok else "err")
        self.result.setText(msg)
        self.result.setVisible(True)


class IdlePage(QWidget):
    """대기화면 탭: 이미지/GIF 선택, 160x128 미리보기, 대기 시간, 보드로 전송."""

    send_requested = Signal(bytes)     # 변환된 GIF
    preview_requested = Signal()       # 보드에서 지금 대기화면 보기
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

        self.preview = QLabel("이미지를 선택하세요")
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
        self.wake = QCheckBox("대기 중 첫 입력도 동작 실행 (끄면 깨우기만 함)")
        self.wake.setChecked(bool(self.idle.get("wake_executes", False)))
        self.wake.toggled.connect(self._settings)

        self.send_btn = variant(QPushButton("보드로 전송"), "primary", 120)
        self.send_btn.clicked.connect(self._send)
        self.show_btn = variant(QPushButton("지금 대기화면 보기"), "secondary")
        self.show_btn.clicked.connect(self.preview_requested)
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
        cond = field("대기 전환 조건", idle_row)
        cond.addSpacing(4)
        cond.addWidget(self.wake)
        ll.addLayout(cond)
        ll.addStretch(1)
        ll.addWidget(divider())
        btns = QHBoxLayout()
        btns.setSpacing(8)
        btns.addWidget(self.send_btn)
        btns.addWidget(self.show_btn)
        btns.addStretch()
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
        rl.addWidget(label("변환된 이미지는 보드 플래시에 저장되어 PC 없이도 재생됩니다.", "muted", True))
        rl.addStretch()

        self.setObjectName("tabPage")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(left, 1)
        lay.addWidget(right)

        if self.path.text():
            self._convert()

    # ---- 내부 ----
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
            return
        try:
            self.gif, info = media.convert(p, self.mode.currentData())
        except Exception as e:  # noqa: BLE001 - 잘못된 파일 등
            self.info.setText(f"변환 실패: {e}")
            self.info.setVisible(True)
            self.preview.setText("이미지를 선택하세요")
            return
        self.idle["media"] = p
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
        self.idle["wake_executes"] = self.wake.isChecked()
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
    test_requested = Signal(dict)
    ota_requested = Signal(str)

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
        for i, name in enumerate(["키 설정", "대기화면", "설정", "로그"]):
            if i == 2:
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
        self.tabs_bar.moved.connect(self._move_profile)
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
        self.editor.test_requested.connect(self.test_requested)
        self.editor.preview_changed.connect(self._preview_icon)
        self.editor.display_changed.connect(self._save_display)
        self.editor.label_changed.connect(self._save_label)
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

        # ---- 로그: 툴바 + 풀-블리드 콘솔 ----
        self.log_view = QPlainTextEdit(readOnly=True)
        self.log_view.setObjectName("logView")
        self.log_view.setMaximumBlockCount(1000)
        self.log_view.setPlaceholderText("아직 기록이 없습니다. 보드를 연결하거나 키를 누르면 여기에 표시됩니다.")
        copy_btn = variant(QPushButton("복사"), "ghost")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.log_view.toPlainText()))
        clear_btn = variant(QPushButton("지우기"), "ghost")
        clear_btn.clicked.connect(self.log_view.clear)
        log_bar = QFrame()
        log_bar.setObjectName("logToolbar")
        bar = QHBoxLayout(log_bar)
        bar.setContentsMargins(20, 0, 12, 0)
        bar.addWidget(label("실시간 이벤트 및 보드 통신 로그 (최대 1,000줄)", "muted"))
        bar.addStretch()
        bar.addWidget(copy_btn)
        bar.addWidget(clear_btn)
        log_tab = QWidget()
        log_tab.setObjectName("tabPage")
        ll = QVBoxLayout(log_tab)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)
        ll.addWidget(log_bar)
        ll.addWidget(self.log_view, 1)

        self.settings = SettingsPage()
        self.settings.ota_requested.connect(self.ota_requested)
        self.idle_page = IdlePage(self.cfg)
        for w in (keys_tab, self.idle_page, self.settings, log_tab):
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

        self.reload_profiles()
        self.grid.select(0)

    @property
    def active(self) -> int:
        return self.cfg["active"]

    # ---- 외부에서 호출 ----
    def reload_profiles(self) -> None:
        self.tabs_bar.set_profiles([p["name"] for p in self.cfg["profiles"]], self.active)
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
        self.grid.set_screen(profile=config.profile(self.cfg, self.active)["name"])
        self._load_editor(self.grid.current)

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
        if len(self.cfg["profiles"]) <= 1:
            QMessageBox.information(self, "Macropad", "프로필은 최소 1개가 있어야 합니다.")
            return
        name = self.cfg["profiles"][i]["name"]
        if QMessageBox.question(self, "프로필 삭제", f"'{name}' 프로필을 삭제할까요?") != QMessageBox.Yes:
            return
        del self.cfg["profiles"][i]
        if self.active > i or self.active >= len(self.cfg["profiles"]):
            self.cfg["active"] = max(0, self.active - 1)
        self.reload_profiles()
        self.profile_activated.emit(self.active)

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

    def _save_display(self, idx: int, d: dict) -> None:
        if not 0 <= idx < keyicon.KEY_CELLS:
            return
        inputs = config.profile(self.cfg, self.active).setdefault("inputs", {})
        inp = inputs.setdefault(str(idx), {"label": self.editor.label.text().strip(),
                                           "action": {"type": "none", "value": ""}})
        inp["display"] = copy.deepcopy(d)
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
        prof["inputs"][str(idx)] = new
        self.grid.select(idx)
        self.refresh()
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
