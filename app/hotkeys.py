"""BLE 입력용 전역 단축키 F13~F21 (RegisterHotKey).

매크로 패드가 BLE 키보드로 연결되면 F13~F21을 보낸다. 앱이 이 키들을 전역 단축키로 등록해
가로채고 입력 번호(0~8)로 바꿔 알린다. 등록된 키는 다른 프로그램으로 전달되지 않는다.
"""

from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_NOREPEAT = 0x4000
VK_F13 = 0x7C
COUNT = 9  # F13~F21

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32")


class HotkeyThread(QThread):
    pressed = Signal(int)  # 입력 번호 0~8

    def __init__(self) -> None:
        super().__init__()
        self._thread_id = 0

    def run(self) -> None:
        self._thread_id = _kernel32.GetCurrentThreadId()
        ok = []
        for i in range(COUNT):
            if _user32.RegisterHotKey(None, i + 1, MOD_NOREPEAT, VK_F13 + i):
                ok.append(i)
            else:
                log.warning("F%d 단축키 등록 실패 (다른 프로그램이 사용 중일 수 있음, error %d)",
                            13 + i, ctypes.get_last_error())
        log.info("BLE 입력용 단축키 등록: %d/%d", len(ok), COUNT)
        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.pressed.emit(msg.wParam - 1)
        for i in ok:
            _user32.UnregisterHotKey(None, i + 1)

    def stop(self) -> None:
        if self._thread_id:
            _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self.wait(2000)
