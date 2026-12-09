"""동작 실행: 단축키, 텍스트, 프로그램/URL 실행, 미디어 키 (Windows SendInput)."""

from __future__ import annotations

import ctypes
import logging
import os
import shlex
import subprocess
import threading
import time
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
_user32.GetAsyncKeyState.restype = ctypes.c_short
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
# 넘버패드와 기타 키
KEYS.update({f"num{d}": 0x60 + d for d in range(10)})
KEYS.update({"multiply": 0x6A, "add": 0x6B, "subtract": 0x6D, "decimal": 0x6E, "divide": 0x6F,
             "capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91, "pause": 0x13, "menu": 0x5D})
# 녹화용 역표: VK -> 대표 이름 (기호 별칭보다 이름을 우선)
VK_NAMES: dict[int, str] = {}
for _n, _vk in KEYS.items():
    if _n.isalnum() or _n in _OEM:
        VK_NAMES.setdefault(_vk, _n)
MOD_VKS = {0x10: "shift", 0xA0: "shift", 0xA1: "shift", 0x11: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl",
           0x12: "alt", 0xA4: "alt", 0xA5: "alt", 0x5B: "win", 0x5C: "win"}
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


# ---- 마우스 ----
INPUT_MOUSE = 0
_MOUSE_BTN = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_DELTA = 120
_user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)


def _mouse(flags: int, data: int = 0) -> INPUT:
    return INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(dx=0, dy=0, mouseData=data & 0xFFFFFFFF,
                                                                dwFlags=flags)))


def mouse_click(spec: dict) -> None:
    """{"button": left/right/middle, "double": bool, "pos": [x, y] 또는 None(현재 위치)}"""
    down, up = _MOUSE_BTN.get(spec.get("button", "left"), _MOUSE_BTN["left"])
    pos = spec.get("pos")
    if pos:
        _user32.SetCursorPos(int(pos[0]), int(pos[1]))
    _send([_mouse(down), _mouse(up)])
    if spec.get("double"):
        time.sleep(0.05)
        _send([_mouse(down), _mouse(up)])


def mouse_wheel(steps: int) -> None:
    """양수 = 위로, 음수 = 아래로 (칸 수)."""
    if steps:
        _send([_mouse(MOUSEEVENTF_WHEEL, int(steps) * WHEEL_DELTA)])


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


# ---- 매크로: 여러 단계를 순서대로 실행 (단계 종류 = keys/text/run/media/delay) ----
MACRO_STEP_MIN_MS = 0
MACRO_DELAY_MAX_MS = 60_000
_macros: dict[str, dict] = {}  # id -> 매크로 (앱이 설정을 불러오거나 바꿀 때 set_macros로 갱신)
_running: dict[str, threading.Event] = {}  # 실행 중인 매크로 -> 중단 신호 (같은 매크로는 겹쳐 실행하지 않음)
_running_lock = threading.Lock()
VK_ESCAPE = 0x1B


def set_macros(macros: list[dict]) -> None:
    global _macros
    _macros = {m["id"]: m for m in macros if m.get("id")}


def _esc_down() -> bool:
    return bool(_user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)


def stop_all_macros() -> int:
    with _running_lock:
        for ev in _running.values():
            ev.set()
        return len(_running)


# 실행 방식 (Razer Synapse / Logitech G HUB와 같은 분류)
MACRO_MODES = [("once", "한 번 실행"), ("count", "정한 횟수만큼 반복"),
               ("hold", "누르고 있는 동안 반복"), ("toggle", "토글 (누르면 시작, 다시 누르면 멈춤)")]
RELEASE_SUPPORTED = False   # 보드가 키 뗌(@UP)을 보내는지 (@CAPS up). 앱이 설정한다
HOLD_INPUTS = range(6)      # 떼는 신호가 오는 입력 (키 1~6). 엔코더는 누름/회전만 알 수 있다
_held: dict[int, str] = {}  # 입력 번호 -> '누르고 있는 동안' 실행 중인 매크로


def macro_mode(m: dict) -> str:
    mode = m.get("mode")
    if mode in dict(MACRO_MODES):
        return mode
    r = int(m.get("repeat", 1))  # 예전 설정: 반복 횟수 (0 = 멈출 때까지)
    return "toggle" if r == 0 else "count" if r > 1 else "once"


def release_input(src: int) -> None:
    """키를 뗐다: 그 키로 '누르고 있는 동안' 실행 중인 매크로를 멈춘다."""
    mid = _held.pop(src, None)
    if mid:
        with _running_lock:
            ev = _running.get(mid)
        if ev:
            ev.set()


def release_all() -> None:
    for src in list(_held):
        release_input(src)


def run_macro(macro_id: str, src: int | None = None) -> bool:
    """매크로를 별도 스레드에서 실행한다. src = 누른 입력 번호(누르고 있는 동안 방식에 필요).
    실행 중에 같은 키를 다시 누르거나 Esc를 누르면 멈춘다. 새로 시작했으면 True."""
    m = _macros.get(macro_id)
    if not m:
        log.warning("매크로 없음: %s", macro_id)
        return False
    mode = macro_mode(m)
    if mode == "hold" and not (RELEASE_SUPPORTED and src in HOLD_INPUTS):
        mode = "once"  # 떼는 신호를 받을 수 없으면 한 번만 (끝없이 돌지 않게)
    with _running_lock:
        if macro_id in _running:
            _running[macro_id].set()
            log.info("매크로 중단: %s", m.get("name", macro_id))
            return False
        stop = _running[macro_id] = threading.Event()
    if mode == "hold":
        _held[src] = macro_id

    def stopped() -> bool:
        if not stop.is_set() and _esc_down():
            stop.set()
            log.info("매크로 중단 (Esc): %s", m.get("name", macro_id))
        return stop.is_set()

    def wait(seconds: float) -> None:  # 대기 중에도 50ms마다 중단 확인
        end = time.monotonic() + seconds
        while not stopped() and time.monotonic() < end:
            time.sleep(min(0.05, max(0.0, end - time.monotonic())))

    def run_once() -> None:
        for step in m.get("steps", []):
            if stopped():
                return
            t = step.get("type")
            if t == "delay":
                ms = max(MACRO_STEP_MIN_MS, min(MACRO_DELAY_MAX_MS, int(step.get("value") or 0)))
                wait(ms / 1000)
            else:
                execute(step)
                wait(0.02)  # 단계 사이 최소 간격 (대상 프로그램이 입력을 처리할 시간)

    def worker() -> None:
        try:
            if mode == "once":
                total = 1
            elif mode == "count":
                total = max(1, int(m.get("count", m.get("repeat", 2))))
            else:
                total = None  # hold / toggle: 멈출 때까지
            interval = max(0, min(MACRO_DELAY_MAX_MS, int(m.get("interval", 50)))) / 1000
            n = 0
            while not stopped() and (total is None or n < total):
                run_once()
                n += 1
                if not m.get("steps"):
                    break
                if total is None or n < total:
                    wait(interval)  # 반복 사이 간격
        finally:
            with _running_lock:
                _running.pop(macro_id, None)
            if _held.get(src) == macro_id:
                _held.pop(src, None)

    threading.Thread(target=worker, name=f"macro-{macro_id}", daemon=True).start()
    return True


def execute(action: dict | None, src: int | None = None) -> None:
    """설정의 action 하나를 실행한다. src = 누른 입력 번호. 실패해도 예외를 밖으로 내보내지 않는다."""
    if not action:
        return
    t, v = action.get("type", "none"), action.get("value", "")
    try:
        if t == "macro":
            run_macro(v, src)
        elif t == "keys":
            send_keys(v)
        elif t == "text":
            send_text(v)
        elif t == "media":
            send_media(v)
        elif t == "run":
            run_target(v)
        elif t == "mouse":
            mouse_click(v or {})
        elif t == "wheel":
            mouse_wheel(int(v or 0))
        elif t != "none":
            log.warning("알 수 없는 동작 종류: %s", t)
    except Exception:  # noqa: BLE001 - 동작 하나 실패가 앱을 멈추면 안 됨
        log.exception("동작 실행 실패: %s", action)
