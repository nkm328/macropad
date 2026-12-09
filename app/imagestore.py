"""사용자가 고른 이미지(키 아이콘, 대기화면)를 앱 데이터 폴더로 복사해 둔다.

설정에는 원본 대신 복사본 경로를 저장하므로, 원본을 지우거나 옮겨도 아이콘을 다시 그리거나
대기화면을 다시 보낼 수 있다. 파일 이름은 내용 해시라 같은 이미지는 한 번만 저장된다.
보드에는 영향이 없다 (보드에는 지금처럼 변환된 결과만 보낸다).
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

STORE = config.CONFIG_DIR / "images"


def _clean(path: str) -> Path:
    return Path(path.strip().strip('"'))


def in_store(path: str) -> bool:
    try:
        return _clean(path).resolve().parent == STORE.resolve()
    except OSError:
        return False


def import_image(path: str) -> str:
    """원본을 저장소로 복사하고 복사본 경로를 돌려준다. 이미 저장소 파일이거나 원본이 없으면 그대로."""
    if not path or in_store(path):
        return path
    src = _clean(path)
    try:
        data = src.read_bytes()
    except OSError:
        return path  # 원본이 없으면 손대지 않음 (경고는 화면에서)
    STORE.mkdir(parents=True, exist_ok=True)
    dst = STORE / f"{hashlib.sha1(data).hexdigest()[:16]}{src.suffix.lower()}"
    if not dst.exists():
        tmp = dst.with_suffix(dst.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(dst)
        log.info("이미지 보관: %s -> %s", src.name, dst.name)
    return str(dst)


def _refs(cfg: dict):
    """(dict, key) 쌍: 설정 안에서 이미지 경로가 들어 있는 곳."""
    for prof in cfg.get("profiles", []):
        for inp in prof.get("inputs", {}).values():
            disp = inp.get("display")
            if isinstance(disp, dict) and disp.get("image"):
                yield disp, "image"
    idle = cfg.get("idle") or {}
    if idle.get("media"):
        yield idle, "media"


def migrate(cfg: dict) -> bool:
    """예전 설정의 원본 경로를 복사본으로 바꾼다. 바뀐 것이 있으면 True."""
    changed = False
    for d, k in _refs(cfg):
        new = import_image(d[k])
        if new != d[k]:
            d[k] = new
            changed = True
    return changed


def cleanup(cfg: dict) -> int:
    """설정 어디에서도 쓰지 않는 복사본을 지운다. 지운 개수."""
    if not STORE.is_dir():
        return 0
    used = set()
    for d, k in _refs(cfg):
        try:
            used.add(_clean(d[k]).resolve())
        except OSError:
            pass
    n = 0
    for f in STORE.iterdir():
        try:
            if f.is_file() and f.resolve() not in used:
                f.unlink()
                n += 1
        except OSError:
            pass
    return n
