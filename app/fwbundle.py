"""앱에 넣어 두는 펌웨어 (app/firmware/manifest.json + .bin). 보드 버전과 비교해 한 번에 업데이트한다.

만들기: python tools/bundle_firmware.py  (펌웨어를 빌드해 app/firmware/에 복사하고 manifest.json을 쓴다)
"""

from __future__ import annotations

import json
from pathlib import Path

BUNDLE_DIR = Path(__file__).resolve().parent / "firmware"
MANIFEST = BUNDLE_DIR / "manifest.json"


def parse_version(v: str | None) -> tuple[int, ...] | None:
    try:
        return tuple(int(x) for x in (v or "").split(".")[:3])
    except ValueError:
        return None


def bundled(platform: str) -> dict | None:
    """{"version", "file", "uf2"?} 또는 None (이 보드용 펌웨어가 앱에 없음)."""
    try:
        info = json.loads(MANIFEST.read_text(encoding="utf-8")).get(platform)
    except (OSError, ValueError):
        return None
    if not info or not (BUNDLE_DIR / info.get("file", "")).is_file():
        return None
    return info


def bundled_image(platform: str) -> bytes | None:
    info = bundled(platform)
    return (BUNDLE_DIR / info["file"]).read_bytes() if info else None


def update_available(platform: str, board_version: str | None) -> str | None:
    """앱에 더 새 펌웨어가 있으면 그 버전 문자열."""
    info = bundled(platform)
    new, cur = parse_version(info["version"]) if info else None, parse_version(board_version)
    if new and cur and new > cur:
        return info["version"]
    return None


def recovery_dir() -> Path:
    return BUNDLE_DIR
