"""만능기판(114x88mm) 배치도/배선도 생성. 실행: python tools/gen_perfboard.py
-> docs/images/perfboard_front.png (앞면 배치), docs/images/perfboard_back.png (뒷면 배선)

핀은 docs/hardware.md(빵판)와 같다. 부품 위치는 PCB(hardware/pcb_rp2040) 배치를 따른다.
좌표: 앞면 기준 왼쪽 위 = (0,0), x 오른쪽, y 아래(사용자 쪽), mm.
뒷면 그림은 기판을 뒤집어 본 모습이라 좌우가 바뀐다 (x_back = 114 - x).
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "images"
font_manager.fontManager.addfont("C:/Windows/Fonts/malgun.ttf")
font_manager.fontManager.addfont("C:/Windows/Fonts/malgunbd.ttf")
plt.rcParams["font.family"] = "Malgun Gothic"

W, H = 114.0, 88.0
P = 2.54

# ---- 부품 위치 (앞면 좌표) ----
HOLES = [(4, 4), (110, 4), (4, 84), (110, 84), (4, 60), (110, 60)]
KEYS = [(38.0, 55.5), (57.0, 55.5), (76.0, 55.5), (38.0, 74.55), (57.0, 74.55), (76.0, 74.55)]
KEY_GPIO = [32, 25, 26, 27, 14, 13]
TFT_X, TFT_Y1 = 31.0, 17.11                     # 소켓 핀 열 (위 = 8번 LED ... 아래 = 1번 VCC)
TFT_PINS = ["LED", "SCK", "SDA", "A0", "RESET", "CS", "GND", "VCC"]  # 위 -> 아래
TFT_NET = {"LED": "3V3", "SCK": "18", "SDA": "23", "A0": "16", "RESET": "17", "CS": "5", "GND": "GND", "VCC": "5V"}
# KY-040: 엔코더 축 중심, 헤더(5핀)는 축 아래쪽에 가로로. 순서는 모듈 실크 기준 (왼쪽부터)
ENC = {"left": (14.0, 26.0), "right": (100.0, 26.0)}
ENC_PINS = ["CLK", "DT", "SW", "+", "GND"]
ENC_NET = {"left": {"CLK": "21", "DT": "22", "SW": "19", "+": "3V3", "GND": "GND"},
           "right": {"CLK": "34", "DT": "35", "SW": "33", "+": "3V3", "GND": "GND"}}
ENC_HDR_DY = 15.5          # 축 중심 -> 헤더 핀 열 (추정, 모듈 실측 후 수정)

# ESP32 DevKitC 38핀 (뒷면에 장착, 부품면이 바깥). 뒷면 그림 좌표로 정의
ESP_ROW_GAP = 25.4         # 두 핀 열 간격 (추정: 클론마다 22.86~25.4, 실측 필요)
ESP_X_USB_END = 1.0        # 뒷면 그림에서 USB 쪽 끝 x (기판 가장자리 = 앞면 오른쪽 옆면)
ESP_LEN, ESP_WID = 55.0, 28.0
ESP_FIRST_PIN = 4.5        # USB 쪽 끝 -> 첫 핀 (추정)
ESP_Y_TOP = 12.0
LEFT = ["3V3", "EN", "VP", "VN", "34", "35", "32", "33", "25", "26", "27", "14", "12", "GND", "13", "D2", "D3", "CMD", "5V"]
RIGHT = ["GND", "23", "22", "TX", "RX", "21", "GND", "19", "18", "5", "17", "16", "4", "0", "2", "15", "D1", "D0", "CLK"]

COL = {"3V3": "#ea580c", "5V": "#dc2626", "GND": "#4b5563"}
SIG_COLORS = ["#2563eb", "#16a34a", "#7c3aed", "#0891b2", "#db2777", "#65a30d", "#d97706",
              "#0d9488", "#9333ea", "#e11d48", "#1d4ed8", "#15803d", "#b45309", "#6d28d9"]


def mx_pins(cx, cy):
    """MX 스위치 핀 (앞면 좌표): 1번(신호) / 2번(GND)."""
    return (cx + 2.54, cy - 5.08), (cx - 3.81, cy - 2.54)


def tft_pin(i):  # i: 위에서부터 0..7
    return TFT_X, TFT_Y1 + i * P


def enc_pins(side):
    cx, cy = ENC[side]
    y = cy + ENC_HDR_DY
    return {n: (cx - 2 * P + k * P, y) for k, n in enumerate(ENC_PINS)}


def esp_pins_back():
    """{(row, name): (x_back, y)} 뒷면 그림 좌표. 위 열 = LEFT, 아래 열 = RIGHT, USB 쪽(왼쪽)이 목록 끝."""
    out = {}
    x_last = ESP_X_USB_END + ESP_FIRST_PIN
    for i, n in enumerate(LEFT):
        out[("L", i, n)] = (x_last + (18 - i) * P, ESP_Y_TOP)
    for i, n in enumerate(RIGHT):
        out[("R", i, n)] = (x_last + (18 - i) * P, ESP_Y_TOP + ESP_ROW_GAP)
    return out


def esp_pin(name, prefer="L"):
    pins = esp_pins_back()
    cands = [(k, v) for k, v in pins.items() if k[2] == name]
    cands.sort(key=lambda kv: kv[0][0] != prefer)
    return cands[0][1]


def mirror(p):
    return W - p[0], p[1]


# ---------------- 그리기 공통 ----------------
def board(ax, title, subtitle):
    ax.set_xlim(-14, W + 14)
    ax.set_ylim(H + 16, -18)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 0), W, H, boxstyle="round,pad=0,rounding_size=3",
                                fc="#d9b98a", ec="#7a5a2e", lw=1.6))
    gx = 1.27
    while gx < W:
        gy = 1.27
        while gy < H:
            ax.add_patch(Circle((gx, gy), 0.32, fc="#b8955f", ec="none"))
            gy += P
        gx += P
    ax.text(W / 2, -11, title, ha="center", fontsize=15, weight="bold")
    ax.text(W / 2, -5.5, subtitle, ha="center", fontsize=9, color="#555")


def hole(ax, x, y):
    ax.add_patch(Circle((x, y), 1.6, fc="white", ec="#555", lw=0.8))


def pad(ax, x, y, c="#c0c0c0", r=0.75):
    ax.add_patch(Circle((x, y), r, fc=c, ec="#333", lw=0.5, zorder=5))


def label(ax, x, y, s, size=6.5, c="#111", **kw):
    ax.text(x, y, s, fontsize=size, color=c, zorder=7, **kw)


# ---------------- 앞면 배치 ----------------
def front():
    fig, ax = plt.subplots(figsize=(11, 9.2), dpi=130)
    board(ax, "앞면 배치 (부품을 꽂는 면, 위에서 본 모습)",
          "114 × 88mm · 위쪽 = 뒤(USB 방향은 오른쪽 옆면) · 점선 = 뒷면에 붙는 ESP32 위치")
    for x, y in HOLES:
        hole(ax, x, y)
    # ESP32 (뒷면) 점선
    ex0 = W - (ESP_X_USB_END + ESP_LEN)
    ax.add_patch(Rectangle((ex0, ESP_Y_TOP - 1.5), ESP_LEN, ESP_WID, fill=False, ls="--", ec="#2563eb", lw=1.2))
    label(ax, ex0 + 2, ESP_Y_TOP + ESP_WID - 3, "ESP32 DevKitC (뒷면, 부품면이 바깥)", 7, "#2563eb")
    label(ax, W - 1, ESP_Y_TOP + ESP_ROW_GAP / 2, "USB →\n옆면", 7, "#2563eb", ha="right", va="center")
    # TFT 모듈 + 소켓
    ax.add_patch(Rectangle((29, 9), 56, 34, fc="#b3261e", ec="#5a120e", lw=1, alpha=0.25, zorder=3))
    label(ax, 57, 26, "1.8\" TFT 모듈 (소켓에 꽂음, 약 56×34)", 8, "#5a120e", ha="center", va="center")
    for i, n in enumerate(TFT_PINS):
        x, y = tft_pin(i)
        pad(ax, x, y, "#facc15")
        label(ax, x - 1.6, y + 0.6, n, 6, ha="right")
    ax.add_patch(Rectangle((TFT_X - 1.3, TFT_Y1 - 1.3), 2.6, 7 * P + 2.6, fill=False, ec="#111", lw=1, zorder=6))
    label(ax, TFT_X + 1.8, TFT_Y1 + 7 * P + 2.4, "1×8 암 헤더 소켓\n(위 LED · 아래 VCC)", 6.5, va="top")
    # 엔코더 모듈
    for side, (cx, cy) in ENC.items():
        ax.add_patch(Rectangle((cx - 9.5, cy - 13), 19, 30.5, fc="#1d4ed8", ec="#1e3a8a", alpha=0.18, zorder=3))
        ax.add_patch(Circle((cx, cy), 6, fc="#cbd5e1", ec="#334155", lw=1, zorder=4))
        ax.add_patch(Circle((cx, cy), 3, fc="#94a3b8", ec="#334155", lw=0.8, zorder=4))
        name = "왼쪽 엔코더 (매크로)" if side == "left" else "오른쪽 엔코더 (프로필)"
        label(ax, cx, cy - 14.5, name, 7, ha="center", weight="bold")
        for n, (x, y) in enc_pins(side).items():
            pad(ax, x, y, "#facc15")
            label(ax, x, y + 2.6, n, 5.5, ha="center", va="top")
    # 키
    for k, (cx, cy) in enumerate(KEYS):
        ax.add_patch(Rectangle((cx - 7, cy - 7), 14, 14, fill=False, ec="#111", lw=1, zorder=4))
        ax.add_patch(Circle((cx, cy), 2.0, fc="white", ec="#111", lw=0.8, zorder=5))
        p1, p2 = mx_pins(cx, cy)
        pad(ax, *p1, "#facc15")
        pad(ax, *p2, "#9ca3af")
        label(ax, cx, cy + 5.6, f"KEY{k + 1}", 7.5, ha="center", weight="bold")
    label(ax, 57, H + 4.5, "키 스위치 핀은 2.54mm 격자와 맞지 않음 → 가운데 4mm 구멍과 다리 구멍을 드릴로 넓히거나, "
          "케이스 상판에 끼우고 다리에 전선을 직접 납땜", 7.5, "#7c2d12", ha="center")
    label(ax, 57, H + 9, "노란 점 = 신호 핀 · 회색 점 = GND 핀 · 흰 원 = 케이스 고정 구멍(3.2mm, 6곳)",
          7.5, "#444", ha="center")
    fig.savefig(OUT / "perfboard_front.png", bbox_inches="tight")
    plt.close(fig)


# ---------------- 뒷면 배선 ----------------
def back():
    fig, ax = plt.subplots(figsize=(11, 9.6), dpi=130)
    board(ax, "뒷면 배선 (납땜하는 면, 기판을 뒤집어 본 모습)",
          "좌우가 앞면과 반대 · ESP32는 이 면에 붙임 (암 헤더 소켓에 꽂으면 그 아래 배선을 먼저 하고 나중에 꽂기)")
    for x, y in HOLES:
        hole(ax, *mirror((x, y)))

    # 대상 핀 위치 (뒷면 좌표)
    tft_b = {n: mirror(tft_pin(i)) for i, n in enumerate(TFT_PINS)}
    enc_b = {sd: {n: mirror(p) for n, p in enc_pins(sd).items()} for sd in ENC}
    keys_b = [tuple(mirror(q) for q in mx_pins(cx, cy)) for cx, cy in KEYS]

    # 신호 목적지 표 (ESP 핀 이름 -> 대상 설명, 대상 좌표)
    dest = {}
    for n, net in TFT_NET.items():
        if net not in ("3V3", "GND", "5V"):
            dest[net] = (f"TFT {n}", tft_b[n])
    for sd, nets in ENC_NET.items():
        nm = "왼쪽" if sd == "left" else "오른쪽"
        for n, net in nets.items():
            if net not in ("3V3", "GND"):
                dest[net] = (f"{nm} {n}", enc_b[sd][n])
    for k, gp in enumerate(KEY_GPIO):
        dest[str(gp)] = (f"KEY{k + 1}", keys_b[k][0])

    # ESP32
    ax.add_patch(FancyBboxPatch((ESP_X_USB_END, ESP_Y_TOP - 1.5), ESP_LEN, ESP_WID,
                                boxstyle="round,pad=0,rounding_size=1.2", fc="#1f2937", ec="#111",
                                alpha=0.12, lw=1.2, zorder=2))
    label(ax, ESP_X_USB_END + ESP_LEN / 2, ESP_Y_TOP + ESP_ROW_GAP / 2, "ESP32 DevKitC\n(부품면이 보이게)",
          8, "#111", ha="center", va="center", weight="bold")
    label(ax, ESP_X_USB_END - 0.8, ESP_Y_TOP + ESP_ROW_GAP / 2, "USB\n(옆면)", 6.5, "#2563eb",
          ha="right", va="center")
    label(ax, ESP_X_USB_END + ESP_LEN + 0.6, ESP_Y_TOP + ESP_ROW_GAP / 2, "안테나", 6.5, "#666", va="center")
    for (row, i, n), (x, y) in esp_pins_back().items():
        power = n in ("3V3", "5V") or (n == "GND" and ((row, i) in (("R", 0), ("L", 13))))
        on = n in dest or power
        pad(ax, x, y, COL.get(n, "#facc15") if on else "#d1d5db", 0.7)
        inside = 1.3 if row == "L" else -1.3   # 핀 이름은 보드 안쪽
        label(ax, x, y + inside, n, 5.0, "#111" if on else "#9ca3af", ha="center",
              va="top" if row == "L" else "bottom", rotation=90)
        if n in dest:                           # 목적지 이름표는 보드 바깥쪽
            out = -1.3 if row == "L" else 1.3
            label(ax, x, y + out, "→ " + dest[n][0], 5.6, "#1d4ed8", ha="center",
                  va="bottom" if row == "L" else "top", rotation=90, weight="bold")

    # 대상 핀 + 이름표
    for n, p in tft_b.items():
        net = TFT_NET[n]
        pad(ax, *p, COL.get(net, "#facc15"))
        tag = ("" if net in COL else f"{net} →  ") + f"TFT {n}"
        label(ax, p[0] - 1.3, p[1] + 0.6, tag, 6.0, "#111", ha="right")  # 이름표는 왼쪽(빈 곳)
    for sd, pins in enc_b.items():
        for n, p in pins.items():
            net = ENC_NET[sd][n]
            pad(ax, *p, COL.get(net, "#facc15"))
            label(ax, p[0], p[1] + 1.3, n if net in COL else f"{n} ← {net}", 5.3, "#111", ha="center", va="top",
                  rotation=90)
        cx = sum(q[0] for q in pins.values()) / 5
        label(ax, cx, list(pins.values())[0][1] - 1.6, "왼쪽 엔코더(매크로)" if sd == "left" else "오른쪽 엔코더(프로필)",
              6.5, ha="center", va="bottom", weight="bold")
    for k, ((p1, p2), (cx, cy)) in enumerate(zip(keys_b, KEYS)):
        pad(ax, *p1, "#facc15")
        pad(ax, *p2, COL["GND"])
        c = mirror((cx, cy))
        ax.add_patch(Rectangle((c[0] - 7, c[1] - 7), 14, 14, fill=False, ec="#bbb", lw=0.8, ls=":", zorder=1))
        label(ax, p1[0] + 1.2, p1[1] + 0.5, f"← {KEY_GPIO[k]}", 6.0, "#1d4ed8", weight="bold")
        label(ax, c[0], c[1] + 5.5, f"KEY{k + 1}", 7, "#555", ha="center")

    def line(pts, c, lw=2.2):
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=c, lw=lw, zorder=3, solid_joinstyle="round",
                solid_capstyle="round")

    # 5V: ESP 5V -> 위쪽으로 돌아 TFT VCC
    v5 = esp_pin("5V")
    tv = tft_b["VCC"]
    line([v5, (v5[0], 6.0), (tv[0] + 3, 6.0), (tv[0] + 3, tv[1]), tv], COL["5V"])
    label(ax, 40, 5.4, "5V → TFT VCC", 6.5, COL["5V"], ha="center", va="bottom", weight="bold")
    # 3V3: ESP 3V3 -> 위쪽 -> 오른쪽 세로선 -> TFT LED, 아래로 3V3 버스 -> 엔코더 +
    v3 = esp_pin("3V3")
    xr = tft_b["LED"][0] + 5.5
    bus3 = 46.0
    line([v3, (v3[0], 8.0), (xr, 8.0), (xr, bus3)], COL["3V3"])
    line([tft_b["LED"], (xr, tft_b["LED"][1])], COL["3V3"], 1.8)
    xl = min(enc_b["right"]["+"][0], enc_b["left"]["+"][0])
    line([(xl, bus3), (xr, bus3)], COL["3V3"])
    for sd in ENC:
        q = enc_b[sd]["+"]
        line([q, (q[0], bus3)], COL["3V3"], 1.8)
    label(ax, xr + 0.8, 26, "3V3", 6.5, COL["3V3"], weight="bold", rotation=90, va="center")
    # GND: ESP GND(아래 열) -> GND 버스(키 위) -> 엔코더 GND, TFT GND, 키 GND 2줄
    g = esp_pin("GND", "R")
    busg = 48.5
    tg = tft_b["GND"]
    xg = tg[0] + 8
    line([g, (g[0], busg)], COL["GND"])
    line([tg, (xg, tg[1]), (xg, busg)], COL["GND"], 1.8)
    xs = [enc_b[sd]["GND"][0] for sd in ENC] + [g[0], xg]
    line([(min(xs), busg), (max(xs), busg)], COL["GND"], 2.6)
    for sd in ENC:
        q = enc_b[sd]["GND"]
        line([q, (q[0], busg)], COL["GND"], 1.8)
    rails = []
    for r in (0, 3):
        ys = [keys_b[r + j][1][1] for j in range(3)]
        yy = ys[0] + 3.2
        x0 = min(keys_b[r + j][1][0] for j in range(3))
        x1 = max(keys_b[r + j][1][0] for j in range(3))
        line([(x0, yy), (x1, yy)], COL["GND"], 2.2)
        for j in range(3):
            q = keys_b[r + j][1]
            line([q, (q[0], yy)], COL["GND"], 1.8)
        rails.append((x0, yy))
    xk = rails[0][0] - 3
    line([(xk, busg), (xk, rails[1][1]), (rails[1][0], rails[1][1])], COL["GND"], 2.2)
    line([(xk, rails[0][1]), (rails[0][0], rails[0][1])], COL["GND"], 2.2)
    label(ax, min(xs) - 1, busg + 0.3, "GND", 6.5, COL["GND"], ha="right", weight="bold")

    label(ax, 57, H + 4.5, "파란 이름표 = 그 핀끼리 전선 1가닥으로 연결 (예: ESP32 '32' → KEY1) · "
          "주황 = 3V3 · 빨강 = 5V · 회색 = GND · 회색 점 = 쓰지 않는 핀", 7.3, "#444", ha="center")
    label(ax, 57, H + 9, "엔코더 + 는 반드시 3V3 (5V 금지) · TFT 모듈 뒷면 J1 점퍼는 열어 둠 (VCC 5V)",
          7.5, "#b91c1c", ha="center", weight="bold")
    fig.savefig(OUT / "perfboard_back.png", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    front()
    back()
    print("saved:", OUT / "perfboard_front.png", OUT / "perfboard_back.png")
