"""Macropad PC 앱 진입점: 트레이 상주, 시리얼 연결, 입력 → 동작 실행."""

from __future__ import annotations

import ctypes
import logging
import sys
import tempfile
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QByteArray, QLockFile, QObject, QTimer, Qt
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import actions, config, fwbundle, glyphs, imagestore, keyicon, system, volume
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


class App(QObject):
    def __init__(self, qapp: QApplication) -> None:
        super().__init__()
        self.qapp = qapp
        self.cfg = config.load()
        if imagestore.migrate(self.cfg):  # 예전 설정의 원본 경로 -> 앱 폴더 복사본
            config.save(self.cfg)
        n = imagestore.cleanup(self.cfg)
        if n:
            log.info("쓰지 않는 이미지 복사본 %d개 정리", n)
        self._last_hello = 0.0

        self.window = MainWindow(self.cfg)
        self.window.config_changed.connect(self.on_config_changed)
        self.window.profile_activated.connect(self.set_profile)
        app_icon = make_app_icon(connected=True)
        self.qapp.setWindowIcon(app_icon)
        self.window.setWindowIcon(app_icon)
        self.icons = {"on": app_icon, "off": make_app_icon(connected=False)}

        self.tray = QSystemTrayIcon(self.icons["off"])
        menu = QMenu()
        self.menu_status = QAction("연결 안 됨", enabled=False)
        menu.addAction(self.menu_status)
        menu.addSeparator()
        self.profile_menu = menu.addMenu("프로필")
        self.profile_menu.aboutToShow.connect(self._fill_profile_menu)
        menu.addAction("실행 중인 매크로 모두 중지", lambda: log.info("매크로 %d개 중지", actions.stop_all_macros()))
        menu.addSeparator()
        menu.addAction("창 열기", self.show_window)
        menu.addAction("종료", self.quit)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: r == QSystemTrayIcon.DoubleClick and self.show_window())
        self.tray.setToolTip("Macropad: 연결 안 됨")
        self.tray.show()
        self.tray.messageClicked.connect(self.show_window)
        self.window.hidden_to_tray.connect(self.on_hidden_to_tray)

        self.device = Device(self.cfg.get("port", "auto"))
        self.device.connected.connect(self.on_connected)
        self.device.disconnected.connect(self.on_disconnected)
        self.device.hello.connect(self.on_hello)
        self.device.input_event.connect(lambda i: self.on_input(i, "usb"))
        self.device.input_released.connect(actions.release_input)  # '누르고 있는 동안' 매크로 멈춤
        self.device.caps.connect(self.on_caps)
        self.device.log_line.connect(lambda s: log.debug("보드: %s", s))
        self._last_turn: dict[int, float] = {}  # 엔코더 가속용 마지막 회전 시각
        st = self.window.settings
        st.accel.setChecked(bool(self.cfg.get("encoder_accel", True)))
        st.accel_changed.connect(self.on_accel_changed)
        st.glyphs.setChecked(bool(self.cfg.get("tft_glyphs", True)))
        st.glyphs_changed.connect(self.on_glyphs_changed)
        st.volume_style.setCurrentIndex(max(0, st.volume_style.findData(self.cfg.get("tft_volume_style", "dial"))))
        st.volume_style_changed.connect(self.on_volume_style_changed)
        st.brightness.blockSignals(True)
        st.brightness.setValue(int(self.cfg.get("tft_brightness", 100)))
        st.bright_lb.setText(f"{st.brightness.value()}%")
        st.brightness.blockSignals(False)
        st.blank.setChecked(bool(self.cfg.get("tft_blank_on_lock", True)))
        st.brightness_changed.connect(self.on_brightness_changed)
        st.blank_changed.connect(self.on_blank_changed)
        st.autostart.blockSignals(True)
        st.autostart.setChecked(system.autostart_enabled())
        st.autostart.blockSignals(False)
        st.autostart_changed.connect(self.on_autostart_changed)
        st.set_admin(system.is_admin())
        st.admin_requested.connect(self.relaunch_admin)
        st.update_requested.connect(self.start_bundled_ota)
        self.board_platform = "esp32"
        self.screen = system.ScreenWatcher(qapp)
        self.screen.active_changed.connect(lambda _: self.push_backlight())
        self.device.ota_progress.connect(self.window.settings.ota_progress)
        self.device.ota_done.connect(self.on_ota_done)
        self.window.ota_requested.connect(self.start_ota)
        idle = self.window.idle_page
        self.device.file_progress.connect(idle.on_progress)
        self.device.file_done.connect(self.on_file_done)
        self.device.idle_state.connect(lambda on: log.info("대기화면 %s", "진입" if on else "해제"))
        idle.send_requested.connect(self.send_idle_image)
        idle.preview_requested.connect(lambda: self.device.send("@IDLE now"))
        idle.reset_requested.connect(lambda: self.device.send("@IDLE clear"))  # 보드의 대기화면 GIF 삭제
        idle.settings_changed.connect(self.on_idle_settings)
        self._icon_data: dict[int, tuple[str, bytes]] = {}  # 키 -> (해시, RGB565) 마지막으로 보낸 아이콘
        self.board_version: str | None = None
        self.device.icon_needed.connect(self.on_icon_needed)
        self.device.icon_done.connect(lambda k, ok, msg: None if ok else log.warning("KEY%d 아이콘 전송 실패: %s", k + 1, msg))
        self.device.start()

        self.hotkeys = HotkeyThread()
        self.hotkeys.pressed.connect(lambda i: self.on_input(i, "ble"))
        self.hotkeys.start()

        # 볼륨 조작 뒤 TFT 게이지 갱신 (빠르게 돌려도 읽기가 몰리지 않게 타이머 2개로 모은다)
        self._vol_soon = QTimer(self, singleShot=True, interval=25)
        self._vol_final = QTimer(self, singleShot=True, interval=120)
        self._vol_soon.timeout.connect(self.push_volume)
        self._vol_final.timeout.connect(self.push_volume)

        # TFT 상단 시계 오차 방지용 10분 주기 동기화 (USB 연결 중에만 동작)
        self._time_timer = QTimer(self)
        self._time_timer.setInterval(600_000)
        self._time_timer.timeout.connect(self.push_time)
        if config.recovered_from:
            QTimer.singleShot(1500, lambda: self.tray.showMessage(
                "Macropad 설정을 읽지 못했습니다",
                f"설정 파일이 손상되어 기본값으로 시작했습니다. 원본은 {config.recovered_from.name}으로 남겨 두었습니다."))

    # ---- 보드 상태 ----
    def set_status(self, text: str, on: bool) -> None:
        self.window.set_status(text, "USB" if on else "")
        self.menu_status.setText(text)
        self.tray.setToolTip(f"Macropad: {text}")
        self.tray.setIcon(self.icons["on" if on else "off"])

    def push_time(self) -> None:
        self.device.send("@TIME " + time.strftime("%H:%M:%S %Y-%m-%d %w"))  # 날짜와 요일은 대기화면 시계용

    def on_connected(self, port: str) -> None:
        self.set_status(f"USB 연결됨 ({port})", True)
        self.device.send("@HELLO?")  # 보드가 이미 켜져 있었으면 버전을 묻는다 (펌웨어 0.10.0+)
        self.push_time()
        self._time_timer.start()
        self.push_volume_style()
        self.push_profile()
        self.push_idle_settings()

    def on_caps(self, caps: str) -> None:
        actions.RELEASE_SUPPORTED = "up" in caps.split()
        self.window.macro_page.set_release_supported(actions.RELEASE_SUPPORTED)

    def on_disconnected(self) -> None:
        actions.release_all()  # 키를 뗀 신호를 더는 받을 수 없으므로 멈춘다
        actions.RELEASE_SUPPORTED = False
        self._time_timer.stop()
        self.set_status("연결 안 됨", False)
        self.window.settings.set_firmware_state(None, None, None, False)

    def on_hello(self, version: str) -> None:
        # 비정상적으로 HELLO가 연달아 들어와도 전송이 폭주하지 않도록 2초에 한 번만 처리
        now = time.monotonic()
        if now - self._last_hello < 2.0:
            return
        self._last_hello = now
        actions.RELEASE_SUPPORTED = False  # @CAPS up이 오면 켠다 (이전 펌웨어는 보내지 않음)
        self.window.macro_page.set_release_supported(False)
        log.info("보드 부팅 완료 (펌웨어 %s)", version or "?")
        # "@HELLO 0.8.0 rp2040" -> 버전, 보드 종류 (ESP32 펌웨어는 버전만 보낸다)
        parts = (version or "").split()
        self.board_version = parts[0] if parts else None
        self.board_platform = parts[1] if len(parts) > 1 else "esp32"
        self.window.set_icon_support(self.icons_supported())
        self.window.settings.set_board_version(self.board_version or "")
        latest = (fwbundle.bundled(self.board_platform) or {}).get("version")
        newer = fwbundle.update_available(self.board_platform, self.board_version)
        self.window.settings.set_firmware_state(self.board_platform, self.board_version, latest, bool(newer))
        if newer:
            log.info("새 펌웨어 %s 있음 (보드 %s) -> 설정 탭에서 업데이트", newer, self.board_version)
        self.push_time()
        self.push_volume_style()
        self.push_profile()
        self.push_idle_settings()
        self.push_backlight()

    # ---- TFT 백라이트 (RP2040 보드, ESP32 시제품은 명령을 무시) ----
    def push_backlight(self) -> None:
        self.device.send(f"@BL {int(self.cfg.get('tft_brightness', 100))}")
        off = bool(self.cfg.get("tft_blank_on_lock", True)) and not self.screen.active
        self.device.send(f"@BLOFF {1 if off else 0}")

    def on_brightness_changed(self, v: int) -> None:
        self.cfg["tft_brightness"] = int(v)
        config.save(self.cfg)
        self.device.send(f"@BL {int(v)}")

    def on_blank_changed(self, on: bool) -> None:
        self.cfg["tft_blank_on_lock"] = bool(on)
        config.save(self.cfg)
        self.push_backlight()

    # ---- Windows ----
    def on_autostart_changed(self, on: bool) -> None:
        if not system.set_autostart(on):
            st = self.window.settings
            st.autostart.blockSignals(True)
            st.autostart.setChecked(system.autostart_enabled())
            st.autostart.blockSignals(False)
            self.window.toast.show_message("자동 실행 설정을 바꾸지 못했습니다. 다시 시도해 주세요.")
            return
        log.info("Windows 시작 시 자동 실행: %s", "켬" if on else "끔")

    def relaunch_admin(self) -> None:
        if not self._confirm_interrupt():
            return
        self.window.flush_save()
        if system.relaunch_as_admin():
            self._shutdown()  # 새(관리자) 프로세스가 잠금 파일을 받아 이어서 실행
        else:
            self.window.toast.show_message("관리자 권한 실행이 취소되었습니다.")

    def on_hidden_to_tray(self) -> None:
        if self.cfg.get("tray_hint_shown"):
            return
        self.cfg["tray_hint_shown"] = True
        config.save(self.cfg)
        self.tray.showMessage("Macropad는 계속 실행 중입니다",
                              "창을 닫아도 작업 표시줄 오른쪽 아래 트레이에서 키 입력을 처리합니다. "
                              "완전히 끄려면 트레이 아이콘을 오른쪽 클릭 -> 종료.",
                              QSystemTrayIcon.Information, 6000)

    def _fill_profile_menu(self) -> None:
        m = self.profile_menu
        m.clear()
        for i, prof in enumerate(self.cfg["profiles"]):
            a = m.addAction(prof["name"], lambda i=i: self.set_profile(i))
            a.setCheckable(True)
            a.setChecked(i == self.cfg["active"])

    # ---- 펌웨어 업데이트 ----
    def start_bundled_ota(self) -> None:
        image = fwbundle.bundled_image(self.board_platform)
        if not image:
            self.window.settings.ota_done(False, "이 보드용 펌웨어가 앱에 들어 있지 않습니다.")
            return
        self._send_ota(image)
    def start_ota(self, path: str) -> None:
        try:
            image = Path(path).read_bytes()
        except OSError as e:
            self.window.settings.ota_done(False, f"파일을 읽을 수 없습니다: {e}")
            return
        # 잘못된 파일 방지: ESP32 앱 이미지는 0xE9로 시작한다. RP2040 이미지는 그 매직이 없으므로
        # 보드 종류와 파일 종류가 엇갈리지 않게만 막는다.
        platform = getattr(self, "board_platform", "esp32")
        if len(image) < 1024:
            self.window.settings.ota_done(False, "펌웨어(.bin) 파일이 아닙니다.")
            return
        if platform == "esp32" and image[0] != 0xE9:
            self.window.settings.ota_done(False, "ESP32 펌웨어(.bin) 파일이 아닙니다.")
            return
        if platform == "rp2040" and image[0] == 0xE9:
            self.window.settings.ota_done(False, "ESP32용 파일입니다. firmware_rp2040에서 빌드한 파일을 고르세요.")
            return
        self._send_ota(image)

    def _send_ota(self, image: bytes) -> None:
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
        self.device.send("@CFG wake 0")  # 대기 중 첫 입력은 화면만 깨우고 동작은 실행하지 않는다
        pos = {"top": 0, "center": 1, "bottom": 2}.get(idle.get("clock_pos"), 1)
        self.device.send(f"@CFG clock {int(bool(idle.get('clock', True)))} {pos}")

    def push_profile(self) -> None:
        """현재 프로필 이름과 키 이름을 보드로 보낸다."""
        a = self.cfg["active"]
        name = config.profile(self.cfg, a)["name"]
        if not (name.isascii() and name.isprintable()):  # 보드 글꼴에 한글이 없다: ???? 대신 번호로
            name = f"Profile {a + 1}"
        self.device.send(f"@PROFILE {name}")
        self.device.send(f"@PROFPAGE {a} {len(self.cfg['profiles'])}")
        # 색과 기본 아이콘 (펌웨어 0.13.0+). 전환 효과가 먼저 시작되도록 @PROFPAGE 뒤에 보낸다
        self.device.send(f"@ACCENT {glyphs.profile_color(config.profile(self.cfg, a)).name()[1:].upper()}")
        on = bool(self.cfg.get("tft_glyphs", True))
        for i in range(keyicon.KEY_CELLS):
            icon = glyphs.resolve(config.resolve_input(self.cfg, a, i), on)
            self.device.send(f"@GLYPH {i} {glyphs.INDEX[icon] if icon else -1}")
        for i in range(config.INPUT_COUNT):
            self.device.send(f"@LABEL {i} {config.label_for(self.cfg, a, i)}")
        self.push_volume()
        self.push_icons()

    # ---- TFT 볼륨 화면 (펌웨어 0.10.0+, 모양 선택은 0.11.0+, 이전 펌웨어는 무시) ----
    def push_volume_style(self, preview: bool = False) -> None:
        style = 0 if self.cfg.get("tft_volume_style") == "bars" else 1
        self.device.send(f"@VOLUI {style} {int(preview)}")

    def on_glyphs_changed(self, on: bool) -> None:
        self.cfg["tft_glyphs"] = on
        self.window.refresh()
        self.on_config_changed()

    def on_volume_style_changed(self, style: str) -> None:
        self.cfg["tft_volume_style"] = style
        config.save(self.cfg)
        self.push_volume()  # 미리보기가 지금 볼륨으로 나오게
        self.push_volume_style(preview=True)

    def push_volume(self) -> None:
        """PC 볼륨과, 왼쪽 엔코더의 어느 조작이 볼륨 동작인지(비트 0/1/2 = 시계/반시계/누르기)를 보낸다."""
        if not self.device.is_connected():
            return
        mask = 0
        for bit, idx in enumerate((6, 7, 8)):
            act = (config.resolve_input(self.cfg, self.cfg["active"], idx) or {}).get("action") or {}
            if act.get("type") == "media" and act.get("value") in ("vol_up", "vol_down", "mute"):
                mask |= 1 << bit
        state = volume.get() if mask else None
        if state is None:
            self.device.send("@VOL 0 0 0")  # 게이지 대신 동작 이름을 보여 준다
        else:
            self.device.send(f"@VOL {state[0]} {int(state[1])} {mask}")

    def icons_supported(self) -> bool | None:
        """키 아이콘은 펌웨어 0.9.0부터 (칸 크기 51x48). 버전을 아직 모르면 None."""
        if not self.board_version:
            return None
        try:
            return tuple(int(x) for x in self.board_version.split(".")[:3]) >= (0, 9, 0)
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
        act = (inp or {}).get("action") or {}
        if act.get("type", "none") == "none":
            log.info("%s: 설정 없음", name)
            return
        repeat = self._accel_repeat(idx)
        log.info("%s (%s) -> %s %s%s", name, inp.get("label", ""), act["type"],
                 act.get("value"), f" x{repeat}" if repeat > 1 else "")
        for _ in range(repeat):
            actions.execute(act, idx)
        if act.get("type") == "media" and act.get("value") in ("vol_up", "vol_down", "mute"):
            # 미디어 키는 Windows가 조금 뒤에 처리한다: 빨리 한 번, 확실하게 한 번 더
            if not self._vol_soon.isActive():
                self._vol_soon.start()
            self._vol_final.start()

    def _accel_repeat(self, idx: int) -> int:
        """왼쪽 엔코더를 빠르게 돌리면 반복 횟수를 늘린다 (간격 25ms 미만 x3, 50ms 미만 x2)."""
        if idx not in (6, 7) or not self.cfg.get("encoder_accel", True):
            return 1
        now = time.monotonic()
        dt = now - self._last_turn.get(idx, 0.0)
        self._last_turn[idx] = now
        return 3 if dt < 0.025 else 2 if dt < 0.05 else 1

    # ---- 창 / 종료 ----
    def show_window(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _confirm_interrupt(self) -> bool:
        """펌웨어나 대기화면 이미지를 보내는 중이면 끝내도 되는지 묻는다."""
        return not self.device.busy() or QMessageBox.question(
            self.window, "전송 중", "보드로 전송하는 중입니다. 지금 종료하면 전송이 취소됩니다.\n"
            "펌웨어 업데이트였다면 기존 펌웨어가 그대로 남습니다.\n\n종료할까요?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def quit(self) -> None:
        if not self._confirm_interrupt():
            return
        self._shutdown()

    def _shutdown(self) -> None:
        self.window.flush_save()  # 자동 저장 대기 중인 변경 사항
        self.hotkeys.stop()
        self.device.stop()
        self.tray.hide()
        self.qapp.quit()


def setup_logging() -> None:
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    fh = RotatingFileHandler(config.CONFIG_DIR / "app.log", maxBytes=1_000_000, backupCount=2,
                             encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(fh)
    if sys.stdout:  # pythonw에서는 None
        sh = logging.StreamHandler(sys.stdout)
        sh.setLevel(logging.INFO)
        root.addHandler(sh)


def log_crash(exc_type, exc, tb) -> None:
    """콘솔 없이 실행하면(pythonw) 처리되지 않은 오류가 사라지므로 로그에 남긴다."""
    log.error("처리되지 않은 오류", exc_info=(exc_type, exc, tb))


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
    if not lock.tryLock(8000 if "--wait-lock" in sys.argv else 100):
        print("Macropad 앱이 이미 실행 중입니다.")
        return 0

    setup_logging()
    sys.excepthook = log_crash
    app = App(qapp)
    log.info("Macropad 앱 시작 (설정: %s)", config.CONFIG_PATH)
    if "--show" in sys.argv:
        app.show_window()
    return qapp.exec()
