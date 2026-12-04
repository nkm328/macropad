"""Macropad PC 앱 진입점: 트레이 상주, 시리얼 연결, 입력 → 동작 실행."""

from __future__ import annotations

import ctypes
import logging
import sys
import tempfile
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QByteArray, QLockFile, QObject, Qt, Signal
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import actions, config, keyicon
from .device import Device
from .hotkeys import HotkeyThread
from .theme import apply_theme
from .ui import MainWindow

log = logging.getLogger("macropad")


ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def make_app_icon(connected: bool = True) -> QIcon:
    """앱/트레이 아이콘 생성 (연결 시 컬러 그라데이션, 미연결 시 모노톤)."""
    svg_path = ASSETS_DIR / "macropad_icon.svg"
    if not svg_path.exists():
        return QIcon(str(ASSETS_DIR / "macropad.ico"))
    svg_text = svg_path.read_text(encoding="utf-8")
    if not connected:
        svg_text = (
            svg_text.replace("#5CEAE4", "#8A92A0")
            .replace("#56AEF7", "#6B7280")
            .replace("#847BF6", "#525866")
        )
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        renderer.render(p)
        p.end()
        icon.addPixmap(pm)
    return icon


class QtLogHandler(logging.Handler, QObject):
    """로그를 상태 창으로 보낸다 (스레드 안전하게 시그널 사용)."""

    message = Signal(str)

    def __init__(self) -> None:
        logging.Handler.__init__(self)
        QObject.__init__(self)
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D401
        self.message.emit(self.format(record))


class App(QObject):
    def __init__(self, qapp: QApplication) -> None:
        super().__init__()
        self.qapp = qapp
        self.cfg = config.load()
        self._last_hello = 0.0

        self.window = MainWindow(self.cfg)
        self.window.config_changed.connect(self.on_config_changed)
        self.window.profile_activated.connect(self.set_profile)
        self.window.test_requested.connect(actions.execute)
        app_icon = make_app_icon(connected=True)
        self.qapp.setWindowIcon(app_icon)
        self.window.setWindowIcon(app_icon)
        self.icons = {"on": app_icon, "off": make_app_icon(connected=False)}

        self.tray = QSystemTrayIcon(self.icons["off"])
        menu = QMenu()
        self.menu_status = QAction("연결 안 됨", enabled=False)
        menu.addAction(self.menu_status)
        menu.addSeparator()
        menu.addAction("창 열기", self.show_window)
        menu.addAction("종료", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: r == QSystemTrayIcon.DoubleClick and self.show_window())
        self.tray.setToolTip("Macropad: 연결 안 됨")
        self.tray.show()

        self.device = Device(self.cfg.get("port", "auto"))
        self.device.connected.connect(self.on_connected)
        self.device.disconnected.connect(self.on_disconnected)
        self.device.hello.connect(self.on_hello)
        self.device.input_event.connect(lambda i: self.on_input(i, "usb"))
        self.device.log_line.connect(lambda s: log.debug("보드: %s", s))
        self._last_turn: dict[int, float] = {}  # 엔코더 가속용 마지막 회전 시각
        st = self.window.settings
        st.accel.setChecked(bool(self.cfg.get("encoder_accel", True)))
        st.accel_changed.connect(self.on_accel_changed)
        self.device.ota_progress.connect(self.window.settings.ota_progress)
        self.device.ota_done.connect(self.on_ota_done)
        self.window.ota_requested.connect(self.start_ota)
        idle = self.window.idle_page
        self.device.file_progress.connect(idle.on_progress)
        self.device.file_done.connect(self.on_file_done)
        self.device.idle_state.connect(lambda on: log.info("대기화면 %s", "진입" if on else "해제"))
        idle.send_requested.connect(self.send_idle_image)
        idle.preview_requested.connect(lambda: self.device.send("@IDLE now"))
        idle.settings_changed.connect(self.on_idle_settings)
        self._icon_data: dict[int, tuple[str, bytes]] = {}  # 키 -> (해시, RGB565) 마지막으로 보낸 아이콘
        self.board_version: str | None = None
        self.device.icon_needed.connect(self.on_icon_needed)
        self.device.icon_done.connect(lambda k, ok, msg: None if ok else log.warning("KEY%d 아이콘 전송 실패: %s", k + 1, msg))
        self.device.start()

        self.hotkeys = HotkeyThread()
        self.hotkeys.pressed.connect(lambda i: self.on_input(i, "ble"))
        self.hotkeys.start()

    # ---- 보드 상태 ----
    def set_status(self, text: str, on: bool) -> None:
        self.window.set_status(text, "USB" if on else "")
        self.menu_status.setText(text)
        self.tray.setToolTip(f"Macropad: {text}")
        self.tray.setIcon(self.icons["on" if on else "off"])

    def on_connected(self, port: str) -> None:
        self.set_status(f"USB 연결됨 ({port})", True)
        self.push_profile()
        self.push_idle_settings()

    def on_disconnected(self) -> None:
        self.set_status("연결 안 됨", False)

    def on_hello(self, version: str) -> None:
        # 비정상적으로 HELLO가 연달아 들어와도 전송이 폭주하지 않도록 2초에 한 번만 처리
        now = time.monotonic()
        if now - self._last_hello < 2.0:
            return
        self._last_hello = now
        log.info("보드 부팅 완료 (펌웨어 %s)", version or "?")
        self.window.settings.set_board_version(version)
        self.board_version = version or None
        self.window.set_icon_support(self.icons_supported())
        self.push_profile()
        self.push_idle_settings()

    # ---- 펌웨어 업데이트 ----
    def start_ota(self, path: str) -> None:
        try:
            image = Path(path).read_bytes()
        except OSError as e:
            self.window.settings.ota_done(False, f"파일을 읽을 수 없습니다: {e}")
            return
        # ESP32 앱 이미지는 0xE9로 시작한다 (잘못된 파일 방지)
        if len(image) < 1024 or image[0] != 0xE9:
            self.window.settings.ota_done(False, "ESP32 펌웨어(.bin) 파일이 아닙니다.")
            return
        if not self.device.request_ota(image):
            self.window.settings.ota_done(False, "보드가 연결되어 있지 않거나 이미 업데이트 중입니다.")
            return
        self.window.settings.ota_started(len(image))

    def on_ota_done(self, ok: bool, msg: str) -> None:
        (log.info if ok else log.warning)("펌웨어 업데이트: %s", msg)
        self.window.settings.ota_done(ok, msg)
        if ok:
            self._last_hello = 0.0  # 재부팅 후 HELLO를 바로 처리

    # ---- 대기화면 ----
    def send_idle_image(self, gif: bytes) -> None:
        if not self.device.request_file(gif):
            self.window.idle_page.on_done(False, "보드가 연결되어 있지 않거나 다른 전송 중입니다.")
            return
        self.window.idle_page.started(len(gif))

    def on_file_done(self, ok: bool, msg: str) -> None:
        (log.info if ok else log.warning)("대기화면 이미지: %s", msg)
        self.window.idle_page.on_done(ok, msg)

    def on_idle_settings(self) -> None:
        config.save(self.cfg)
        self.push_idle_settings()

    def push_idle_settings(self) -> None:
        idle = self.cfg.get("idle", {})
        self.device.send(f"@CFG idle {int(idle.get('seconds', 300))}")
        self.device.send(f"@CFG wake {1 if idle.get('wake_executes') else 0}")

    def push_profile(self) -> None:
        """현재 프로필 이름과 키 이름을 보드로 보낸다."""
        a = self.cfg["active"]
        name = "".join(c if 0x20 <= ord(c) < 0x7F else "?" for c in config.profile(self.cfg, a)["name"])
        self.device.send(f"@PROFILE {name}")
        for i in range(config.INPUT_COUNT):
            self.device.send(f"@LABEL {i} {config.label_for(self.cfg, a, i)}")
        self.push_icons()

    def icons_supported(self) -> bool | None:
        """키 아이콘은 펌웨어 0.7.0부터. 버전을 아직 모르면 None."""
        if not self.board_version:
            return None
        try:
            return tuple(int(x) for x in self.board_version.split(".")[:3]) >= (0, 7, 0)
        except ValueError:
            return None

    def push_icons(self) -> None:
        """키 칸 아이콘: 해시만 먼저 보내고, 보드 캐시에 없으면(@ICONSET NEED) 데이터를 보낸다."""
        if self.icons_supported() is False:  # 이전 펌웨어는 아이콘 명령을 모른다
            return
        a = self.cfg["active"]
        self.device.cancel_icons()  # 이전 프로필의 대기 중인 아이콘은 버린다
        self._icon_data.clear()
        for i in range(keyicon.KEY_CELLS):
            inp = config.resolve_input(self.cfg, a, i)
            data = keyicon.icon_bytes(keyicon.display_of(inp), (inp or {}).get("label", ""))
            if data is None:
                self.device.send(f"@ICONSET {i} -")
                continue
            h = keyicon.icon_hash(data)
            self._icon_data[i] = (h, data)
            self.device.send(f"@ICONSET {i} {h}")

    def on_icon_needed(self, key: int, h: str) -> None:
        item = self._icon_data.get(key)
        if item and item[0] == h:
            self.device.request_icon(key, h, item[1])

    def on_accel_changed(self, on: bool) -> None:
        self.cfg["encoder_accel"] = on
        config.save(self.cfg)

    def on_config_changed(self) -> None:
        config.save(self.cfg)
        log.info("설정 저장")
        self.push_profile()

    def set_profile(self, i: int) -> None:
        """현재 프로필 변경 (탭 클릭 또는 오른쪽 엔코더)."""
        n = len(self.cfg["profiles"])
        self.cfg["active"] = i % n  # 끝에서 넘어가면 처음으로 순환
        self.window.show_profile(self.cfg["active"])
        log.info("프로필: %s", config.profile(self.cfg, self.cfg["active"])["name"])
        self.on_config_changed()

    # ---- 입력 ----
    def on_input(self, idx: int, source: str) -> None:
        # 오른쪽 엔코더: 프로필 전환 (9 = 다음, 10 = 이전, 11 = 첫 번째 프로필)
        if idx in (config.EV_PROFILE_NEXT, config.EV_PROFILE_PREV, config.EV_PROFILE_HOME):
            if idx == config.EV_PROFILE_HOME:
                self.set_profile(0)
            else:
                self.set_profile(self.cfg["active"] + (1 if idx == config.EV_PROFILE_NEXT else -1))
            self.window.flash_input(idx)
            return
        if not 0 <= idx < config.INPUT_COUNT:
            return
        # USB가 연결되어 있으면 BLE 입력(F13~F21)은 무시: 보드가 같은 입력을 USB로도 보내기 때문
        if source == "ble" and self.device.is_connected():
            return
        self.window.flash_input(idx)
        inp = config.resolve_input(self.cfg, self.cfg["active"], idx)
        name = config.INPUT_NAMES[idx]
        if not inp:
            log.info("%s: 설정 없음", name)
            return
        repeat = self._accel_repeat(idx)
        log.info("%s (%s) -> %s %s%s", name, inp.get("label", ""), inp["action"].get("type"),
                 inp["action"].get("value"), f" x{repeat}" if repeat > 1 else "")
        for _ in range(repeat):
            actions.execute(inp.get("action"))

    def _accel_repeat(self, idx: int) -> int:
        """왼쪽 엔코더를 빠르게 돌리면 반복 횟수를 늘린다 (간격 40ms 미만 x3, 100ms 미만 x2)."""
        if idx not in (6, 7) or not self.cfg.get("encoder_accel", True):
            return 1
        now = time.monotonic()
        dt = now - self._last_turn.get(idx, 0.0)
        self._last_turn[idx] = now
        return 3 if dt < 0.04 else 2 if dt < 0.10 else 1

    # ---- 창 / 종료 ----
    def show_window(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def quit(self) -> None:
        self.window.flush_save()  # 자동 저장 대기 중인 변경 사항
        self.hotkeys.stop()
        self.device.stop()
        self.tray.hide()
        self.qapp.quit()


def setup_logging() -> QtLogHandler:
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    fh = RotatingFileHandler(config.CONFIG_DIR / "app.log", maxBytes=1_000_000, backupCount=2,
                             encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(fh)
    qh = QtLogHandler()
    qh.setLevel(logging.INFO)
    root.addHandler(qh)
    if sys.stdout:  # pythonw에서는 None
        sh = logging.StreamHandler(sys.stdout)
        sh.setLevel(logging.INFO)
        root.addHandler(sh)
    return qh


def main() -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Macropad.App")
        except Exception:
            pass
    qapp = QApplication(sys.argv)
    qapp.setQuitOnLastWindowClosed(False)
    apply_theme(qapp)

    lock = QLockFile(str(Path(tempfile.gettempdir()) / "macropad-app.lock"))
    if not lock.tryLock(100):
        print("Macropad 앱이 이미 실행 중입니다.")
        return 0

    qh = setup_logging()
    app = App(qapp)
    qh.message.connect(app.window.log_view.appendPlainText)
    log.info("Macropad 앱 시작 (설정: %s)", config.CONFIG_PATH)
    if "--show" in sys.argv:
        app.show_window()
    return qapp.exec()
