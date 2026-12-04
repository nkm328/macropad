"""설정 파일 (%APPDATA%\\Macropad\\config.json) 읽기/쓰기와 기본값."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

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
    "idle": {"seconds": 300, "wake_executes": False, "media": ""},
    "active": 0,  # 현재 프로필 번호 (오른쪽 엔코더 / 탭으로 전환)
    "encoder_accel": True,  # 왼쪽 엔코더를 빠르게 돌리면 동작 반복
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
}


def load() -> dict:
    """설정을 읽는다. 파일이 없으면 기본값으로 만든다."""
    if not CONFIG_PATH.exists():
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        save(cfg)
        return cfg
    with CONFIG_PATH.open(encoding="utf-8") as f:
        cfg = json.load(f)
    # 누락된 최상위 항목은 기본값으로 채움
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
    secs = int(idle.get("seconds", 300))
    idle["seconds"] = 0 if secs <= 0 else max(IDLE_MIN_SECONDS, secs)  # 최소 1분 (0 = 끔)
    return cfg


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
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
