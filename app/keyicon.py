"""TFT 키 칸(51x48) 아이콘 렌더링: 이미지 + 이름(글자색/크기/위치/외곽선)을 PC에서 그려 RGB565로 보낸다.

펌웨어 ui.cpp의 CELL_W/CELL_H, icons.cpp의 ICON_BYTES와 크기가 같아야 한다.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

CELL_W, CELL_H = 51, 48  # 펌웨어 0.9.0부터 (이전 51x38)
ICON_BYTES = CELL_W * CELL_H * 2
KEY_CELLS = 6  # TFT에 칸이 있는 입력 (KEY1~6)
RADIUS = 4

DEFAULT_DISPLAY = {
    "custom": False,       # False면 보드가 기본 글자 칸을 그린다
    "image": "",           # 배경 이미지 경로 (없으면 배경색)
    "fit": "cover",        # cover = 꽉 채우기, contain = 전체 보이기
    "bg": "#202428",       # 배경색
    "text_color": "#FFFFFF",
    "font_px": 14,         # 글자 크기 (px)
    "text_pos": "center",  # top / center / bottom
    "show_text": True,
    "outline": True,       # 글자 외곽선 (이미지 위에서 잘 보이게)
}
FONT_MIN, FONT_MAX = 8, 24

_image_cache: dict[tuple[str, float], QImage] = {}


def display_of(inp: dict | None) -> dict:
    d = dict(DEFAULT_DISPLAY)
    d.update((inp or {}).get("display") or {})
    return d


def _load_image(path: str) -> QImage | None:
    p = Path(path.strip().strip('"'))
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return None
    key = (str(p), mtime)
    img = _image_cache.get(key)
    if img is None:
        img = QImage(str(p))
        if img.isNull():
            return None
        _image_cache.clear()  # 마지막 몇 개만 필요하므로 단순하게
        _image_cache[key] = img
    return img


def render(display: dict, label: str, scale: int = 1) -> QImage:
    """키 칸 이미지를 그린다. scale은 미리보기 확대용(보드 전송은 1)."""
    w, h = CELL_W * scale, CELL_H * scale
    out = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    out.fill(QColor("#000000"))
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setRenderHint(QPainter.TextAntialiasing)
    cell = QRectF(0, 0, w, h)
    clip = QPainterPath()
    clip.addRoundedRect(cell, RADIUS * scale, RADIUS * scale)
    p.setClipPath(clip)
    p.fillRect(cell, QColor(display.get("bg") or DEFAULT_DISPLAY["bg"]))

    img = _load_image(display.get("image", "")) if display.get("image") else None
    if img is not None:
        iw, ih = img.width(), img.height()
        k = (max if display.get("fit", "cover") == "cover" else min)(w / iw, h / ih)
        tw, th = iw * k, ih * k
        p.drawImage(QRectF((w - tw) / 2, (h - th) / 2, tw, th), img)

    if display.get("show_text", True) and label:
        px = max(FONT_MIN, min(FONT_MAX, int(display.get("font_px", 14))))
        font = QFont("Segoe UI")
        font.setFamilies(["Segoe UI", "Malgun Gothic"])
        font.setPixelSize(px * scale)
        font.setWeight(QFont.DemiBold)
        fm = QFontMetricsF(font)
        tw = fm.horizontalAdvance(label)
        pad = 3 * scale
        x = (w - tw) / 2
        pos = display.get("text_pos", "center")
        if pos == "top":
            base = pad + fm.ascent()
        elif pos == "bottom":
            base = h - pad - fm.descent()
        else:
            base = (h + fm.ascent() - fm.descent()) / 2
        path = QPainterPath()
        path.addText(QPointF(x, base), font, label)
        if display.get("outline", True):
            p.setPen(QPen(QColor(0, 0, 0, 220), 2.4 * scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(display.get("text_color") or "#FFFFFF"))
        p.drawPath(path)
    p.end()
    return out


def label_fits(display: dict, label: str) -> bool:
    """이름이 칸 폭 안에 들어가는지 (미리보기 경고용)."""
    px = max(FONT_MIN, min(FONT_MAX, int(display.get("font_px", 14))))
    font = QFont("Segoe UI")
    font.setFamilies(["Segoe UI", "Malgun Gothic"])
    font.setPixelSize(px)
    font.setWeight(QFont.DemiBold)
    return QFontMetricsF(font).horizontalAdvance(label) <= CELL_W - 4


def to_rgb565(img: QImage) -> bytes:
    """보드 전송용 RGB565 빅엔디언(상위 바이트 먼저, TFT_eSPI pushImage 그대로)."""
    im = img.convertToFormat(QImage.Format_RGB16, Qt.DiffuseDither)
    bpl = im.bytesPerLine()
    raw = bytes(im.constBits())
    out = bytearray(ICON_BYTES)
    row = CELL_W * 2
    for y in range(CELL_H):
        line = raw[y * bpl:y * bpl + row]
        o = y * row
        out[o:o + row:2] = line[1::2]
        out[o + 1:o + row:2] = line[0::2]
    return bytes(out)


def icon_bytes(display: dict, label: str) -> bytes | None:
    """사용자 지정 아이콘이면 RGB565 바이트, 아니면 None (보드 기본 표시)."""
    if not display.get("custom"):
        return None
    return to_rgb565(render(display, label))


def icon_hash(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()[:16]
