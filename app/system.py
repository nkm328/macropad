"""Windows 연동: 시작 시 자동 실행, 관리자 권한 재실행, PC 잠금·화면 꺼짐·절전 감지."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QWidget

log = logging.getLogger(__name__)

PROJECT_DIR = Path(__file__).resolve().parent.parent
STARTUP_DIR = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
SHORTCUT = STARTUP_DIR / "Macropad App.lnk"  # 기존에 쓰던 시작 프로그램 바로가기와 같은 이름


# ---------------- 시작 시 자동 실행 (시작 프로그램 폴더 바로가기) ----------------
def _launch_command() -> tuple[str, str, str]:
    """(실행 파일, 인자, 작업 폴더). 실행 파일로 묶이면 exe 자체, 아니면 pythonw -m app."""
    if getattr(sys, "frozen", False):
        return sys.executable, "", str(Path(sys.executable).parent)
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    return str(pyw if pyw.exists() else exe), "-m app", str(PROJECT_DIR)


def autostart_enabled() -> bool:
    return SHORTCUT.exists()


def set_autostart(on: bool) -> bool:
    """바로가기를 만들거나 지운다. 성공하면 True."""
    try:
        if not on:
            SHORTCUT.unlink(missing_ok=True)
            return True
        target, args, workdir = _launch_command()
        STARTUP_DIR.mkdir(parents=True, exist_ok=True)
        # WScript.Shell COM으로 .lnk 생성 (추가 패키지 없이)
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:MP_LNK);"
              "$s.TargetPath=$env:MP_TARGET;$s.Arguments=$env:MP_ARGS;"
              "$s.WorkingDirectory=$env:MP_DIR;$s.Description='Macropad';$s.Save()")
        env = dict(os.environ, MP_LNK=str(SHORTCUT), MP_TARGET=target, MP_ARGS=args, MP_DIR=workdir)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                           capture_output=True, text=True, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or not SHORTCUT.exists():
            log.warning("자동 실행 바로가기 생성 실패: %s", (r.stderr or r.stdout).strip())
            return False
        return True
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("자동 실행 설정 실패: %s", e)
        return False


# ---------------- 관리자 권한 ----------------
def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def relaunch_as_admin() -> bool:
    """관리자 권한으로 다시 실행 (UAC 확인 창). 새 프로세스가 시작되면 True -> 호출한 쪽이 종료한다."""
    target, args, workdir = _launch_command()
    params = f"{args} --show --wait-lock".strip()
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", target, params, workdir, 1)
    return int(r) > 32  # 32 이하 = 실패 (사용자가 UAC를 거절한 경우 포함)


# ---------------- PC 잠금 / 화면 꺼짐 / 절전 감지 ----------------
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 0x7, 0x8
WM_POWERBROADCAST = 0x0218
PBT_APMSUSPEND, PBT_APMRESUMEAUTOMATIC, PBT_POWERSETTINGCHANGE = 0x4, 0x12, 0x8013


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]


# GUID_CONSOLE_DISPLAY_STATE {6FE69556-704A-47A0-8F24-C28D936FDA47}: 0 꺼짐, 1 켜짐, 2 어둡게
GUID_CONSOLE_DISPLAY_STATE = GUID(0x6FE69556, 0x704A, 0x47A0, (ctypes.c_ubyte * 8)(0x8F, 0x24, 0xC2, 0x8D,
                                                                                    0x93, 0x6F, 0xDA, 0x47))


class POWERBROADCAST_SETTING(ctypes.Structure):
    _fields_ = [("PowerSetting", GUID), ("DataLength", wintypes.DWORD), ("Data", ctypes.c_ubyte * 1)]


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, watcher: "ScreenWatcher") -> None:
        super().__init__()
        self.w = watcher

    def nativeEventFilter(self, event_type, message):
        if event_type != b"windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.hWnd != self.w.hwnd:
            return False, 0
        if msg.message == WM_WTSSESSION_CHANGE:
            if msg.wParam == WTS_SESSION_LOCK:
                self.w._set("locked", True)
            elif msg.wParam == WTS_SESSION_UNLOCK:
                self.w._set("locked", False)
        elif msg.message == WM_POWERBROADCAST:
            if msg.wParam == PBT_APMSUSPEND:
                self.w._set("asleep", True)
            elif msg.wParam == PBT_APMRESUMEAUTOMATIC:
                self.w._set("asleep", False)
            elif msg.wParam == PBT_POWERSETTINGCHANGE and msg.lParam:
                s = POWERBROADCAST_SETTING.from_address(msg.lParam)
                if bytes(s.PowerSetting) == bytes(GUID_CONSOLE_DISPLAY_STATE):
                    self.w._set("display_off", s.Data[0] == 0)
        return False, 0


class ScreenWatcher(QObject):
    """PC가 잠기거나 모니터가 꺼지거나 절전에 들어가면 active(False), 돌아오면 active(True)."""

    active_changed = Signal(bool)

    def __init__(self, app) -> None:
        super().__init__()
        self.state = {"locked": False, "display_off": False, "asleep": False}
        self.hwnd = None
        if sys.platform != "win32":
            return
        try:
            self._win = QWidget()  # 알림을 받을 숨은 창 (보이지 않음)
            self.hwnd = int(self._win.winId())
            ctypes.windll.wtsapi32.WTSRegisterSessionNotification(wintypes.HWND(self.hwnd), 0)  # 이 세션만
            reg = ctypes.windll.user32.RegisterPowerSettingNotification
            reg.restype = wintypes.HANDLE
            self._power = reg(wintypes.HWND(self.hwnd), ctypes.byref(GUID_CONSOLE_DISPLAY_STATE), 0)
            self._filter = _Filter(self)
            app.installNativeEventFilter(self._filter)
        except (AttributeError, OSError) as e:
            log.warning("화면 잠금/꺼짐 감지 불가: %s", e)
            self.hwnd = None

    @property
    def active(self) -> bool:
        return not any(self.state.values())

    def _set(self, key: str, value: bool) -> None:
        before = self.active
        self.state[key] = value
        if self.active != before:
            log.info("PC 화면 %s (%s)", "사용 중" if self.active else "꺼짐/잠김", key)
            self.active_changed.emit(self.active)
