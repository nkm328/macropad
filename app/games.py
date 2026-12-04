"""PC에 설치된 게임 찾기 (Steam, Epic Games). 동작 라이브러리의 '게임' 분류에 쓴다."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger(__name__)

# 게임이 아닌 Steam 앱 (재배포 패키지, 런타임 등)
_STEAM_SKIP = re.compile(r"redistributable|steamworks|proton|steam linux runtime|steamvr|dedicated server|sdk",
                         re.I)


def short_label(name: str) -> str:
    """TFT 화면 이름(영문/숫자 7자). 영문이 없으면 'Game'."""
    words = re.findall(r"[A-Za-z0-9]+", name)
    if not words:
        return "Game"
    if len(words[0]) >= 4 or len(words) == 1:
        return words[0][:7]
    return "".join(w[0].upper() for w in words)[:7]  # 짧은 단어 여러 개면 머리글자


def _steam_root() -> Path | None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        p = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam"
        return p if p.is_dir() else None


def steam_games() -> list[tuple[str, str]]:
    """[(이름, steam://rungameid/<appid>)]"""
    root = _steam_root()
    if not root:
        return []
    libs = {root / "steamapps"}
    vdf = root / "steamapps" / "libraryfolders.vdf"
    try:
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8", errors="replace")):
            libs.add(Path(m.group(1).replace("\\\\", "\\")) / "steamapps")
    except OSError:
        pass
    games = {}
    for lib in libs:
        try:
            acfs = list(lib.glob("appmanifest_*.acf"))
        except OSError:  # 연결이 끊긴 외장 드라이브 등
            continue
        for acf in acfs:
            try:
                txt = acf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            appid = re.search(r'"appid"\s+"(\d+)"', txt)
            name = re.search(r'"name"\s+"([^"]+)"', txt)
            if appid and name and not _STEAM_SKIP.search(name.group(1)):
                games[appid.group(1)] = name.group(1)
    return sorted(((n, f"steam://rungameid/{a}") for a, n in games.items()), key=lambda g: g[0].lower())


def epic_games() -> list[tuple[str, str]]:
    d = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    out = []
    for item in d.glob("*.item"):
        try:
            m = json.loads(item.read_text(encoding="utf-8"))
            ns, cid, app = m["CatalogNamespace"], m["CatalogItemId"], m["AppName"]
            if m.get("bIsIncompleteInstall") or not m.get("LaunchExecutable"):
                continue  # 설치 중이거나 실행 파일이 없는 항목 (엔진, 도구)
            if m.get("MainGameAppName", app) != app:
                continue  # DLC
            out.append((m.get("DisplayName", app),
                        f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app}?action=launch&silent=true"))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out, key=lambda g: g[0].lower())


def installed_games() -> list[tuple[str, str, str]]:
    """[(목록 이름, 화면 이름, 실행 값)]"""
    try:
        found = [(f"{n}  (Steam)", n, u) for n, u in steam_games()] + \
                [(f"{n}  (Epic)", n, u) for n, u in epic_games()]
    except Exception:  # noqa: BLE001 - 게임 검색 실패가 앱 시작을 막으면 안 됨
        log.exception("게임 검색 실패")
        return []
    return [(title, short_label(name), url) for title, name, url in found]
