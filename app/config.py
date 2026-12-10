"""설정 파일 (%APPDATA%\\Macropad\\config.json) 읽기/쓰기와 기본값."""

from __future__ import annotations

import copy
import json
import logging
import os
import time
from pathlib import Path

log = logging.getLogger(__name__)

INPUT_COUNT = 9  # 0~5 = KEY1~6, 6 = 엔코더 시계, 7 = 반시계, 8 = 누르기
INPUT_NAMES = ["KEY1", "KEY2", "KEY3", "KEY4", "KEY5", "KEY6", "ENC CW", "ENC CCW", "ENC PUSH"]
LABEL_MAX_LEN = 7  # TFT 키 칸에 들어가는 길이 (펌웨어 LABEL_MAX_LEN과 같음)
MAX_PROFILES = 16  # 프로필 최대 개수 (탭 바와 엔코더 전환의 사용성 기준)
IDLE_MIN_SECONDS = 60  # 대기화면 최소 대기 시간 (펌웨어 idle.cpp와 같음)
# 오른쪽(프로필) 엔코더 이벤트 번호 (펌웨어 main.cpp와 같음)
EV_PROFILE_NEXT, EV_PROFILE_PREV, EV_PROFILE_HOME = 9, 10, 11

CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Macropad"
CONFIG_PATH = CONFIG_DIR / "config.json"


def _inp(label: str, type_: str, value: str) -> dict:
    return {"label": label, "action": {"type": type_, "value": value}}


DEFAULT_CONFIG: dict = {
    "port": "auto",
    "idle": {"seconds": 300, "media": "", "clock": True, "clock_pos": "center"},
    "active": 0,  # 현재 프로필 번호 (오른쪽 엔코더 / 탭으로 전환)
    "encoder_accel": True,  # 왼쪽 엔코더를 빠르게 돌리면 동작 반복
    "tft_glyphs": True,  # 키 이름 위에 기본 아이콘 표시 (키마다 inp["glyph"]로 따로 끄거나 고를 수 있음)
    "tft_volume_style": "dial",  # 볼륨 조작 때 TFT에 뜨는 화면: dial(다이얼) / bars(막대)
    "tft_brightness": 100,  # TFT 백라이트 % (RP2040 보드)
    "tft_blank_on_lock": True,  # PC 잠금/모니터 꺼짐/절전 시 TFT 끄기
    "tray_hint_shown": False,  # 창을 처음 닫을 때 "트레이에서 계속 실행" 안내를 보였는지
    "profiles": [
        {
            "name": "Default",
            "inputs": {
                "0": _inp("Copy", "keys", "ctrl+c"),
                "1": _inp("Paste", "keys", "ctrl+v"),
                "2": _inp("Undo", "keys", "ctrl+z"),
                "3": _inp("Prev", "media", "prev"),
                "4": _inp("Play", "media", "play_pause"),
                "5": _inp("Next", "media", "next"),
                "6": _inp("Vol+", "media", "vol_up"),
                "7": _inp("Vol-", "media", "vol_down"),
                "8": _inp("Mute", "media", "mute"),
            },
        }
    ],
    # 매크로: 여러 단계를 순서대로 실행. 키 동작 {"type": "macro", "value": <id>}로 할당한다.
    # 단계 = {"type": keys/text/run/media/delay, "value": ...} (delay 값은 ms)
    "macros": [],
}
MAX_MACROS = 64
MACRO_STEP_TYPES = [("keys", "단축키"), ("text", "텍스트 입력"),
                    ("mouse", "마우스 클릭"), ("wheel", "마우스 휠"), ("run", "프로그램/파일/URL 실행"),
                    ("media", "미디어 키"), ("delay", "대기")]


recovered_from: Path | None = None  # 설정 파일이 깨져 기본값으로 시작했으면, 따로 남겨 둔 원본


def _read() -> dict | None:
    """설정 파일 내용. 깨졌으면 원본을 config.broken-*.json으로 옮겨 두고 None."""
    global recovered_from
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        if not isinstance(cfg, dict) or not isinstance(cfg.get("profiles", []), list):
            raise ValueError("설정 형식이 아님")
        return cfg
    except ValueError as e:  # JSON 오류, 글자 깨짐 포함
        recovered_from = CONFIG_DIR / f"config.broken-{time.strftime('%Y%m%d-%H%M%S')}.json"
        CONFIG_PATH.replace(recovered_from)
        log.error("설정 파일이 깨져 기본값으로 시작합니다 (%s). 원본: %s", e, recovered_from)
        return None


def load() -> dict:
    """설정을 읽는다. 파일이 없거나 깨졌으면 기본값으로 만든다."""
    cfg = _read() if CONFIG_PATH.exists() else None
    if cfg is None:
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        save(cfg)
        return cfg
    # 누락된 최상위 항목은 기본값으로 채움 (프로필의 "color"는 없으면 기본 강조색)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, copy.deepcopy(v))
    if not cfg["profiles"]:
        cfg["profiles"] = copy.deepcopy(DEFAULT_CONFIG["profiles"])
    for p in cfg["profiles"]:
        p.pop("match", None)  # 구버전(창 기준 자동 전환) 항목 제거
        p.setdefault("inputs", {})
        for inp in p["inputs"].values():
            inp.pop("long", None)  # 제거된 길게 누르기 설정
    cfg["active"] = max(0, min(int(cfg.get("active", 0)), len(cfg["profiles"]) - 1))
    idle = cfg.setdefault("idle", {})
    idle.pop("wake_executes", None)  # 없앤 설정: 대기 중 첫 입력은 항상 화면만 깨운다
    secs = int(idle.get("seconds", 300))
    idle["seconds"] = 0 if secs <= 0 else max(IDLE_MIN_SECONDS, secs)  # 최소 1분 (0 = 끔)
    cfg["macros"] = [m for m in cfg.get("macros") or [] if isinstance(m, dict) and m.get("id")]
    for m in cfg["macros"]:
        m.setdefault("name", "매크로")
        m.setdefault("label", "Macro")
        m.setdefault("steps", [])
        for st in m["steps"]:  # 없앤 단계 종류 "키 길게 누르기" -> 단축키
            if st.get("type") == "hold":
                st["type"], st["value"] = "keys", str((st.get("value") or {}).get("keys", ""))
        if "mode" not in m:  # 예전 설정: repeat (0 = 멈출 때까지)
            r = int(m.pop("repeat", 1))
            m["mode"] = "toggle" if r == 0 else "count" if r > 1 else "once"
            m["count"] = max(2, r) if r > 1 else 2
        m.setdefault("count", 2)
        m.setdefault("interval", 50)
    return cfg


def new_macro(cfg: dict) -> dict:
    """빈 매크로 (id는 겹치지 않게)."""
    ids = {m["id"] for m in cfg.get("macros", [])}
    n = 1
    while f"m{n}" in ids:
        n += 1
    names = {m["name"] for m in cfg.get("macros", [])}
    k = len(cfg.get("macros", [])) + 1
    while f"매크로 {k}" in names:
        k += 1
    return {"id": f"m{n}", "name": f"매크로 {k}", "label": f"Macro{k}"[:LABEL_MAX_LEN], "steps": [],
            "mode": "once", "count": 2, "interval": 50}


def macro(cfg: dict, macro_id: str) -> dict | None:
    return next((m for m in cfg.get("macros", []) if m["id"] == macro_id), None)


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())  # 저장 직후 전원이 꺼져도 빈 파일이 되지 않게
    tmp.replace(CONFIG_PATH)  # 저장 중 종료돼도 기존 파일이 깨지지 않게


def profile(cfg: dict, i: int) -> dict:
    return cfg["profiles"][max(0, min(i, len(cfg["profiles"]) - 1))]


def resolve_input(cfg: dict, prof_idx: int, idx: int) -> dict | None:
    """프로필의 입력 설정. 프로필마다 독립적이다."""
    return profile(cfg, prof_idx).get("inputs", {}).get(str(idx))


def label_for(cfg: dict, prof_idx: int, idx: int) -> str:
    inp = resolve_input(cfg, prof_idx, idx)
    return (inp or {}).get("label", "")[:LABEL_MAX_LEN]


def new_profile(cfg: dict, name: str) -> dict:
    """첫 번째 프로필의 설정을 복사해 새 프로필을 만든다."""
    return {"name": name, "inputs": copy.deepcopy(cfg["profiles"][0].get("inputs", {}))}


def unique_name(cfg: dict, base: str = "Profile") -> str:
    names = {p["name"] for p in cfg["profiles"]}
    n = len(cfg["profiles"]) + 1
    while f"{base} {n}" in names:
        n += 1
    return f"{base} {n}"
