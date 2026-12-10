"""PC 기본 출력 장치의 볼륨과 음소거 상태 읽기 (Windows Core Audio, ctypes COM).

TFT의 볼륨 게이지에 실제 값을 보여 주는 데 쓴다. 볼륨 조절 자체는 미디어 키로 한다(actions.py).
"""

from __future__ import annotations

import ctypes
import logging
import sys
import uuid
from ctypes import POINTER, byref, c_float, c_int, c_long, c_ulong, c_void_p

log = logging.getLogger(__name__)

CLSCTX_ALL = 0x17
E_RENDER, E_MULTIMEDIA = 0, 1


class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]

    def __init__(self, s: str) -> None:
        super().__init__()
        self.data[:] = uuid.UUID(s).bytes_le


CLSID_ENUMERATOR = GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_ENUMERATOR = GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_ENDPOINT_VOLUME = GUID("5CDF2C82-841E-4546-9722-0CF74078229A")


def _call(obj: c_void_p, index: int, argtypes: tuple, *args) -> None:
    """COM 객체의 vtable index번 메서드 호출. 실패하면 OSError."""
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    hr = ctypes.WINFUNCTYPE(c_long, c_void_p, *argtypes)(vtbl[index])(obj, *args)
    if hr < 0:
        raise OSError(f"COM 0x{hr & 0xFFFFFFFF:08X}")


def _release(obj: c_void_p) -> None:
    if obj:
        vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(c_ulong, c_void_p)(vtbl[2])(obj)


def get() -> tuple[int, bool] | None:
    """(볼륨 0~100, 음소거 여부). 출력 장치가 없거나 읽지 못하면 None.

    장치가 바뀔 수 있으므로 매번 기본 장치를 새로 찾는다.
    """
    if sys.platform != "win32":
        return None
    ole32 = ctypes.windll.ole32
    init = ole32.CoInitialize(None)  # 이미 초기화된 스레드면 횟수만 늘어난다
    enum, dev, vol = c_void_p(), c_void_p(), c_void_p()
    try:
        hr = ole32.CoCreateInstance(byref(CLSID_ENUMERATOR), None, CLSCTX_ALL, byref(IID_ENUMERATOR), byref(enum))
        if hr < 0:
            raise OSError(f"COM 0x{hr & 0xFFFFFFFF:08X}")
        _call(enum, 4, (c_int, c_int, POINTER(c_void_p)), E_RENDER, E_MULTIMEDIA, byref(dev))
        _call(dev, 3, (POINTER(GUID), c_ulong, c_void_p, POINTER(c_void_p)),
              byref(IID_ENDPOINT_VOLUME), CLSCTX_ALL, None, byref(vol))
        level, mute = c_float(), c_int()
        _call(vol, 9, (POINTER(c_float),), byref(level))   # GetMasterVolumeLevelScalar
        _call(vol, 15, (POINTER(c_int),), byref(mute))     # GetMute
        return round(level.value * 100), bool(mute.value)
    except OSError as e:
        log.debug("볼륨 읽기 실패: %s", e)
        return None
    finally:
        for o in (vol, dev, enum):
            _release(o)
        if init >= 0:
            ole32.CoUninitialize()
