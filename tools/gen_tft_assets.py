"""TFT 화면에 쓰는 그림을 만들어 firmware/src/assets.h에 넣는다.

    python tools/gen_tft_assets.py     # numpy, Pillow, PySide6 필요. 펌웨어를 한 번 빌드해 TFT_eSPI가 있어야 함

- 키 아이콘(24x24, 4비트 투명도): app/glyphs.py의 ICONS 순서 = @GLYPH 번호
- 글꼴(8비트 투명도): 키 이름, 대기화면 시계와 날짜

- 다이얼(80x80 원형, RGB565): 어두운 바탕, 손잡이, 꺼진 점. 그라데이션 줄무늬가 보이지 않게 디더링한다.
- 투명도 그림(8비트): 다이얼 바깥 모양, 링 불빛, 켜진 점, 숫자와 글자. 펌웨어가 색과 밝기를 정해 겹쳐 그린다.
글자는 TFT_eSPI에 들어 있는 FreeSans 24pt를 줄여 가장자리를 부드럽게 만든다.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402

from app import glyphs  # noqa: E402

FONTS = ROOT / "firmware/.pio/libdeps/esp32dev/TFT_eSPI/Fonts/GFXFF"
OUT = ROOT / "firmware/src/assets.h"

W, H = 80, 80            # 다이얼 팝업 크기
CX, CY = 40.0, 40.0
R_DISC = 39.5            # 바깥 원. 이 밖으로는 뒤의 키 화면이 보인다
R_KNOB, R_FACE, R_RING, R_DOTS = 25.5, 17.0, 28.8, 34.8
DOTS = 15                # 270도를 나눈 점 개수
SS = 6                   # 확대해서 그린 뒤 줄이는 배율


# ---- 글꼴 ----
def load_font(name: str):
    s = (FONTS / f"{name}.h").read_text(encoding="utf-8", errors="replace")
    bits = bytes(int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]{2}", s.split("Glyphs[]")[0]))
    glyphs = [tuple(map(int, m)) for m in re.findall(
        r"\{\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(-?\d+),\s*(-?\d+)\s*\}", s.split("Glyphs[]")[1])]
    return bits, glyphs


def text_alpha(font, text: str, scale: float, spacing: float = 0.0) -> np.ndarray:
    """글자를 줄여 만든 투명도 그림 (0~1). spacing = 글자 사이 추가 간격(줄인 뒤 px)."""
    bits, glyphs = font
    pen, items = 10.0, []
    for ch in text:
        off, w, h, adv, dx, dy = glyphs[ord(ch) - 0x20]
        items.append((off, w, h, round(pen) + dx, dy))
        pen += adv + spacing / scale
    big = np.zeros((60, int(pen) + 20), np.float32)
    for off, w, h, x, dy in items:
        for i in range(w * h):
            if bits[off + i // 8] & (0x80 >> (i % 8)):
                big[45 + dy + i // w, x + i % w] = 1
    im = Image.fromarray((big * 255).astype(np.uint8))
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255


def trim(a: np.ndarray, cols_only: bool = False) -> np.ndarray:
    m = a > 0.04
    xs = np.where(m.any(0))[0]
    ys = np.where(m.any(1))[0]
    return a[:, xs[0]:xs[-1] + 1] if cols_only else a[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]


def glyph_cell(font, ch: str, scale: float) -> tuple[np.ndarray, int, float]:
    """글자 하나: (투명도 그림, 펜 위치에서 왼쪽 끝까지, 다음 글자까지의 거리). 확대해도 계단이 지지 않게 다듬는다."""
    bits, glyph_table = font
    off, w, h, adv, dx, dy = glyph_table[ord(ch) - 0x20]
    if not w:
        return np.zeros((round(60 * scale), 1), np.float32), 0, adv * scale
    big = np.zeros((60, w + 12), np.float32)
    for i in range(w * h):
        if bits[off + i // 8] & (0x80 >> (i % 8)):
            big[45 + dy + i // w, 6 + i % w] = 1
    k = 4
    im = Image.fromarray((big * 255).astype(np.uint8)).resize((big.shape[1] * k, 60 * k), Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(k * 0.55)).point(lambda v: 255 if v > 127 else 0)
    # 왼쪽 여백 6px(확대 전)이 펜 위치 dx-6에 온다. 정수 위치에 그리도록 소수부를 그림에 반영한다
    left = (dx - 6) * scale
    shift = left - np.floor(left)
    W2, H2 = int(np.ceil(big.shape[1] * scale + 1)), round(60 * scale)
    im = im.transform((W2 * 4, H2 * 4), Image.AFFINE, (k / scale / 4, 0, -shift * k / scale, 0, k / scale / 4, 0), Image.BILINEAR)
    a = np.asarray(im, np.float32).reshape(H2, 4, W2, 4).mean((1, 3)) / 255
    xs = np.where(a.max(0) > 0.04)[0]
    return a[:, xs[0]:xs[-1] + 1], int(np.floor(left)) + int(xs[0]), adv * scale


def icon_alpha(name: str) -> np.ndarray:
    n, k = glyphs.SIZE, 8
    img = glyphs.pixmap(name, "#FFFFFF", n * k).toImage().convertToFormat(QImage.Format_RGBA8888)
    a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(n * k, n * k, 4)[..., 3].astype(np.float32)
    return a.reshape(n, k, n, k).mean((1, 3)) / 255


# ---- 다이얼 ----
def grid():
    y, x = np.mgrid[0:H * SS, 0:W * SS].astype(np.float32)
    x = (x + 0.5) / SS - CX
    y = (y + 0.5) / SS - CY
    return x, y, np.hypot(x, y)


def down(a: np.ndarray) -> np.ndarray:
    return a.reshape(H, SS, W, SS, *a.shape[2:]).mean((1, 3))


def smooth(e0: float, e1: float, v: np.ndarray) -> np.ndarray:
    t = np.clip((v - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def dot_pos(i: int) -> tuple[float, float]:
    t = np.radians(135 + 270 * i / (DOTS - 1))  # 왼쪽 아래에서 시작해 시계 방향
    return float(np.cos(t) * R_DOTS), float(np.sin(t) * R_DOTS)


def dial_background() -> np.ndarray:
    x, y, r = grid()
    img = np.zeros((*r.shape, 3), np.float32)

    def put(color, a):
        img[:] = img * (1 - a[..., None]) + np.asarray(color, np.float32) * a[..., None]

    # 바탕: 남색, 다이얼 주위가 살짝 밝다
    put((14, 17, 28), np.ones_like(r))
    put((34, 40, 60), 0.75 * np.exp(-(r / 46) ** 2))
    put((52, 60, 82), 1 - smooth(0.5, 1.2, np.abs(r - R_DISC + 1.2)))  # 테두리
    put((4, 5, 9), 0.75 * np.exp(-((np.hypot(x, y - 5) - R_KNOB) / 7) ** 2) * (np.hypot(x, y - 5) > R_KNOB - 8))
    # 링이 들어갈 홈 (꺼져 있을 때의 색)
    put((34, 39, 52), 1 - smooth(0.9, 1.8, np.abs(r - R_RING)))
    put((3, 4, 8), 1 - smooth(R_KNOB + 0.8, R_KNOB + 1.6, r))
    # 손잡이: 위에서 빛을 받는 옆면
    v = np.clip((y + R_KNOB) / (2 * R_KNOB), 0, 1)
    side = np.stack([np.interp(v, [0, .22, .6, 1], c) for c in ([92, 66, 34, 10], [90, 64, 33, 11], [118, 88, 50, 18])], -1)
    a = 1 - smooth(R_KNOB - 0.5, R_KNOB + 0.5, r)
    img[:] = img * (1 - a[..., None]) + side * a[..., None]
    put((168, 168, 200), 0.75 * np.exp(-((r - R_KNOB + 1.0) / 0.8) ** 2) * np.clip(-y / R_KNOB, 0, 1) ** 1.5)
    # 윗면
    f = np.clip((y + R_FACE) / (2 * R_FACE), 0, 1)
    face = np.stack([np.interp(f, [0, 1], c) for c in ([74, 40], [72, 40], [100, 60])], -1)
    a = 1 - smooth(R_FACE - 0.6, R_FACE + 0.6, r)
    img[:] = img * (1 - a[..., None]) + face * a[..., None]
    put((140, 140, 172), 0.55 * np.exp(-((r - R_FACE) / 0.7) ** 2) * np.clip(0.35 - y / R_FACE, 0, 1))
    # 꺼진 점
    for i in range(DOTS):
        dx, dy = dot_pos(i)
        d = np.hypot(x - dx, y - dy)
        put((3, 5, 9), 0.8 * (1 - smooth(1.3, 2.3, d)))
        put((58, 64, 80), 1 - smooth(0.5, 1.2, d))
    return np.clip(down(img), 0, 255)


def ring_alpha() -> np.ndarray:
    _, _, r = grid()
    core = 1 - smooth(0.7, 1.6, np.abs(r - R_RING))
    halo = 0.40 * np.exp(-((r - R_RING) / 3.2) ** 2) * (r > R_KNOB + 0.5)
    return down(np.maximum(core, halo)[..., None])[..., 0]


def dot_alpha() -> np.ndarray:
    n, s = 13, 8
    y, x = np.mgrid[0:n * s, 0:n * s].astype(np.float32)
    d = np.hypot((x + .5) / s - n / 2, (y + .5) / s - n / 2)
    a = np.maximum(1 - smooth(0.9, 1.8, d), 0.45 * np.exp(-(d / 2.3) ** 2))
    return a.reshape(n, s, n, s).mean((1, 3))


def to565(img: np.ndarray) -> np.ndarray:
    """오차 확산 디더링 후 RGB565."""
    lv = np.array([31, 63, 31], np.float32)
    buf = img / 255 * lv
    h, w, _ = buf.shape
    out = np.zeros((h, w, 3), np.int32)
    for y in range(h):
        for x in range(w):
            q = np.clip(np.round(buf[y, x]), 0, lv)
            e = buf[y, x] - q
            out[y, x] = q
            if x + 1 < w:
                buf[y, x + 1] += e * 7 / 16
            if y + 1 < h:
                if x:
                    buf[y + 1, x - 1] += e * 3 / 16
                buf[y + 1, x] += e * 5 / 16
                if x + 1 < w:
                    buf[y + 1, x + 1] += e / 16
    return out[..., 0] << 11 | out[..., 1] << 5 | out[..., 2]


# ---- 출력 ----
def main() -> None:
    reg, bold = load_font("FreeSans24pt7b"), load_font("FreeSansBold24pt7b")
    lines = ["// tools/gen_tft_assets.py가 만든 파일. 직접 고치지 않는다.", "#pragma once", "#include <Arduino.h>", "",
             "struct AlphaMap {", "  uint8_t w, h;", "  const uint8_t *a;  // 0~255", "};", "",
             "struct FontGlyph {", "  uint16_t off;    // 데이터 위치", "  uint8_t w;", "  int8_t x;        // 펜 위치에서 왼쪽 끝까지",
             "  uint16_t adv;    // 다음 글자까지 (1/16px)", "};",
             "struct AlphaFont {", "  const char *chars;  // 들어 있는 글자", "  const FontGlyph *g;", "  const uint8_t *a;",
             "  uint8_t h;", "  uint8_t mid;     // 대문자의 세로 가운데", "};", ""]
    size = 0

    def emit(ctype: str, name: str, vals, fmt: str, per: int) -> None:
        lines.append(f"const {ctype} {name}[] PROGMEM = {{")
        lines.extend("  " + ",".join(fmt % v for v in vals[i:i + per]) + "," for i in range(0, len(vals), per))
        lines.append("};")

    def alpha(name: str, a: np.ndarray) -> str:
        nonlocal size
        v = np.clip(np.round(a * 255), 0, 255).astype(int)
        emit("uint8_t", f"{name}_A", v.ravel().tolist(), "%d", 40)
        size += v.size
        return f"{{{v.shape[1]}, {v.shape[0]}, {name}_A}}"

    bg = to565(dial_background())
    swapped = ((bg & 0xFF) << 8 | bg >> 8).ravel().tolist()  # TFT로 바로 보내는 바이트 순서
    emit("uint16_t", "DIAL_BG", swapped, "0x%04X", 20)
    size += bg.size * 2

    _, _, r = grid()
    disc = down((1 - smooth(R_DISC - 0.5, R_DISC + 0.5, r))[..., None])[..., 0]
    ring = ring_alpha()
    ys, xs = np.where(ring > 0.01)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    one = {"DIAL_MASK": alpha("DIAL_MASK", disc), "DIAL_RING": alpha("DIAL_RING", ring[y0:y1, x0:x1]), "DIAL_DOT": alpha("DIAL_DOT", dot_alpha())}
    for name, scale, sp in (("TXT_MUTE", 0.34, 1.0), ("TXT_MUTE_S", 0.25, 0.3)):
        one[name] = alpha(name, trim(text_alpha(bold, "MUTE", scale, sp)))
    for k, v in one.items():
        lines.append(f"constexpr AlphaMap {k} = {v};")

    for name, font, scale in (("NUM_S", reg, 0.38), ("NUM_L", bold, 0.40)):  # 0~9, %
        cells = [trim(text_alpha(font, c, scale), True) for c in "0123456789%"]
        rows = np.where(np.concatenate(cells, 1).max(1) > 0.04)[0]  # 모든 글자의 높이를 맞춘다
        refs = [alpha(f"{name}{i}", c[rows[0]:rows[-1] + 1]) for i, c in enumerate(cells)]
        lines.append(f"constexpr AlphaMap {name}[11] = {{{', '.join(refs)}}};")

    ascii_ = "".join(map(chr, range(0x20, 0x7F)))
    for name, font, scale, chars in (("FONT_KEY", bold, 0.28, ascii_), ("FONT_CLOCK", bold, 1.06, "0123456789:"),
                                     ("FONT_DATE", reg, 0.36, " 0123456789.SUNMOTEWDHFRIA")):
        cells = [glyph_cell(font, c, scale) for c in chars]
        ink = np.max([c[0].max(1) for c in cells], 0)
        rows = np.where(ink > 0.04)[0]
        top, bottom = rows[0], rows[-1] + 1
        data, table = [], []
        for a, x, adv in cells:
            table.append("{%d,%d,%d,%d}" % (len(data), a.shape[1], x, round(adv * 16)))
            data += np.clip(np.round(a[top:bottom] * 255), 0, 255).astype(int).ravel().tolist()
        emit("uint8_t", f"{name}_A", data, "%d", 40)
        size += len(data) + 6 * len(table)
        lines.append(f"const FontGlyph {name}_G[] PROGMEM = {{{', '.join(table)}}};")
        text = chars.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'constexpr AlphaFont {name} = {{"{text}", {name}_G, {name}_A, {bottom - top}, '
                     f"{round((45 - 17) * scale) - top}}};")

    n = glyphs.SIZE
    packed = []
    for name, _ in glyphs.ICONS:
        v = np.clip(np.round(icon_alpha(name) * 15), 0, 15).astype(int).ravel()
        packed += (v[0::2] << 4 | v[1::2]).tolist()
    emit("uint8_t", "GLYPH_A", packed, "%d", 40)
    size += len(packed)
    lines += [f"constexpr uint8_t GLYPH_SIZE = {n}, GLYPH_COUNT = {len(glyphs.ICONS)};",
              f"constexpr uint16_t GLYPH_BYTES = {n * n // 2};"]

    lines += ["", f"constexpr int16_t DIAL_D = {W}, DIAL_C = {CX:.0f};",
              f"constexpr int16_t DIAL_RING_X = {x0}, DIAL_RING_Y = {y0};",
              f"constexpr uint8_t DIAL_DOTS = {DOTS};",
              "constexpr int8_t DIAL_DOT_POS[DIAL_DOTS][2] = {"
              + ", ".join("{%d, %d}" % tuple(round(v - 0.5) for v in dot_pos(i)) for i in range(DOTS)) + "};", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: 플래시 {size / 1024:.1f}KB")


if __name__ == "__main__":
    app = QGuiApplication([])
    main()
