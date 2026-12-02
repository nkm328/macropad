"""설정 창: 키 그리드 + 동작 편집 패널 + 로그."""

from __future__ import annotations

import copy
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRegularExpression, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMovie, QRegularExpressionValidator
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QStackedWidget, QTabBar, QTabWidget, QToolButton,
                               QProgressBar, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from . import actions, config, media
from .device_view import DeviceView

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
_MOD_KEYS = {Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta}
HINT = "예: ctrl+shift+p  (녹화 또는 직접 입력, 시스템 단축키는 직접 입력)"


class KeyRecorder(QLineEdit):
    """녹화 중에 누른 키 조합을 'ctrl+shift+p' 형식으로 입력한다."""

    def __init__(self) -> None:
        super().__init__()
        self.recording = False
        self.setPlaceholderText(HINT)
        self.setToolTip("Ctrl+Shift+Esc, Win+L 같은 Windows 시스템 단축키는 녹화되지 않습니다. "
                        "이 칸에 직접 입력하세요 (예: ctrl+shift+esc).")

    def start(self) -> None:
        self.recording = True
        self.setText("")
        self.setPlaceholderText("키 조합을 누르세요...")
        self.setFocus()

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
        self.recording = False
        self.setPlaceholderText(HINT)


class ActionFields(QWidget):
    """동작 하나(종류 + 내용)를 편집하는 위젯. 짧게 누름/길게 누름에서 같이 쓴다."""

    def __init__(self) -> None:
        super().__init__()
        self.type = QComboBox()
        for key, name in ACTION_TYPES:
            self.type.addItem(name, key)

        self.keys = KeyRecorder()
        rec = QPushButton("녹화")
        rec.clicked.connect(self.keys.start)
        keys_row = QHBoxLayout()
        keys_row.addWidget(self.keys)
        keys_row.addWidget(rec)
        keys_hint = QLabel("Ctrl+Shift+Esc, Win+L 같은 Windows 시스템 단축키는 녹화되지 않습니다.\n"
                           "칸에 직접 입력하세요 (예: ctrl+shift+esc, win+l).")
        keys_hint.setStyleSheet("color: gray")
        keys_page = QWidget()
        kl = QVBoxLayout(keys_page)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.addLayout(keys_row)
        kl.addWidget(keys_hint)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("입력할 텍스트 (한글 가능)")
        self.text.setFixedHeight(60)

        self.run = QLineEdit()
        self.run.setPlaceholderText(r'예: notepad.exe  /  https://github.com  /  "C:\경로\a.exe" --옵션')
        browse = QPushButton("찾기")
        browse.clicked.connect(self._browse)
        run_page = QWidget()
        rl = QHBoxLayout(run_page)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.run)
        rl.addWidget(browse)

        self.media = QComboBox()
        for key, name in MEDIA_NAMES:
            self.media.addItem(name, key)

        self.stack = QStackedWidget()
        self.pages = {"keys": keys_page, "text": self.text, "run": run_page, "media": self.media,
                      "none": QLabel("동작 없음")}
        for w in self.pages.values():
            w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            self.stack.addWidget(w)
        self.stack.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.type.currentIndexChanged.connect(self._page_changed)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("동작 종류", self.type)
        form.addRow("내용", self.stack)

    def _page_changed(self) -> None:
        page = self.pages[self.type.currentData()]
        self.stack.setCurrentWidget(page)
        self.stack.setFixedHeight(page.sizeHint().height())  # 페이지마다 필요한 높이만 차지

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


class ActionEditor(QGroupBox):
    """선택한 입력 하나의 이름과 동작을 편집한다."""

    apply_requested = Signal(int, dict)  # 입력 번호, {"label", "action"}
    test_requested = Signal(dict)        # action

    def __init__(self) -> None:
        super().__init__("편집")
        self.idx = 0

        self.label = QLineEdit()
        self.label.setMaxLength(config.LABEL_MAX_LEN)
        self.label.setValidator(QRegularExpressionValidator(QRegularExpression(r"[\x20-\x7E]*")))
        self.label.setPlaceholderText(f"영문/숫자 {config.LABEL_MAX_LEN}자 (TFT 표시)")
        self.main = ActionFields()

        test_btn = QPushButton("테스트 실행")
        test_btn.clicked.connect(self._test)
        apply_btn = QPushButton("적용")
        apply_btn.setDefault(True)
        apply_btn.clicked.connect(self._apply)

        name_form = QFormLayout()
        name_form.addRow("화면 이름", self.label)
        btns = QHBoxLayout()
        btns.addStretch()
        btns.addWidget(test_btn)
        btns.addWidget(apply_btn)
        lay = QVBoxLayout(self)
        lay.addLayout(name_form)
        lay.addWidget(self.main)
        lay.addStretch()
        lay.addLayout(btns)

    def load(self, idx: int, inp: dict | None, inherited: bool = False) -> None:
        self.idx = idx
        self.setTitle(f"편집: {config.INPUT_NAMES[idx]}")
        inp = inp or {}
        self.label.setText(inp.get("label", ""))
        self.main.set_action(inp.get("action"))

    def current(self) -> dict:
        return {"label": self.label.text().strip(), "action": self.main.action()}

    def _apply(self) -> None:
        inp = self.current()
        err = ActionFields.validate(inp["action"])
        if err:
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
        self.bar.setTabsClosable(True)
        self.bar.setMovable(True)
        self.bar.setExpanding(False)
        self.bar.setDocumentMode(True)
        self.bar.currentChanged.connect(lambda i: i >= 0 and self.activated.emit(i))
        self.bar.tabCloseRequested.connect(self.close_requested)
        self.bar.tabBarDoubleClicked.connect(lambda i: i >= 0 and self.rename_requested.emit(i))
        self.bar.tabMoved.connect(self.moved)
        add = QToolButton(text="+")
        add.setToolTip("프로필 추가")
        add.setAutoRaise(True)
        add.clicked.connect(self.add_requested)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(self.bar)
        lay.addWidget(add)
        lay.addStretch()

    def set_profiles(self, names: list[str], current: int) -> None:
        self.bar.blockSignals(True)
        while self.bar.count():
            self.bar.removeTab(0)
        for n in names:
            self.bar.addTab(n)
        self.bar.setCurrentIndex(current)
        self.bar.blockSignals(False)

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
        self.fw_path = QLineEdit(str(FIRMWARE_DEFAULT))
        browse = QPushButton("찾기")
        browse.clicked.connect(self._browse)
        self.fw_info = QLabel()
        self.fw_info.setStyleSheet("color: gray")
        self.update_btn = QPushButton("펌웨어 업데이트")
        self.update_btn.clicked.connect(self._start)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.result = QLabel()

        row = QHBoxLayout()
        row.addWidget(self.fw_path, 1)
        row.addWidget(browse)
        box = QGroupBox("펌웨어 업데이트 (USB)")
        bl = QVBoxLayout(box)
        desc = QLabel("PlatformIO로 빌드한 firmware.bin을 USB로 보내 업데이트합니다. "
                      "BOOT 버튼은 필요 없습니다. 실패하면 기존 펌웨어가 유지됩니다.")
        desc.setWordWrap(True)
        bl.addWidget(desc)
        bl.addLayout(row)
        bl.addWidget(self.fw_info)
        btns = QHBoxLayout()
        btns.addWidget(self.update_btn)
        btns.addWidget(self.progress, 1)
        bl.addLayout(btns)
        bl.addWidget(self.result)

        self.board_version = QLabel("보드 펌웨어: -")
        self.accel = QCheckBox("엔코더 가속: 왼쪽 엔코더를 빠르게 돌리면 동작을 2~3번 반복 실행")
        self.accel.toggled.connect(self.accel_changed)
        lay = QVBoxLayout(self)
        lay.addWidget(self.board_version)
        lay.addWidget(self.accel)
        lay.addWidget(box)
        lay.addStretch()
        self.fw_path.textChanged.connect(self._show_info)
        self._show_info()

    def set_board_version(self, v: str) -> None:
        self.board_version.setText(f"보드 펌웨어: {v or '-'}")

    def _show_info(self) -> None:
        p = Path(self.fw_path.text().strip().strip('"'))
        if p.is_file():
            t = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            self.fw_info.setText(f"{p.stat().st_size:,} 바이트, 빌드 {t}")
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
        self.result.setText("전송 중...")

    def ota_progress(self, sent: int, total: int) -> None:
        self.progress.setValue(sent)

    def ota_done(self, ok: bool, msg: str) -> None:
        self.update_btn.setEnabled(True)
        self.progress.setVisible(False)
        self.result.setStyleSheet("color: green" if ok else "color: red")
        self.result.setText(msg)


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
        self.path.setPlaceholderText("이미지 또는 GIF 파일 (png, jpg, gif, bmp, webp)")
        browse = QPushButton("찾기")
        browse.clicked.connect(self._browse)
        self.mode = QComboBox()
        for k, name in self.MODES:
            self.mode.addItem(name, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(self.idle.get("mode", "fit"))))
        self.mode.currentIndexChanged.connect(self._convert)
        self.path.editingFinished.connect(self._convert)

        self.preview = QLabel("미리보기")
        self.preview.setFixedSize(320, 256)  # 160x128의 2배
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background: black; color: gray; border: 1px solid #444;")
        self.info = QLabel()
        self.info.setStyleSheet("color: gray")

        # 대기 시간: 분 단위, 최소 1분 (너무 자주 대기화면에 들어가지 않도록). 사용 여부는 체크박스로.
        secs = int(self.idle.get("seconds", 300))
        self.enabled = QCheckBox("대기화면 사용")
        self.enabled.setChecked(secs > 0)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 60)
        self.minutes.setSuffix(" 분")
        self.minutes.setValue(max(1, min(60, round(secs / 60) if secs > 0 else 5)))
        self.minutes.setEnabled(secs > 0)
        self.enabled.toggled.connect(self.minutes.setEnabled)
        self.enabled.toggled.connect(self._settings)
        self.minutes.valueChanged.connect(self._settings)
        idle_row = QHBoxLayout()
        idle_row.addWidget(self.enabled)
        idle_row.addWidget(self.minutes)
        idle_row.addWidget(QLabel("동안 입력이 없으면 표시"))
        idle_row.addStretch()
        self.wake = QCheckBox("대기 중 첫 입력도 동작 실행 (끄면 깨우기만 함)")
        self.wake.setChecked(bool(self.idle.get("wake_executes", False)))
        self.wake.toggled.connect(self._settings)

        self.send_btn = QPushButton("보드로 전송")
        self.send_btn.clicked.connect(self._send)
        self.show_btn = QPushButton("지금 대기화면 보기")
        self.show_btn.clicked.connect(self.preview_requested)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.result = QLabel()

        row = QHBoxLayout()
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        form = QFormLayout()
        form.addRow("파일", row)
        form.addRow("크기 맞춤", self.mode)
        form.addRow("대기 시간", idle_row)
        form.addRow("", self.wake)
        btns = QHBoxLayout()
        btns.addWidget(self.send_btn)
        btns.addWidget(self.show_btn)
        btns.addWidget(self.progress, 1)

        left = QVBoxLayout()
        left.addLayout(form)
        left.addLayout(btns)
        left.addWidget(self.result)
        left.addStretch()
        right = QVBoxLayout()
        right.addWidget(self.preview)
        right.addWidget(self.info)
        right.addStretch()
        lay = QHBoxLayout(self)
        lay.addLayout(left, 1)
        lay.addLayout(right)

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
            self.preview.setText("미리보기")
            return
        self.idle["media"] = p
        self.idle["mode"] = self.mode.currentData()
        self.settings_changed.emit()
        self.info.setText(f"{info['frames']}프레임, {info['bytes'] / 1024:.0f}KB, {info['colors']}색"
                          + (f", 프레임 1/{info['step']}로 줄임" if info["step"] > 1 else ""))
        self._buffer = QBuffer()
        self._buffer.setData(QByteArray(self.gif))
        self._buffer.open(QIODevice.ReadOnly)
        self._movie = QMovie(self._buffer, QByteArray(b"gif"))
        self._movie.setScaledSize(self.preview.size())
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
        self.result.setStyleSheet("")
        self.result.setText("전송 중...")

    def on_progress(self, sent: int, total: int) -> None:
        self.progress.setValue(sent)

    def on_done(self, ok: bool, msg: str) -> None:
        self.send_btn.setEnabled(True)
        self.progress.setVisible(False)
        self.result.setStyleSheet("color: green" if ok else "color: red")
        self.result.setText(msg)


class MainWindow(QWidget):
    config_changed = Signal()
    profile_activated = Signal(int)
    test_requested = Signal(dict)
    ota_requested = Signal(str)

    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle("Macropad")
        self.resize(900, 560)

        self.status = QLabel("연결 안 됨")
        self.tabs_bar = ProfileTabs()
        self.tabs_bar.activated.connect(self.profile_activated)
        self.tabs_bar.add_requested.connect(self._add_profile)
        self.tabs_bar.rename_requested.connect(self._rename_profile)
        self.tabs_bar.close_requested.connect(self._delete_profile)
        self.tabs_bar.moved.connect(self._move_profile)
        top = QHBoxLayout()
        top.addWidget(self.tabs_bar, 1)
        top.addWidget(self.status)

        self.grid = DeviceView()  # 완성품 모양 그래픽 (device_layout.json)
        self.editor = ActionEditor()
        self.grid.selected.connect(self._load_editor)
        self.editor.apply_requested.connect(self._apply)
        self.editor.test_requested.connect(self.test_requested)

        keys_tab = QWidget()
        kl = QHBoxLayout(keys_tab)
        kl.addWidget(self.grid, 5)
        kl.addWidget(self.editor, 4)

        self.log_view = QPlainTextEdit(readOnly=True)
        self.log_view.setMaximumBlockCount(1000)

        tabs = QTabWidget()
        self.settings = SettingsPage()
        self.settings.ota_requested.connect(self.ota_requested)

        self.idle_page = IdlePage(self.cfg)

        tabs.addTab(keys_tab, "키 설정")
        tabs.addTab(self.idle_page, "대기화면")
        tabs.addTab(self.settings, "설정")
        tabs.addTab(self.log_view, "로그")

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(tabs)

        self.reload_profiles()
        self.grid.select(0)

    @property
    def active(self) -> int:
        return self.cfg["active"]

    # ---- 외부에서 호출 ----
    def reload_profiles(self) -> None:
        self.tabs_bar.set_profiles([p["name"] for p in self.cfg["profiles"]], self.active)
        self.refresh()

    def show_profile(self, i: int) -> None:
        """엔코더 등으로 현재 프로필이 바뀌었을 때 탭과 그래픽을 맞춘다."""
        self.tabs_bar.set_current(i)
        self.refresh()

    def refresh(self) -> None:
        self.grid.set_labels([config.label_for(self.cfg, self.active, i)
                              for i in range(config.INPUT_COUNT)])
        self.grid.set_screen(profile=config.profile(self.cfg, self.active)["name"])
        self._load_editor(self.grid.current)

    def set_status(self, text: str, conn: str = "") -> None:
        self.status.setText(text)
        self.grid.set_screen(conn=conn)

    def flash_input(self, idx: int) -> None:
        self.grid.flash(idx)

    # ---- 프로필 탭 ----
    def _add_profile(self) -> None:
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
        self.editor.load(idx, config.resolve_input(self.cfg, self.active, idx), False)

    def _apply(self, idx: int, inp: dict) -> None:
        prof = config.profile(self.cfg, self.active)
        prof.setdefault("inputs", {})[str(idx)] = copy.deepcopy(inp)
        self.refresh()
        self.config_changed.emit()

    def closeEvent(self, e) -> None:  # 창을 닫아도 트레이에 남는다
        e.ignore()
        self.hide()
