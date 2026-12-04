"""동작 실행: 단축키, 텍스트, 프로그램/URL 실행, 미디어 키 (Windows SendInput)."""

from __future__ import annotations

import ctypes
import logging
import os
import shlex
import subprocess
from ctypes import wintypes

log = logging.getLogger(__name__)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT

MODS = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}
KEYS = {
    "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "backspace": 0x08, "space": 0x20,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "printscreen": 0x2C,
}
KEYS.update({f"f{i}": 0x6F + i for i in range(1, 25)})  # F1=0x70 ... F24=0x87
KEYS.update({chr(c): ord(chr(c).upper()) for c in range(ord("a"), ord("z") + 1)})
KEYS.update({str(d): 0x30 + d for d in range(10)})
# 기호 키 (US 배열 기준 VK_OEM_*). "+"는 구분자라 이름으로 쓴다: ctrl+plus
_OEM = {"plus": 0xBB, "minus": 0xBD, "period": 0xBE, "comma": 0xBC, "semicolon": 0xBA, "slash": 0xBF,
        "backquote": 0xC0, "lbracket": 0xDB, "backslash": 0xDC, "rbracket": 0xDD, "quote": 0xDE}
KEYS.update(_OEM)
KEYS.update({"=": 0xBB, "-": 0xBD, ".": 0xBE, ",": 0xBC, ";": 0xBA, "/": 0xBF, "`": 0xC0,
             "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE})
MEDIA = {"next": 0xB0, "prev": 0xB1, "stop": 0xB2, "play_pause": 0xB3,
         "mute": 0xAD, "vol_down": 0xAE, "vol_up": 0xAF}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B, *MEDIA.values()}


def _key(vk: int, up: bool) -> INPUT:
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags)))


def _unicode(code: int, up: bool) -> INPUT:
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=flags)))


def _send(events: list[INPUT]) -> None:
    arr = (INPUT * len(events))(*events)
    if _user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)) != len(events):
        log.warning("SendInput 실패 (error %d)", ctypes.get_last_error())


def parse_keys(spec: str) -> tuple[list[int], int]:
    """'ctrl+shift+p' -> ([수식키 VK...], 키 VK). 잘못된 이름이면 ValueError."""
    *mods, key = [p.strip() for p in spec.lower().split("+")]
    try:
        return [MODS[m] for m in mods], KEYS[key]
    except KeyError as e:
        raise ValueError(f"알 수 없는 키: {e.args[0]}") from None


def send_keys(spec: str) -> None:
    mod_vks, vk = parse_keys(spec)
    down = [_key(m, False) for m in mod_vks] + [_key(vk, False)]
    up = [_key(vk, True)] + [_key(m, True) for m in reversed(mod_vks)]
    _send(down + up)


def send_text(text: str) -> None:
    data = text.encode("utf-16-le")
    events = []
    for i in range(0, len(data), 2):
        code = int.from_bytes(data[i:i + 2], "little")
        events += [_unicode(code, False), _unicode(code, True)]
    if events:
        _send(events)


def send_media(name: str) -> None:
    vk = MEDIA.get(name)
    if vk is None:
        raise ValueError(f"알 수 없는 미디어 키: {name}")
    _send([_key(vk, False), _key(vk, True)])


def run_target(value: str) -> None:
    """프로그램/파일/URL 실행. 경로에 공백이 있으면 따옴표로 감싼다. 예: "C:\\a b\\x.exe" --arg"""
    value = value.strip()
    if "://" in value or os.path.exists(value):
        os.startfile(value)  # URL, 문서, 폴더, 단일 exe
        return
    parts = shlex.split(value, posix=False)
    exe, args = parts[0].strip('"'), [a.strip('"') for a in parts[1:]]
    subprocess.Popen([exe, *args], close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


def execute(action: dict | None) -> None:
    """설정의 action 하나를 실행한다. 실패해도 예외를 밖으로 내보내지 않는다."""
    if not action:
        return
    t, v = action.get("type", "none"), action.get("value", "")
    try:
        if t == "keys":
            send_keys(v)
        elif t == "text":
            send_text(v)
        elif t == "media":
            send_media(v)
        elif t == "run":
            run_target(v)
        elif t != "none":
            log.warning("알 수 없는 동작 종류: %s", t)
    except Exception:  # noqa: BLE001 - 동작 하나 실패가 앱을 멈추면 안 됨
        log.exception("동작 실행 실패: %s", action)
