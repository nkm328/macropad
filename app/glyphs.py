"""TFT 키 칸의 기본 아이콘 (이름 위에 그려지는 단색 그림).

그림은 보드 펌웨어에 들어 있고 앱은 번호만 보낸다(@GLYPH). 직접 고른 이미지로 칸 전체를 꾸미는
'사용자 지정 이미지'(keyicon.py)와는 별개이며, 그 이미지를 쓰는 키에는 표시되지 않는다.

- 원본: assets/icons.json (Lucide, ISC). 펌웨어용 데이터는 tools/gen_tft_assets.py가 만든다.
- ICONS의 순서가 곧 보드로 보내는 번호다. 새 아이콘은 맨 뒤에만 추가하고 순서를 바꾸지 않는다.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

ICONS: list[tuple[str, str]] = [  # (icons.json의 이름, 선택 창에 보일 이름)
    ("copy", "복사"), ("clipboard-paste", "붙여넣기"), ("scissors", "잘라내기"), ("undo-2", "실행 취소"),
    ("redo-2", "다시 실행"), ("text-select", "모두 선택"), ("save", "저장"), ("search", "찾기"),
    ("replace", "바꾸기"), ("file-plus", "새 파일"), ("folder-open", "열기"), ("bold", "굵게"),
    ("italic", "기울임"), ("underline", "밑줄"), ("printer", "인쇄"), ("play", "재생"),
    ("pause", "일시정지"), ("skip-forward", "다음 곡"), ("skip-back", "이전 곡"), ("square", "정지"),
    ("volume-2", "볼륨 업"), ("volume-1", "볼륨 다운"), ("volume-x", "음소거"), ("activity", "작업 관리자"),
    ("lock", "잠금"), ("monitor", "바탕 화면"), ("crop", "화면 캡처"), ("folder", "폴더"),
    ("settings", "설정"), ("layers", "작업 보기"), ("terminal", "터미널"), ("clipboard-list", "클립보드 기록"),
    ("smile", "이모지"), ("bell", "알림"), ("sliders-horizontal", "빠른 설정"), ("mic", "마이크"),
    ("mic-off", "마이크 끄기"), ("cast", "화면 전송"), ("camera", "카메라"), ("zoom-in", "확대"),
    ("zoom-out", "축소"), ("gamepad-2", "게임"), ("circle-dot", "녹화"), ("film", "영상"),
    ("x", "닫기"), ("app-window", "프로그램"), ("maximize", "최대화"), ("minimize", "최소화"),
    ("panel-left", "왼쪽 창"), ("panel-right", "오른쪽 창"), ("arrow-right-left", "전환"), ("plus", "추가"),
    ("rotate-ccw", "되돌리기"), ("rotate-cw", "새로 고침"), ("arrow-left", "왼쪽"), ("arrow-right", "오른쪽"),
    ("link", "주소"), ("eye-off", "비공개"), ("star", "즐겨찾기"), ("download", "다운로드"),
    ("history", "기록"), ("fullscreen", "전체 화면"), ("code", "코드"), ("video", "화상 회의"),
    ("monitor-up", "화면 공유"), ("hand", "손 들기"), ("headphones", "헤드셋"), ("command", "명령"),
    ("message-square", "메시지"), ("bug", "디버그"), ("align-left", "정렬"), ("calculator", "계산기"),
    ("globe", "웹"), ("youtube", "YouTube"), ("palette", "그림판"), ("mail", "메일"),
    ("calendar", "일정"), ("house", "홈"), ("heart", "하트"), ("zap", "번개"),
    ("keyboard", "키보드"), ("type", "글자"), ("list-video", "매크로"), ("rocket", "로켓"),
    ("music", "음악"), ("file-text", "문서"), ("trash-2", "삭제"), ("refresh-cw", "동기화"),
    ("power", "전원"), ("moon", "절전"), ("phone", "전화"), ("chevron-up", "위로"),
    ("chevron-down", "아래로"), ("square-play", "동영상"), ("lightbulb", "아이디어"), ("user", "사용자"),
    ("image", "사진"),
]
INDEX = {name: i for i, (name, _) in enumerate(ICONS)}
KO = dict(ICONS)
SIZE = 24           # 보드에서 그려지는 크기(px)
FILLED = {"play", "pause", "skip-forward", "skip-back", "square"}  # 속을 채워 그리는 아이콘

DEFAULT = {"on": True, "name": "auto"}  # inp["glyph"]: name = "auto" 또는 ICONS의 이름

# ---- 동작 -> 아이콘 자동 선택 ----
_KEYS = {
    "ctrl+c": "copy", "ctrl+v": "clipboard-paste", "ctrl+x": "scissors", "ctrl+z": "undo-2", "ctrl+y": "redo-2",
    "ctrl+shift+z": "redo-2", "ctrl+a": "text-select", "ctrl+s": "save", "ctrl+shift+s": "save", "ctrl+f": "search",
    "ctrl+h": "replace", "ctrl+n": "file-plus", "ctrl+o": "folder-open", "ctrl+shift+v": "clipboard-paste",
    "ctrl+b": "bold", "ctrl+i": "italic", "ctrl+u": "underline", "ctrl+p": "printer",
    "ctrl+shift+esc": "activity", "win+l": "lock", "win+d": "monitor", "win+shift+s": "crop", "win+e": "folder",
    "win+i": "settings", "win+tab": "layers", "win+r": "terminal", "win+v": "clipboard-list", "win+period": "smile",
    "win+s": "search", "win+n": "bell", "win+a": "sliders-horizontal", "win+h": "mic", "win+alt+k": "mic-off",
    "win+p": "monitor", "win+printscreen": "camera", "printscreen": "camera", "win+plus": "zoom-in",
    "win+g": "gamepad-2", "win+alt+r": "circle-dot", "win+alt+g": "film",
    "alt+f4": "x", "alt+tab": "arrow-right-left", "win+up": "maximize", "win+down": "minimize",
    "win+left": "panel-left", "win+right": "panel-right", "ctrl+win+right": "arrow-right",
    "ctrl+win+left": "arrow-left", "ctrl+win+d": "plus",
    "ctrl+t": "plus", "ctrl+w": "x", "ctrl+shift+t": "rotate-ccw", "ctrl+tab": "arrow-right",
    "ctrl+shift+tab": "arrow-left", "f5": "rotate-cw", "ctrl+r": "rotate-cw", "alt+left": "arrow-left",
    "alt+right": "arrow-right", "ctrl+plus": "zoom-in", "ctrl+minus": "zoom-out", "ctrl+l": "link",
    "ctrl+shift+n": "eye-off", "ctrl+d": "star", "ctrl+j": "download", "ctrl+0": "search", "f11": "fullscreen",
    "f12": "code", "ctrl+shift+m": "mic", "ctrl+shift+o": "video", "alt+a": "mic", "alt+v": "video",
    "alt+s": "monitor-up", "ctrl+shift+k": "hand", "ctrl+e": "video", "ctrl+shift+d": "headphones",
    "ctrl+shift+p": "command", "ctrl+slash": "message-square", "ctrl+backquote": "terminal",
    "shift+alt+f": "align-left", "delete": "trash-2", "up": "chevron-up", "down": "chevron-down",
    "pageup": "chevron-up", "pagedown": "chevron-down", "left": "arrow-left", "right": "arrow-right",
}
_MEDIA = {"play_pause": "play", "next": "skip-forward", "prev": "skip-back", "stop": "square",
          "vol_up": "volume-2", "vol_down": "volume-1", "mute": "volume-x"}
_RUN = [  # 실행 대상에 이 글자가 들어 있으면
    ("youtu", "youtube"), ("meet.google", "video"), ("zoom", "video"), ("teams", "video"), ("mail", "mail"),
    ("outlook", "mail"), ("calendar", "calendar"), ("calc", "calculator"), ("notepad", "file-text"),
    ("explorer", "folder"), ("wt.exe", "terminal"), ("cmd", "terminal"), ("powershell", "terminal"),
    ("mspaint", "palette"), ("ms-screenclip", "crop"), ("ms-settings:sound", "volume-2"), ("ms-settings", "settings"),
    ("spotify", "music"), ("steam", "gamepad-2"), ("epicgames", "gamepad-2"), ("discord", "headphones"),
    ("slack", "message-square"), ("kakaotalk", "message-square"), ("code", "code"), ("://", "globe"),
    (".png", "image"), (".jpg", "image"), (".mp4", "square-play"), (".mp3", "music"), (".pdf", "file-text"),
]


def auto(action: dict | None) -> str | None:
    """동작에 어울리는 아이콘. 동작이 없으면 None, 딱 맞는 게 없으면 동작 종류를 나타내는 아이콘."""
    t, v = (action or {}).get("type", "none"), (action or {}).get("value", "")
    if t == "keys":
        return _KEYS.get(str(v).lower().replace(" ", ""), "keyboard") if v else None
    if t == "media":
        return _MEDIA.get(v, "music")
    if t == "run":
        s = str(v).lower()
        return next((icon for k, icon in _RUN if k in s), "rocket") if s else None
    return {"text": "type", "macro": "list-video"}.get(t)


def setting(inp: dict | None) -> dict:
    g = dict(DEFAULT, **((inp or {}).get("glyph") or {}))
    if g["name"] != "auto" and g["name"] not in INDEX:
        g["name"] = "auto"
    return g


def resolve(inp: dict | None, enabled: bool = True) -> str | None:
    """이 키에 실제로 그릴 아이콘 이름 (없으면 None)."""
    g = setting(inp)
    if not enabled or not g["on"]:
        return None
    return auto((inp or {}).get("action")) if g["name"] == "auto" else g["name"]


# ---- 그리기 ----
@lru_cache(maxsize=1)
def _bodies() -> dict[str, str]:
    path = Path(__file__).with_name("assets") / "icons.json"
    return json.loads(path.read_text(encoding="utf-8"))["icons"]


def svg(name: str, color: str = "#FFFFFF") -> bytes:
    fill = color if name in FILLED else "none"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{fill}" stroke="{color}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_bodies()[name]}</svg>').encode()


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, px: int) -> QPixmap:
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg(name, color))).render(p)
    p.end()
    return pm


# ---- 프로필 강조색 ----
DEFAULT_COLOR = "#00C2E0"
SWATCHES = [("시안", "#00C2E0"), ("파랑", "#4D9BFF"), ("보라", "#A07CFF"), ("분홍", "#FF6FB1"),
            ("빨강", "#FF5C5C"), ("주황", "#FF9A3D"), ("노랑", "#FFD23F"), ("초록", "#3DDC84")]


def visible(color: str | None) -> QColor:
    """검은 화면에서 안 보일 만큼 어두운 색은 색조를 유지한 채 밝힌다."""
    c = QColor(color or DEFAULT_COLOR)
    if not c.isValid():
        c = QColor(DEFAULT_COLOR)
    for _ in range(20):
        if 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue() >= 90:
            break
        c = QColor((c.red() * 9 + 255) // 10, (c.green() * 9 + 255) // 10, (c.blue() * 9 + 255) // 10)
    return c


def profile_color(prof: dict) -> QColor:
    return visible(prof.get("color"))


def on_accent(c: QColor) -> QColor:
    """강조색 위에 올리는 글자색 (펌웨어 onAccent와 같은 기준)."""
    return QColor("#090B0E" if 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue() >= 110 else "#FFFFFF")


def mix(a: QColor, b: QColor, t: float) -> QColor:
    t = min(1.0, max(0.0, t))
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def paint_cell(p: QPainter, cell: QRectF, k: float, label: str, icon: str | None, accent: QColor,
               level: float = 0.0, border: QPen | None = None) -> None:
    """보드의 기본 키 칸을 흉내 낸다 (펌웨어 ui.cpp paintKey와 같은 배치). k = 화면 1px의 크기, level = 눌림 0~1."""
    over = on_accent(accent)
    p.setPen(border or QPen(QColor("#282C34"), max(0.7, 0.8 * k)))
    p.setBrush(mix(QColor("#181C20"), accent, level))
    p.drawRoundedRect(cell, 4 * k, 4 * k)
    if icon:
        size = SIZE * k
        dpr = p.device().devicePixelRatioF()
        pm = pixmap(icon, mix(accent, over, level).name(), max(8, round(size * dpr)))
        r = QRectF(cell.x() + (cell.width() - size) / 2, cell.y() + 5 * k, size, size)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(r, pm, QRectF(pm.rect()))
    f = QFont("Arial")
    f.setPixelSize(max(6, round(13 * k)))
    f.setBold(True)
    w = QFontMetricsF(f).horizontalAdvance(label)
    if w > cell.width() - 4 * k:  # 보드처럼 글자 사이를 좁힌다
        f.setStretch(max(60, int(100 * (cell.width() - 4 * k) / w)))
    p.setFont(f)
    p.setPen(mix(QColor("#F2F4F7"), over, level))
    p.drawText(QRectF(cell.x(), cell.y() + 30 * k, cell.width(), 18 * k), Qt.AlignCenter, label)


def cell_pixmap(label: str, icon: str | None, accent: QColor, w: int, h: int, scale: int = 2) -> QPixmap:
    pm = QPixmap(w * scale, h * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    paint_cell(p, QRectF(0.5, 0.5, w * scale - 1, h * scale - 1), scale, label, icon, accent)
    p.end()
    return pm


def swatch(color: str | QColor, px: int = 14) -> QPixmap:
    """메뉴와 탭에 쓰는 둥근 색 견본."""
    pm = QPixmap(px * 3, px * 3)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(3, 3, px * 3 - 6, px * 3 - 6)
    p.end()
    pm.setDevicePixelRatio(3)
    return pm
