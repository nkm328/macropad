"""Macropad USB 시리얼 브리지 (Windows).

매크로 패드가 BLE 미연결 상태에서 USB 시리얼로 보내는 줄을 받아 키 입력으로 바꾼다.
  @KEY ctrl+shift+c   수식키 + 키
  @MEDIA vol_up       미디어 키
  @TEXT 문자열         텍스트 입력
반대로 PC -> 매크로 패드로 macropad.ahk의 '; @label 이름' 주석을 읽어 키 이름(@LABEL)을 보낸다.
'@'로 시작하지 않는 줄은 펌웨어 디버그 로그라 무시한다(--verbose면 출력).

실행:
  python serial_bridge.py               # 포트 자동 탐색 (CP210x / CH340 / FTDI)
  python serial_bridge.py --port COM5
  python serial_bridge.py --test "@KEY f13"   # 시리얼 없이 한 줄만 처리 (테스트용)
"""

from __future__ import annotations

import argparse
import ctypes
import re
import sys
import time
from ctypes import wintypes
from pathlib import Path

import serial
from serial.tools import list_ports

# ---- Win32 SendInput ----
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


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT

MODS = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}
KEYS = {
    "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "backspace": 0x08, "space": 0x20,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "printscreen": 0x2C,
}
KEYS.update({f"f{i}": 0x6F + i for i in range(1, 25)})  # F1=0x70 ... F24=0x87
KEYS.update({chr(c): ord(chr(c).upper()) for c in range(ord("a"), ord("z") + 1)})
KEYS.update({str(d): 0x30 + d for d in range(10)})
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
    if user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)) != len(events):
        print(f"SendInput 실패 (error {ctypes.get_last_error()})", file=sys.stderr)


def send_combo(spec: str) -> None:
    *mods, key = spec.lower().split("+")
    try:
        mod_vks = [MODS[m] for m in mods]
        vk = KEYS[key]
    except KeyError as e:
        print(f"알 수 없는 키: {e}", file=sys.stderr)
        return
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


def handle_line(line: str, verbose: bool = False) -> None:
    line = line.rstrip("\r\n")
    if not line.startswith("@"):
        if verbose and line:
            print(f"  {line}")
        return
    cmd, _, arg = line.partition(" ")
    if cmd == "@KEY":
        send_combo(arg.strip())
    elif cmd == "@MEDIA":
        vk = MEDIA.get(arg.strip())
        if vk is None:
            print(f"알 수 없는 미디어 키: {arg}", file=sys.stderr)
            return
        _send([_key(vk, False), _key(vk, True)])
    elif cmd == "@TEXT":
        send_text(arg)
    else:
        print(f"알 수 없는 명령: {line}", file=sys.stderr)
        return
    print(f"-> {line}")


# ---- 시리얼 ----
KNOWN_VIDS = {0x10C4: "CP210x", 0x1A86: "CH340", 0x0403: "FTDI"}


def find_port() -> str | None:
    for p in list_ports.comports():
        if p.vid in KNOWN_VIDS:
            return p.device
    return None


def open_port(port: str, baud: int) -> serial.Serial:
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, baud, 1
    # DevKitC는 DTR/RTS로 리셋/부트 모드에 들어가므로 열 때 둘 다 내려 둔다
    s.dtr = False
    s.rts = False
    s.open()
    return s


# ---- 키 이름 (macropad.ahk의 "; @label 이름" 주석) ----
DEFAULT_AHK = Path(__file__).resolve().parent / "macropad.ahk"
# F13~F18 = KEY1~KEY6 (0~5), F19/F20/F21 = 엔코더 시계/반시계/누르기 (6/7/8)
LABEL_INDEX = {f"F{13 + i}": i for i in range(9)}
LABEL_RE = re.compile(r"^\s*(F1[3-9]|F2[01])::.*;.*@label\s+(.+?)\s*$", re.IGNORECASE)


def read_labels(ahk: Path) -> dict[int, str]:
    """핫키 줄 끝의 '@label 이름'을 읽는다. 같은 키가 여러 번 나오면 첫 번째(전역 정의)만 쓴다."""
    labels: dict[int, str] = {}
    try:
        text = ahk.read_text(encoding="utf-8-sig")
    except OSError as e:
        print(f"키 이름 파일을 읽을 수 없음: {e}", file=sys.stderr)
        return labels
    for line in text.splitlines():
        m = LABEL_RE.match(line)
        if m:
            idx = LABEL_INDEX[m.group(1).upper()]
            labels.setdefault(idx, m.group(2))
    return labels


def send_labels(s: serial.Serial, ahk: Path) -> None:
    labels = read_labels(ahk)
    for idx, name in sorted(labels.items()):
        s.write(f"@LABEL {idx} {name}\n".encode("utf-8"))
    s.flush()
    if labels:
        print("키 이름 전송: " + ", ".join(f"{i}={n}" for i, n in sorted(labels.items())))


def mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def run(port_arg: str | None, baud: int, verbose: bool, ahk: Path) -> None:
    waiting = False  # 대기 메시지는 끊길 때 한 번만 출력
    while True:
        port = port_arg or find_port()
        if not port:
            if not waiting:
                print("매크로 패드 포트를 찾는 중...")
                waiting = True
            time.sleep(2)
            continue
        try:
            with open_port(port, baud) as s:
                print(f"연결됨: {port} ({baud} bps)")
                waiting = False
                send_labels(s, ahk)
                last_mtime = mtime(ahk)
                while True:
                    raw = s.readline()  # timeout 1초
                    if raw:
                        line = raw.decode("utf-8", errors="replace")
                        if line.strip() == "@HELLO":  # 보드가 부팅 직후 키 이름 요청
                            send_labels(s, ahk)
                        else:
                            handle_line(line, verbose)
                    m = mtime(ahk)
                    if m != last_mtime:  # AHK 파일 저장 시 다시 전송
                        last_mtime = m
                        send_labels(s, ahk)
        except serial.SerialException as e:
            if not waiting:
                print(f"연결 끊김 ({port}): {e}. 다시 꽂으면 자동으로 재연결")
                waiting = True
            time.sleep(2)


def main() -> None:
    ap = argparse.ArgumentParser(description="Macropad USB 시리얼 브리지")
    ap.add_argument("--port", help="COM 포트 (기본: 자동 탐색)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--verbose", action="store_true", help="펌웨어 디버그 로그도 출력")
    ap.add_argument("--list", action="store_true", help="COM 포트 목록 출력")
    ap.add_argument("--test", metavar="LINE", help="시리얼 없이 한 줄만 처리하고 종료")
    ap.add_argument("--ahk", type=Path, default=DEFAULT_AHK, help="키 이름을 읽을 AutoHotkey 파일")
    ap.add_argument("--labels", action="store_true", help="읽은 키 이름만 출력하고 종료")
    a = ap.parse_args()

    if a.list:
        for p in list_ports.comports():
            print(f"{p.device}  vid={p.vid and hex(p.vid)}  {p.description}")
        return
    if a.labels:
        print(read_labels(a.ahk))
        return
    if a.test:
        handle_line(a.test, True)
        return
    try:
        run(a.port, a.baud, a.verbose, a.ahk)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
