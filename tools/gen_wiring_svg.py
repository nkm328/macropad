"""빵판 배선도 SVG 생성기. 실행: python tools/gen_wiring_svg.py -> docs/images/wiring.svg"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "images" / "wiring.svg"

SIG = ["#e11d48", "#2563eb", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"]
GND, V5, V3 = "#6b7280", "#dc2626", "#ea580c"
FG, MUTED, BOX, BORDER, PIN = "#171717", "#9ca3af", "#fafafa", "#cccccc", "#9ca3af"

# DevKitC V4 38핀 실크 표기 (위: 안테나, 아래: USB)
LEFT = ["3V3", "EN", "VP", "VN", "34", "35", "32", "33", "25", "26", "27", "14", "12", "GND", "13", "D2", "D3", "CMD", "5V"]
RIGHT = ["GND", "23", "22", "TX", "RX", "21", "GND", "19", "18", "5", "17", "16", "4", "0", "2", "15", "D1", "D0", "CLK"]
GPIO = {"VP": 36, "VN": 39, "D2": 9, "D3": 10, "CMD": 11, "TX": 1, "RX": 3, "D1": 8, "D0": 7, "CLK": 6}
UNUSED = {"EN", "VP", "VN", "34", "35", "12", "D2", "D3", "CMD", "TX", "RX", "0", "2", "15", "D1", "D0", "CLK", "4"}

out = []


def el(tag, text=None, **a):
    attrs = " ".join(f'{k.rstrip("_").replace("_", "-")}="{v}"' for k, v in a.items())
    out.append(f"<{tag} {attrs}/>" if text is None else f"<{tag} {attrs}>{text}</{tag}>")


def txt(x, y, s, size=11, fill=FG, anchor="start", weight="normal", mono=True):
    fam = "monospace" if mono else "sans-serif"
    el("text", s, x=x, y=y, font_size=size, fill=fill, text_anchor=anchor, font_weight=weight, font_family=fam)


def wire(pts, c, w=2):
    el("polyline", points=" ".join(f"{x},{y}" for x, y in pts), fill="none", stroke=c, stroke_width=w, stroke_linejoin="round")


def dot(x, y, c):
    el("circle", cx=x, cy=y, r=3.5, fill=c)


def box(x, y, w, h, r=6):
    el("rect", x=x, y=y, width=w, height=h, rx=r, fill=BOX, stroke=BORDER, stroke_width=1.5)


def flag(x, y, label, c, d):
    x2 = x + d * 18
    wire([(x, y), (x2, y)], c)
    txt(x2 + d * 4, y + 4, label, fill=c, anchor="end" if d < 0 else "start", weight="bold", mono=False)


el("rect", x=0, y=0, width=960, height=600, fill="#ffffff")

# ESP32 보드
bx0, bx1 = 400, 580
py = lambda i: 70 + i * 24
box(bx0, 40, bx1 - bx0, 480, 8)
txt(490, 30, "안테나", 10, MUTED, "middle")
txt(490, 280, "ESP32", 13, anchor="middle", weight="bold", mono=False)
txt(490, 298, "WROOM-32D", 13, anchor="middle", weight="bold", mono=False)
txt(490, 540, "USB", 10, MUTED, "middle")
for i, n in enumerate(LEFT):
    dot(bx0, py(i), PIN)
    txt(bx0 + 8, py(i) + 4, n, fill=MUTED if n in UNUSED else FG, weight="normal" if n in UNUSED else "bold")
    if n in GPIO:
        txt(bx0 + 44, py(i) + 4, f"(GPIO{GPIO[n]})", 10, MUTED)
for i, n in enumerate(RIGHT):
    dot(bx1, py(i), PIN)
    txt(bx1 - 8, py(i) + 4, n, fill=MUTED if n in UNUSED else FG, anchor="end", weight="normal" if n in UNUSED else "bold")
    if n in GPIO:
        txt(bx1 - 44, py(i) + 4, f"(GPIO{GPIO[n]})", 10, MUTED, "end")
flag(bx0, py(0), "3V3", V3, -1)
flag(bx0, py(13), "GND", GND, -1)
flag(bx0, py(18), "5V", V5, -1)
flag(bx1, py(0), "GND", GND, 1)

# 키
for j, (k, i) in enumerate([("KEY1", 6), ("KEY2", 8), ("KEY3", 9), ("KEY4", 10), ("KEY5", 11), ("KEY6", 14)]):
    y, c = py(i), SIG[j]
    box(170, y - 9, 60, 18, 3)
    txt(200, y + 4, k, anchor="middle")
    wire([(230, y), (bx0, y)], c)
    dot(230, y, c)
    wire([(170, y), (130, y)], GND)
    dot(130, y, GND)
wire([(130, py(6)), (130, py(14) + 40)], GND)
txt(130, py(14) + 54, "GND", fill=GND, anchor="middle", weight="bold", mono=False)

# TFT
tx, ty = 780, 60
tpy = lambda i: ty + 20 + i * 24
box(tx, ty, 150, 210)
txt(tx + 75, ty + 100, '1.8" TFT', 13, anchor="middle", weight="bold", mono=False)
txt(tx + 75, ty + 118, "ST7735 128x160", 10, MUTED, "middle")
for i, n in enumerate(["VCC", "GND", "CS", "RESET", "A0", "SDA", "SCK", "LED"]):
    dot(tx, tpy(i), PIN)
    txt(tx + 8, tpy(i) + 4, n, weight="bold")
flag(tx, tpy(0), "5V", V5, -1)
flag(tx, tpy(1), "GND", GND, -1)
flag(tx, tpy(7), "3V3", V3, -1)

# 엔코더 KY-040
ex, ey = 780, 330
epy = lambda i: ey + 20 + i * 24
box(ex, ey, 150, 130)
txt(ex + 75, ey + 60, "KY-040", 13, anchor="middle", weight="bold", mono=False)
txt(ex + 75, ey + 78, "EC11 엔코더 모듈", 10, MUTED, "middle")
for i, n in enumerate(["GND", "+", "SW", "DT", "CLK"]):
    dot(ex, epy(i), PIN)
    txt(ex + 8, epy(i) + 4, n, weight="bold")
flag(ex, epy(0), "GND", GND, -1)
flag(ex, epy(1), "3V3", V3, -1)

# 신호선: (보드 오른쪽 핀 인덱스, 목적지 y, 세로 레인 x)
sigs = [(1, tpy(5), 620), (8, tpy(6), 640), (9, tpy(2), 660), (10, tpy(3), 680), (11, tpy(4), 700),
        (2, epy(3), 720), (5, epy(4), 740), (7, epy(2), 755)]
for j, (i, yt, lx) in enumerate(sigs):
    c, y = SIG[j], py(i)
    end = ex if yt >= ey else tx
    wire([(bx1, y), (lx, y), (lx, yt), (end, yt)], c)
    dot(bx1, y, c)
    dot(end, yt, c)

txt(20, 580, "회색 글씨 = 사용하지 않는 핀 (플래시/UART/스트래핑/입력 전용 등). 같은 라벨(5V/3V3/GND)끼리 연결.", 10, MUTED, mono=False)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600">\n'
               + "\n".join(out) + "\n</svg>\n", encoding="utf-8")
print(OUT)
