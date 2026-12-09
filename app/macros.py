"""매크로 탭: 매크로 목록 + 단계 편집. 저장한 매크로는 키 설정 화면의 동작 라이브러리 '매크로' 분류에서 키에 할당한다."""

from __future__ import annotations

import copy

from PySide6.QtCore import QRegularExpression, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QFontMetrics, QPainter, QRegularExpressionValidator
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QSizePolicy, QSpinBox, QStackedWidget, QStyle, QStyledItemDelegate,
                               QToolButton, QVBoxLayout, QWidget)

from . import actions, config
from .library import PRESETS
from .theme import set_prop
from .ui import MEDIA_NAMES, KeyRecorder, divider, field, label, panel_head, variant

BUTTONS = [("left", "왼쪽"), ("right", "오른쪽"), ("middle", "가운데 (휠 클릭)")]
DEFAULTS = {"keys": "", "text": "", "run": "", "media": "play_pause", "delay": 200,
            "mouse": {"button": "left", "double": False, "pos": None}, "wheel": -3}

STEP_NAMES = dict(config.MACRO_STEP_TYPES)


def step_text(step: dict) -> str:
    """단계 목록에 보여 줄 한 줄 요약."""
    t, v = step.get("type"), step.get("value", "")
    if t == "delay":
        return f"{int(v or 0):,} ms 기다리기"
    if t == "mouse":
        v = v or {}
        b = dict(BUTTONS).get(v.get("button", "left"), "왼쪽").split(" ")[0]
        where = f"({v['pos'][0]}, {v['pos'][1]})" if v.get("pos") else "현재 위치"
        return f"{b} {'더블클릭' if v.get('double') else '클릭'} · {where}"
    if t == "wheel":
        n = int(v or 0)
        return f"{'위로' if n > 0 else '아래로'} {abs(n)}칸"
    if t == "media":
        return dict(MEDIA_NAMES).get(v, v)
    if t == "text":
        s = str(v).replace("\n", " ")
        return f'"{s[:40]}{"…" if len(s) > 40 else ""}"' if s else "(비어 있음)"
    return str(v) or "(비어 있음)"


class StepEditor(QWidget):
    """선택한 단계 하나의 내용 편집."""

    changed = Signal(dict)  # {"type", "value"}

    def __init__(self) -> None:
        super().__init__()
        self._loading = False
        self.keys = KeyRecorder()
        rec = variant(QPushButton("녹화"), "secondary", 72)
        rec.clicked.connect(self.keys.start)
        self.keys.recording_changed.connect(lambda on: (rec.setText("취소" if on else "녹화"),
                                                        set_prop(rec, "recording", on)))
        keys_row = QHBoxLayout()
        keys_row.setSpacing(8)
        keys_row.addWidget(self.keys, 1)
        keys_row.addWidget(rec)
        keys_page = QWidget()
        kl = QVBoxLayout(keys_page)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(6)
        kl.addLayout(keys_row)
        kl.addStretch(1)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("입력할 텍스트 (한글 가능, 줄바꿈 가능)")
        self.text.setFixedHeight(72)

        self.run = QLineEdit()
        self.run.setPlaceholderText(r'예: notepad.exe  /  https://github.com  /  "C:\경로\a.exe" --옵션')
        browse = variant(QPushButton("찾기"), "secondary", 72)
        browse.clicked.connect(self._browse)
        run_page = QWidget()
        rl = QHBoxLayout(run_page)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        rl.addWidget(self.run, 1)
        rl.addWidget(browse)

        self.media = QComboBox()
        for k, n in MEDIA_NAMES:
            self.media.addItem(n, k)

        self.delay = QSpinBox()
        self.delay.setRange(0, actions.MACRO_DELAY_MAX_MS)
        self.delay.setSingleStep(50)
        self.delay.setSuffix(" ms")
        self.delay.setFixedWidth(140)
        delay_page = QWidget()
        dl = QHBoxLayout(delay_page)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.delay)
        dl.addWidget(label("다음 단계 전에 기다리는 시간 (1초 = 1000ms)", "muted"))
        dl.addStretch()

        # 마우스 클릭
        self.m_button = QComboBox()
        for k, n in BUTTONS:
            self.m_button.addItem(n, k)
        self.m_double = QCheckBox("더블 클릭")
        self.m_fixed = QCheckBox("지정한 위치에서 클릭 (끄면 현재 마우스 위치)")
        self.m_x, self.m_y = QSpinBox(), QSpinBox()
        for sp in (self.m_x, self.m_y):
            sp.setRange(-10000, 20000)
            sp.setFixedWidth(100)
        self.m_x.setPrefix("X ")
        self.m_y.setPrefix("Y ")
        self.m_pick = variant(QPushButton("3초 뒤 현재 위치 가져오기"), "secondary")
        self.m_pick.setToolTip("누른 뒤 3초 안에 클릭할 곳으로 마우스를 옮겨 두세요")
        self.m_pick.clicked.connect(self._pick_pos)
        mouse_page = QWidget()
        ml = QVBoxLayout(mouse_page)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(8)
        r1 = QHBoxLayout()
        r1.addWidget(self.m_button, 1)
        r1.addWidget(self.m_double)
        ml.addLayout(r1)
        ml.addWidget(self.m_fixed)
        r2 = QHBoxLayout()
        r2.addWidget(self.m_x)
        r2.addWidget(self.m_y)
        r2.addWidget(self.m_pick)
        r2.addStretch()
        ml.addLayout(r2)
        ml.addStretch(1)
        self.m_fixed.toggled.connect(lambda on: [w.setEnabled(on) for w in (self.m_x, self.m_y, self.m_pick)])

        # 마우스 휠
        self.wheel = QSpinBox()
        self.wheel.setRange(-50, 50)
        self.wheel.setSuffix(" 칸")
        self.wheel.setFixedWidth(120)
        wheel_page = QWidget()
        wl = QHBoxLayout(wheel_page)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(self.wheel)
        wl.addWidget(label("양수 = 위로, 음수 = 아래로", "muted"))
        wl.addStretch()

        def top(w: QWidget) -> QWidget:
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            bl.addWidget(w, 0, Qt.AlignTop)
            bl.addStretch(1)
            return box

        self.pages = {"keys": keys_page, "text": top(self.text), "run": top(run_page), "media": top(self.media),
                      "delay": top(delay_page), "mouse": mouse_page, "wheel": top(wheel_page)}
        self.stack = QStackedWidget()
        for w in self.pages.values():
            self.stack.addWidget(w)
        self.title = label("단계 내용", "field-label")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.title)
        lay.addWidget(self.stack)

        self.keys.textChanged.connect(self._emit)
        self.text.textChanged.connect(self._emit)
        self.run.textChanged.connect(self._emit)
        self.media.currentIndexChanged.connect(self._emit)
        self.delay.valueChanged.connect(self._emit)
        for sig in (self.m_button.currentIndexChanged, self.m_double.toggled, self.m_fixed.toggled,
                    self.m_x.valueChanged, self.m_y.valueChanged, self.wheel.valueChanged):
            sig.connect(self._emit)
        self.type = "keys"

    def _pick_pos(self) -> None:
        self.m_pick.setEnabled(False)
        for n in (3, 2, 1):
            QTimer.singleShot((3 - n) * 1000, lambda n=n: self.m_pick.setText(f"{n}초..."))

        def grab() -> None:
            pos = QCursor.pos()
            self.m_x.setValue(pos.x())
            self.m_y.setValue(pos.y())
            self.m_pick.setText("3초 뒤 현재 위치 가져오기")
            self.m_pick.setEnabled(True)

        QTimer.singleShot(3000, grab)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "실행할 파일 선택")
        if path:
            self.run.setText(f'"{path}"' if " " in path else path)

    def load(self, step: dict) -> None:
        self._loading = True
        self.type = step.get("type", "keys")
        v = step.get("value", "")
        self.title.setText(f"{STEP_NAMES.get(self.type, self.type)} 내용")
        self.keys.setText(v if self.type == "keys" else "")
        self.text.setPlainText(v if self.type == "text" else "")
        self.run.setText(v if self.type == "run" else "")
        self.media.setCurrentIndex(max(0, self.media.findData(v if self.type == "media" else "play_pause")))
        self.delay.setValue(int(v or 0) if self.type == "delay" else 200)
        mv = v if self.type == "mouse" and isinstance(v, dict) else DEFAULTS["mouse"]
        self.m_button.setCurrentIndex(max(0, self.m_button.findData(mv.get("button", "left"))))
        self.m_double.setChecked(bool(mv.get("double")))
        self.m_fixed.setChecked(bool(mv.get("pos")))
        self.m_x.setValue(int((mv.get("pos") or [0, 0])[0]))
        self.m_y.setValue(int((mv.get("pos") or [0, 0])[1]))
        for w in (self.m_x, self.m_y, self.m_pick):
            w.setEnabled(bool(mv.get("pos")))
        self.wheel.setValue(int(v or 0) if self.type == "wheel" else -3)
        self.stack.setCurrentWidget(self.pages.get(self.type, self.pages["keys"]))
        # 칸 높이를 지금 단계 종류에 맞춘다 (가장 큰 페이지 높이로 늘어나 단계 목록을 가리지 않게)
        self.stack.setFixedHeight(self.stack.currentWidget().sizeHint().height())
        self._loading = False

    def value(self):
        t = self.type
        if t == "mouse":
            return {"button": self.m_button.currentData(), "double": self.m_double.isChecked(),
                    "pos": [self.m_x.value(), self.m_y.value()] if self.m_fixed.isChecked() else None}
        if t == "wheel":
            return self.wheel.value()
        return {"keys": self.keys.text().strip(), "text": self.text.toPlainText(), "run": self.run.text().strip(),
                "media": self.media.currentData(), "delay": self.delay.value()}[t]

    def _emit(self, *_) -> None:
        if not self._loading:
            self.changed.emit({"type": self.type, "value": self.value()})


class _TwoLineDelegate(QStyledItemDelegate):
    """매크로 목록: 1행 이름(굵게, 밝게) / 2행 부가 정보(작게, 흐리게)."""

    def paint(self, painter, option, index) -> None:
        r = option.rect
        name, _, info = str(index.data(Qt.DisplayRole) or "").partition(chr(10))  # 1행 이름, 2행 정보
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        bg = None
        if option.state & QStyle.State_Selected:
            bg = QColor(0, 194, 224, 31)
        elif option.state & QStyle.State_MouseOver:
            bg = QColor("#1D2026")
        if bg is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(r.adjusted(0, 1, 0, -1), 6, 6)
        x, w = r.left() + 12, r.width() - 22
        f = QFont(option.font)
        f.setPixelSize(13)
        f.setWeight(QFont.DemiBold)
        fm = QFontMetrics(f)
        f2 = QFont(option.font)
        f2.setPixelSize(11)
        fm2 = QFontMetrics(f2)
        gap = 3
        top = r.top() + (r.height() - fm.height() - gap - fm2.height()) // 2
        painter.setFont(f)
        painter.setPen(QColor("#F2F4F7"))
        painter.drawText(x, top + fm.ascent(), fm.elidedText(name, Qt.ElideRight, w))
        painter.setFont(f2)
        painter.setPen(QColor("#666D7A"))
        painter.drawText(x, top + fm.height() + gap + fm2.ascent(), fm2.elidedText(info, Qt.ElideRight, w))
        painter.restore()


class MacroPage(QWidget):
    """매크로 탭. 변경하면 바로 cfg["macros"]에 반영하고 changed를 보낸다 (저장은 MainWindow가 모아서)."""

    changed = Signal()
    deleted = Signal(str)          # 매크로 id (이 매크로를 쓰던 키 정리용)

    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self.setObjectName("tabPage")
        self.cfg = cfg
        self.cfg.setdefault("macros", [])
        self._loading = False

        # ---- 왼쪽: 목록 ----
        left = QFrame()
        left.setObjectName("macroListPanel")
        left.setFixedWidth(272)
        eyebrow = label("MACROS", "eyebrow")
        self.list = QListWidget()
        self.list.setObjectName("macroList")
        self.list.setDragDropMode(QAbstractItemView.InternalMove)  # 드래그로 순서 변경
        self.list.model().rowsMoved.connect(self._list_reordered)
        self.list.currentRowChanged.connect(self._select)
        self.list.setItemDelegate(_TwoLineDelegate(self.list))
        add = variant(QPushButton("+  새 매크로"), "secondary")
        add.clicked.connect(self._add)
        self.dup_btn = variant(QPushButton("복제"), "ghost")
        self.dup_btn.clicked.connect(self._duplicate)
        self.del_btn = variant(QPushButton("삭제"), "ghost")
        self.del_btn.clicked.connect(self._delete)
        self.add_btn = add
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 22, 16, 16)
        ll.setSpacing(10)
        ll.addWidget(eyebrow)
        ll.addSpacing(-8)
        ll.addWidget(label("매크로", "card-title"))
        ll.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(add, 1)
        row.addWidget(self.dup_btn)
        row.addWidget(self.del_btn)
        ll.addLayout(row)

        # ---- 오른쪽: 편집 ----
        self.name = QLineEdit()
        self.name.setPlaceholderText("예: 회의 시작")
        self.short = QLineEdit()
        self.short.setMaxLength(config.LABEL_MAX_LEN)
        self.short.setValidator(QRegularExpressionValidator(QRegularExpression(r"[\x20-\x7E]*")))
        self.short.setPlaceholderText("예: Meet")
        # 실행 방식 (Razer Synapse / G HUB와 같은 분류)
        self.mode = QComboBox()
        for k, n in actions.MACRO_MODES:
            self.mode.addItem(n, k)
        self.count = QSpinBox()
        self.count.setRange(2, 999)
        self.count.setSuffix(" 회")
        self.count.setFixedWidth(96)
        self.interval = QSpinBox()
        self.interval.setRange(0, 10_000)
        self.interval.setSingleStep(10)
        self.interval.setSuffix(" ms")
        self.interval.setFixedWidth(110)
        self.interval.setToolTip("한 번 실행이 끝나고 다음 반복을 시작하기 전에 기다리는 시간")
        self.mode_hint = label("", "muted", True)
        self.name.textChanged.connect(self._meta_changed)
        self.short.textChanged.connect(self._meta_changed)
        for sig in (self.mode.currentIndexChanged, self.count.valueChanged, self.interval.valueChanged):
            sig.connect(self._meta_changed)
        self._release_ok = False

        self.steps = QListWidget()
        self.steps.setObjectName("stepList")
        self.steps.setMinimumHeight(150)
        self.steps.setDragDropMode(QAbstractItemView.InternalMove)
        self.steps.model().rowsMoved.connect(self._steps_reordered)
        self.steps.currentRowChanged.connect(self._step_selected)
        add_step = QToolButton()
        add_step.setObjectName("addStepBtn")
        add_step.setText("+  단계 추가")
        add_step.setPopupMode(QToolButton.InstantPopup)
        add_step.setCursor(Qt.PointingHandCursor)
        menu = QMenu(add_step)
        for k, n in config.MACRO_STEP_TYPES:
            act = QAction(n, menu)
            act.triggered.connect(lambda _=False, t=k: self._add_step(t))
            menu.addAction(act)
        menu.addSeparator()
        lib = menu.addMenu("라이브러리 동작 (자주 쓰는 동작 104개)")
        for cat, items in PRESETS:
            sub = lib.addMenu(cat)
            for name, _lb, t, v in items:
                if t == "none":
                    continue
                a = QAction(f"{name}    {v if t != 'media' else ''}".rstrip(), sub)
                a.triggered.connect(lambda _=False, t=t, v=v: self._add_step(t, v))
                sub.addAction(a)
        add_step.setMenu(menu)
        self.up_btn = variant(QPushButton("위로"), "ghost")
        self.up_btn.clicked.connect(lambda: self._move_step(-1))
        self.down_btn = variant(QPushButton("아래로"), "ghost")
        self.down_btn.clicked.connect(lambda: self._move_step(1))
        self.step_del_btn = variant(QPushButton("단계 삭제"), "ghost")
        self.step_del_btn.clicked.connect(self._delete_step)
        step_bar = QHBoxLayout()
        step_bar.setSpacing(6)
        step_bar.addWidget(label("단계", "field-label"))
        step_bar.addStretch()
        step_bar.addWidget(self.up_btn)
        step_bar.addWidget(self.down_btn)
        step_bar.addWidget(self.step_del_btn)
        step_bar.addWidget(add_step)

        self.step_edit = StepEditor()
        self.step_edit.changed.connect(self._step_changed)

        names = QHBoxLayout()
        names.setSpacing(12)
        names.addLayout(field("이름", self.name), 3)
        names.addLayout(field("화면 이름", self.short, f"영문 {config.LABEL_MAX_LEN}자"), 2)
        run_row = QHBoxLayout()
        run_row.setSpacing(10)
        run_row.addWidget(self.mode, 1)
        self.count_lb = label("횟수", "secondary")
        run_row.addWidget(self.count_lb)
        run_row.addWidget(self.count)
        self.interval_lb = label("반복 간격", "secondary")
        run_row.addWidget(self.interval_lb)
        run_row.addWidget(self.interval)
        self.run_field = field("실행 방식", run_row)
        self.run_field.addWidget(self.mode_hint)

        self.editor = QWidget()
        el = QVBoxLayout(self.editor)
        el.setContentsMargins(24, 18, 24, 14)
        el.setSpacing(10)
        self.badge = QLabel("0단계")
        self.badge.setProperty("badge", "neutral")
        el.addLayout(panel_head("매크로 편집", self.badge))
        el.addWidget(divider())
        el.addLayout(names)
        el.addLayout(self.run_field)
        el.addLayout(step_bar)
        el.addWidget(self.steps, 1)
        step_card = QFrame()
        step_card.setObjectName("stepCard")
        sc = QVBoxLayout(step_card)
        sc.setContentsMargins(12, 10, 12, 10)
        sc.addWidget(self.step_edit)
        step_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # 남는 높이는 단계 목록에
        el.addWidget(step_card)
        el.addSpacing(4)
        footer = label("자동 저장 · 중단: Esc 또는 같은 키 다시 누르기 · 할당: 키 설정 > 라이브러리 '매크로'에서 끌어다 놓기",
                       "muted")
        footer.setObjectName("macroFooter")
        el.addWidget(footer)

        self.empty = QWidget()
        em = QVBoxLayout(self.empty)
        em.addStretch()
        em.addWidget(label("매크로가 없습니다", "card-title"), 0, Qt.AlignHCenter)
        em.addWidget(label("왼쪽 [+ 새 매크로]를 눌러 여러 동작을 순서대로 실행하는 매크로를 만드세요.\n"
                           "예: 프로그램 실행 → 1초 대기 → 단축키 → 텍스트 입력", "muted"), 0, Qt.AlignHCenter)
        em.addStretch()
        self.right = QStackedWidget()
        self.right.addWidget(self.empty)
        self.right.addWidget(self.editor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(left)
        lay.addWidget(self.right, 1)
        self.reload()

    # ---- 목록 ----
    @property
    def macros(self) -> list[dict]:
        return self.cfg["macros"]

    def current(self) -> dict | None:
        i = self.list.currentRow()
        return self.macros[i] if 0 <= i < len(self.macros) else None

    def reload(self, select: int | None = None) -> None:
        row = self.list.currentRow() if select is None else select
        self.list.blockSignals(True)
        self.list.clear()
        for m in self.macros:
            it = QListWidgetItem(self._row_text(m))
            it.setData(Qt.UserRole, m["id"])
            it.setSizeHint(QSize(0, 48))
            self.list.addItem(it)
        self.list.blockSignals(False)
        if self.macros:
            self.list.setCurrentRow(max(0, min(row, len(self.macros) - 1)))
            self._select(self.list.currentRow())
        else:
            self._select(-1)
        self.add_btn.setEnabled(len(self.macros) < config.MAX_MACROS)

    MODE_HINTS = {
        "once": "키를 누르면 단계를 순서대로 1회 실행합니다.",
        "count": "정한 횟수만큼 반복합니다. (Esc 또는 다시 누르면 중단)",
        "hold": "키를 누르고 있는 동안 반복합니다. (KEY1~6 전용)",
        "toggle": "누르면 반복 시작, 다시 누르거나 Esc로 멈춥니다.",
    }

    def set_release_supported(self, ok: bool) -> None:
        self._release_ok = ok
        self._update_mode_ui()

    def _update_mode_ui(self) -> None:
        mode = self.mode.currentData()
        self.count.setVisible(mode == "count")
        self.count_lb.setVisible(mode == "count")
        repeats = mode != "once"
        self.interval.setVisible(repeats)
        self.interval_lb.setVisible(repeats)
        old_fw = mode == "hold" and not self._release_ok
        hint = ("펌웨어 0.8.1 이상 필요 — 지금 보드에서는 1회만 실행됩니다." if old_fw
                else self.MODE_HINTS.get(mode, ""))
        self.mode_hint.setText(hint)
        set_prop(self.mode_hint, "state", "err" if old_fw else "")

    @staticmethod
    def _row_text(m: dict) -> str:
        mode = actions.macro_mode(m)
        how = {"once": "한 번", "count": f"{m.get('count', 2)}회", "hold": "누르는 동안", "toggle": "토글"}[mode]
        return f"{m['name']}\n{len(m['steps'])}단계 · {how} · 화면 {m.get('label') or '-'}"

    def _refresh_row(self) -> None:
        m, i = self.current(), self.list.currentRow()
        if m and 0 <= i < self.list.count():
            self.list.item(i).setText(self._row_text(m))
        if m:
            self.badge.setText(f"{len(m['steps'])}단계")

    def _select(self, i: int) -> None:
        m = self.current()
        self.dup_btn.setEnabled(m is not None)
        self.del_btn.setEnabled(m is not None)
        self.right.setCurrentWidget(self.editor if m else self.empty)
        if not m:
            return
        self._loading = True
        self.name.setText(m["name"])
        self.short.setText(m.get("label", ""))
        mode = actions.macro_mode(m)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.count.setValue(int(m.get("count", 2)))
        self.interval.setValue(int(m.get("interval", 50)))
        self._update_mode_ui()
        self._loading = False
        self._fill_steps(0 if m["steps"] else -1)

    def _list_reordered(self, *_) -> None:
        # 드래그로 바뀐 목록 순서 -> cfg 순서 (항목에 저장한 id 기준)
        by_id = {m["id"]: m for m in self.macros}
        new = [by_id[self.list.item(i).data(Qt.UserRole)] for i in range(self.list.count())
               if self.list.item(i).data(Qt.UserRole) in by_id]
        if len(new) == len(self.macros):
            self.macros[:] = new
            self.changed.emit()

    def _add(self) -> None:
        if len(self.macros) >= config.MAX_MACROS:
            return
        self.macros.append(config.new_macro(self.cfg))
        self.reload(len(self.macros) - 1)
        self.name.setFocus()
        self.name.selectAll()
        self.changed.emit()

    def _duplicate(self) -> None:
        m = self.current()
        if not m or len(self.macros) >= config.MAX_MACROS:
            return
        dup = config.new_macro(self.cfg)
        dup.update(name=f"{m['name']} 복사본", label=m.get("label", ""), steps=copy.deepcopy(m["steps"]))
        self.macros.insert(self.list.currentRow() + 1, dup)
        self.reload(self.list.currentRow() + 1)
        self.changed.emit()

    def _delete(self) -> None:
        m = self.current()
        if not m:
            return
        used = sum(1 for p in self.cfg["profiles"] for inp in p.get("inputs", {}).values()
                   if (inp.get("action") or {}).get("type") == "macro" and inp["action"].get("value") == m["id"])
        msg = f"'{m['name']}' 매크로를 삭제할까요?"
        if used:
            msg += f"\n이 매크로를 쓰는 키 {used}개는 '동작 없음'으로 바뀝니다."
        if QMessageBox.question(self, "매크로 삭제", msg) != QMessageBox.Yes:
            return
        row = self.list.currentRow()
        self.macros.remove(m)
        self.deleted.emit(m["id"])
        self.reload(row)
        self.changed.emit()

    def _meta_changed(self) -> None:
        m = self.current()
        if self._loading or not m:
            return
        m["name"] = self.name.text().strip() or "매크로"
        m["label"] = self.short.text().strip()
        m["mode"] = self.mode.currentData()
        m["count"] = self.count.value()
        m["interval"] = self.interval.value()
        m.pop("repeat", None)
        self._update_mode_ui()
        self._refresh_row()
        self.changed.emit()

    # ---- 단계 ----
    def _fill_steps(self, select: int) -> None:
        m = self.current()
        self.steps.blockSignals(True)
        self.steps.clear()
        for n, st in enumerate(m["steps"] if m else []):
            it = QListWidgetItem(f"{n + 1}.  {STEP_NAMES.get(st.get('type'), st.get('type'))}    {step_text(st)}")
            it.setData(Qt.UserRole, n)
            self.steps.addItem(it)
        self.steps.blockSignals(False)
        if m and m["steps"]:
            self.steps.setCurrentRow(max(0, min(select, len(m["steps"]) - 1)))
        self._step_selected(self.steps.currentRow())
        self._refresh_row()

    def _step_selected(self, i: int) -> None:
        m = self.current()
        ok = bool(m) and 0 <= i < len(m["steps"])
        self.step_edit.setVisible(ok)
        for b in (self.up_btn, self.down_btn, self.step_del_btn):
            b.setEnabled(ok)
        if ok:
            self.step_edit.load(m["steps"][i])

    def _add_step(self, t: str, value=None) -> None:
        m = self.current()
        if not m:
            return
        default = copy.deepcopy(DEFAULTS[t]) if value is None else value
        i = self.steps.currentRow() + 1 if self.steps.currentRow() >= 0 else len(m["steps"])
        m["steps"].insert(i, {"type": t, "value": default})
        self._fill_steps(i)
        self.changed.emit()

    def _step_changed(self, step: dict) -> None:
        m, i = self.current(), self.steps.currentRow()
        if not m or not 0 <= i < len(m["steps"]):
            return
        m["steps"][i] = step
        self.steps.item(i).setText(f"{i + 1}.  {STEP_NAMES.get(step['type'])}    {step_text(step)}")
        self.changed.emit()

    def _move_step(self, d: int) -> None:
        m, i = self.current(), self.steps.currentRow()
        j = i + d
        if not m or not (0 <= i < len(m["steps"]) and 0 <= j < len(m["steps"])):
            return
        m["steps"][i], m["steps"][j] = m["steps"][j], m["steps"][i]
        self._fill_steps(j)
        self.changed.emit()

    def _steps_reordered(self, *_) -> None:
        m = self.current()
        if not m:
            return
        order = [self.steps.item(k).data(Qt.UserRole) for k in range(self.steps.count())]
        m["steps"][:] = [m["steps"][k] for k in order]
        self._fill_steps(self.steps.currentRow())
        self.changed.emit()

    def _delete_step(self) -> None:
        m, i = self.current(), self.steps.currentRow()
        if m and 0 <= i < len(m["steps"]):
            del m["steps"][i]
            self._fill_steps(i)
            self.changed.emit()
