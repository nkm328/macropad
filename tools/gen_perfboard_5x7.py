"""5x7cm 양면 만능기판 1장 배선도 (ESP32 뒷면에 바로 납땜, WeAct 1.8" TFT는 케이스 윗판에 두고 전선 8가닥으로 연결). 실행: python tools/gen_perfboard_5x7.py
-> docs/images/perf57_front.png, perf57_back.png

구멍 이름 = 기판에 인쇄된 표기대로 줄(A~X, USB 쪽부터) + 열(1~18, 앞에서 볼 때 왼쪽부터). 예: A6.
앞뒤 어느 쪽에서 봐도 같은 구멍은 같은 이름이다. 코드 안에서는 (열 글자 NAME, 줄 번호)로 다루고 표시할 때만 바꾼다.
핀 번호는 firmware/include/config.h, platformio.ini와 같아야 하므로 아래에서 대조한다.
"""

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
for f in ("malgun.ttf", "malgunbd.ttf"):
    font_manager.fontManager.addfont(f"C:/Windows/Fonts/{f}")
plt.rcParams["font.family"] = "Malgun Gothic"

COLS, ROWS = 18, 24
ESP_GAP = 10  # ESP32 두 핀 줄 사이 구멍 칸 수 (25.4mm = 10, 22.86mm = 9). 실물을 꽂아 보고 맞춘다
NAME = "ABCDEFGHIJKLMNOPQR"  # 코드 안의 열 이름 (표시할 때는 1~18)
ROW_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWX"  # 기판에 인쇄된 줄 이름


def hname(c, r):
    """(열 글자, 줄 번호) -> 기판 표기. 예: ('F', 1) -> 'A6'"""
    return f"{ROW_LETTERS[r - 1]}{NAME.index(c) + 1}"

# ESP32 DevKitC 38핀. USB 쪽(1번 줄)부터. 뒷면에서 부품면이 보이게 꽂으므로 앞에서 보면 좌우가 이렇게 된다
L_PINS = ["5V", "CMD", "D3", "D2", "13", "GND", "12", "14", "27", "26", "25", "33", "32", "35", "34", "VN", "VP", "EN", "3V3"]
R_PINS = ["CLK", "D0", "D1", "15", "2", "0", "4", "16", "17", "5", "18", "19", "GND", "21", "RX", "TX", "22", "23", "GND"]
L_COL = "F"
R_COL = NAME[NAME.index(L_COL) + ESP_GAP]
ESP = {**{(L_COL, i + 1): p for i, p in enumerate(L_PINS)}, **{(R_COL, i + 1): p for i, p in enumerate(R_PINS)}}

# WeAct Studio 1.8" ST7735S 모듈은 케이스 윗판에 고정한다. 모듈 수 핀에 암 점퍼선 8가닥을 끼우고 반대쪽을 1열 E~L에 납땜
TFT = ["BL", "CS", "DC", "RST", "SDA", "SCL", "VCC", "GND"]  # E1(위) ~ L1(아래)
TFT_ROW = 5
RAIL_3V3, RAIL_GND, IN_ROW, OUT_ROW = 21, 22, 23, 24
OUTS = {"B": ("21", "왼쪽 CLK"), "C": ("22", "왼쪽 DT"), "D": ("19", "왼쪽 SW"),
        "G": ("32", "KEY1"), "H": ("25", "KEY2"), "I": ("26", "KEY3"), "J": ("27", "KEY4"), "K": ("14", "KEY5"), "L": ("13", "KEY6"),
        "O": ("33", "오른쪽 SW"), "P": ("35", "오른쪽 DT"), "Q": ("34", "오른쪽 CLK")}

# 펌웨어와 대조
cfg = (ROOT / "firmware/include/config.h").read_text(encoding="utf-8")
ini = (ROOT / "firmware/platformio.ini").read_text(encoding="utf-8")
keys = re.search(r"KEY_PINS\[KEY_COUNT\] = \{([^}]*)\}", cfg).group(1).replace(" ", "").split(",")
assert [OUTS[c][0] for c in "GHIJKL"] == keys
enc = re.findall(r"^\s*\{(\d+), (\d+), (\d+)\},", cfg, re.M)
assert enc == [tuple(OUTS[c][0] for c in "BCD"), tuple(OUTS[c][0] for c in "QPO")]
TFT_GPIO = {n: re.search(rf"-D {d}=(\d+)", ini).group(1) for n, d in
            (("SCL", "TFT_SCLK"), ("SDA", "TFT_MOSI"), ("DC", "TFT_DC"), ("RST", "TFT_RST"), ("CS", "TFT_CS"))}


def hole(gpio):
    return next(k for k, v in ESP.items() if v == gpio)


# 안쪽 전선: (번호, 시작 구멍, 이름, 끝 구멍, 이름, 색)
RED, ORG, GRY = "#dc2626", "#ea580c", "#374151"
PAL = ["#2563eb", "#16a34a", "#9333ea", "#db2777", "#0891b2"]
WIRES = [(hole("5V"), "5V", ("B", TFT_ROW + TFT.index("VCC")), "TFT VCC", RED),
         ((R_COL, 19), "GND", (R_COL, RAIL_GND), "GND 줄", GRY),
         (("B", RAIL_GND), "GND 줄", ("B", TFT_ROW + TFT.index("GND")), "TFT GND", GRY),
         (("C", RAIL_3V3), "3V3 줄", ("B", TFT_ROW + TFT.index("BL")), "TFT BL", ORG)]  # 백라이트 항상 켬
for i, n in enumerate(("SCL", "SDA", "DC", "RST", "CS")):
    WIRES.append((hole(TFT_GPIO[n]), TFT_GPIO[n], ("B", TFT_ROW + TFT.index(n)), f"TFT {n}", PAL[i]))
for i, (c, (g, n)) in enumerate(OUTS.items()):
    WIRES.append((hole(g), g, (c, IN_ROW), n, PAL[i % 5]))


def base(title, sub, back):
    fig, ax = plt.subplots(figsize=(10.5, 12.2), dpi=120)
    ax.set_xlim(-5.2, COLS + 6.2)
    ax.set_ylim(ROWS + 4.4, -4.2)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((-0.35, -1.25), COLS + 0.7, ROWS + 2.5, boxstyle="round,pad=0,rounding_size=0.5", fc="#2f6b4f", ec="#1d4634", lw=1.5))
    ax.text(COLS / 2, -3.4, title, ha="center", fontsize=16, weight="bold")
    ax.text(COLS / 2, -2.6, sub, ha="center", fontsize=9.5, color="#555")

    def xy(c, r):
        i = NAME.index(c)
        return (COLS - 1 - i if back else i) + 0.5, r - 0.5

    for c in NAME:
        x, _ = xy(c, 1)
        for y in (-0.75, ROWS + 0.75):
            ax.text(x, y, str(NAME.index(c) + 1), ha="center", va="center", fontsize=8.5, color="white", weight="bold")
        for r in range(1, ROWS + 1):
            ax.add_patch(Circle(xy(c, r), 0.27, fc="#d8b45a", ec="#8c7330", lw=0.4, zorder=2))
            ax.add_patch(Circle(xy(c, r), 0.11, fc="#1d4634", ec="none", zorder=2))
    for r in range(1, ROWS + 1):
        ax.text(-0.75, r - 0.5, ROW_LETTERS[r - 1], ha="center", va="center", fontsize=8.5, color="#333", weight="bold")
        ax.text(COLS + 0.75, r - 0.5, ROW_LETTERS[r - 1], ha="center", va="center", fontsize=8.5, color="#333", weight="bold")
    return fig, ax, xy


def dot(ax, p, c, r=0.36, z=6):
    ax.add_patch(Circle(p, r, fc=c, ec="white", lw=0.8, zorder=z))


def tag(ax, p, s, c="#111", ha="left", size=7.5, z=8):
    ax.text(*p, s, fontsize=size, color=c, ha=ha, va="center", weight="bold", zorder=z,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.88))


def color_of(pin):
    return {"5V": RED, "3V3": ORG, "GND": GRY}.get(pin)


def front():
    fig, ax, xy = base("앞면 (전선을 까는 면)", "얇은 전선은 모두 이 면에. 1열 E~L은 TFT 모듈로 가는 전선 8가닥", False)
    used = {w[0] for w in WIRES} | {("F", 19)}
    for (c, r), pin in ESP.items():
        on = (c, r) in used
        dot(ax, xy(c, r), (color_of(pin) or "#facc15") if on else "#9ca3af", 0.33 if on else 0.25)
    for side, col, ha, dx in (("L", L_COL, "right", -0.42), ("R", R_COL, "left", 0.42)):
        for i, pin in enumerate(L_PINS if side == "L" else R_PINS):
            x, y = xy(col, i + 1)
            if (col, i + 1) in used:
                tag(ax, (x + dx, y), pin, ha=ha, size=7)
    # TFT 모듈로 가는 전선 8가닥 (1열 E~L에 넣고 뒷면에서 납땜)
    x, y = xy("A", TFT_ROW)
    for i, n in enumerate(TFT):
        ax.plot([x, -0.3], [y + i, y + i], color="#111", lw=3, zorder=5, solid_capstyle="round")
        dot(ax, (x, y + i), "#111", 0.3)
        ax.text(-1.25, y + i, n, ha="right", va="center", fontsize=8.5, weight="bold")
    ax.text(-1.25, y - 1.2, "← TFT 모듈\n(케이스 윗판)", ha="right", va="center", fontsize=8, color="#b91c1c", weight="bold")
    # 전원 줄
    for row, c, n in ((RAIL_3V3, ORG, "3V3 줄"), (RAIL_GND, GRY, "GND 줄")):
        a, b = xy("B", row), xy("Q", row)
        ax.plot([a[0], b[0]], [a[1], b[1]], color=c, lw=5, zorder=3, solid_capstyle="round")
        tag(ax, (COLS + 1.4, b[1]), n, c, size=8.5)
    a, b = xy("F", 19), xy("F", RAIL_3V3)
    ax.plot([a[0], b[0]], [a[1], b[1]], color=ORG, lw=4, zorder=3)
    # 전선
    for n, (p, pn, q, qn, c) in enumerate(WIRES, 1):
        (x0, y0), (x1, y1) = xy(*p), xy(*q)
        ax.plot([x0, x1], [y0, y1], color=c, lw=1.7, alpha=0.85, zorder=4)
        dot(ax, (x1, y1), c, 0.34)
        ax.text(x1, y1, str(n), color="white", fontsize=6.5, ha="center", va="center", weight="bold", zorder=9)
        dot(ax, (x0, y0), c, 0.34)
        ax.text(x0, y0, str(n), color="white", fontsize=6.5, ha="center", va="center", weight="bold", zorder=9)
    for c, (g, n) in OUTS.items():
        x, y = xy(c, OUT_ROW)
        ax.plot([x, x], [y - 1, y], color="#111", lw=3, zorder=5)
        dot(ax, (x, y), "#111", 0.3)
        ax.text(x, ROWS + 1.45, n, rotation=90, ha="center", va="top", fontsize=8.5, weight="bold")
    fig.savefig(OUT / "perf57_front.png", bbox_inches="tight")
    plt.close(fig)


def back():
    fig, ax, xy = base("뒷면 (ESP32를 납땜하는 면)", "기판을 좌우로 뒤집어 본 모습. 숫자(열)도 거꾸로 보인다", True)
    for col, pins in ((L_COL, L_PINS), (R_COL, R_PINS)):
        x, y = xy(col, 1)
        ax.add_patch(Rectangle((x - 0.5, y - 0.5), 1, 19, fc="#111827", ec="white", lw=1, zorder=4))
        right = x > xy(R_COL if col == L_COL else L_COL, 1)[0]
        for i, pin in enumerate(pins):
            dot(ax, (x, y + i), color_of(pin) or "#e5e7eb", 0.2, 6)
            tag(ax, (x + (-0.62 if right else 0.62), y + i), pin, ha="right" if right else "left", size=7)
    x0, x1 = sorted((xy(L_COL, 1)[0], xy(R_COL, 1)[0]))
    ax.add_patch(FancyBboxPatch((x0 - 0.65, -1.5), x1 - x0 + 1.3, 22.2, boxstyle="round,pad=0,rounding_size=0.3", fill=False, ec="#60a5fa", lw=2, ls="--", zorder=7))
    ax.text((x0 + x1) / 2, 9.5, "ESP32 DevKitC\n부품면이 보이게 꽂고\n앞면에서 납땜", ha="center", va="center", fontsize=11, color="white", weight="bold", zorder=8)
    ax.text((x0 + x1) / 2, 0.2, "▲ USB", ha="center", va="center", fontsize=11, color="white", weight="bold", zorder=8)
    for i, n in enumerate(TFT):
        r = TFT_ROW + i
        a, b = xy("A", r), xy("B", r)
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#f8fafc", lw=5, zorder=5, solid_capstyle="round")
        ax.text(COLS + 1.3, a[1], n, ha="left", va="center", fontsize=8.5, weight="bold")
    ax.text(COLS + 1.3, 13.6, "TFT 전선(1열)과\n앞에서 넘어온 전선(2열)을\n납으로 잇기", fontsize=8, va="top", color="#b91c1c", weight="bold")
    fig.savefig(OUT / "perf57_back.png", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    front()
    back()
    for n, (p, pn, q, qn, _) in enumerate(WIRES, 1):
        print(f"| {n} | {hname(*p)} ({pn}) | {hname(*q)} | {qn} |")
