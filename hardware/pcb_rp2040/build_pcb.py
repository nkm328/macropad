"""넷리스트(macropad_rp2040.net) -> 부품 배치된 KiCad 보드(macropad_rp2040.kicad_pcb).

KiCad 9 Python으로 실행:
    "%LOCALAPPDATA%\\Programs\\KiCad\\9.0\\bin\\python.exe" build_pcb.py

좌표는 보드 왼쪽 위 모서리 기준 mm (KiCad 안에서는 ORIGIN만큼 이동). 배치안: 114 x 88mm.
배치(PLACEMENT)가 레이아웃의 기준이다. 바꿀 때는 여기만 고친다.
"""

import os
import re
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
NETLIST = HERE / "macropad_rp2040.net"
OUT = HERE / "macropad_rp2040.kicad_pcb"
FP_DIR = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "KiCad" / "9.0" / "share" / "kicad" / "footprints"
LOCAL_LIBS: dict[str, Path] = {}  # 프로젝트 전용 풋프린트 라이브러리 (필요할 때 추가: {"이름": HERE / "이름.pretty"})

BOARD_W, BOARD_H, CORNER_R = 114.0, 88.0, 3.0
ORIGIN = (100.0, 100.0)  # KiCad 좌표에서 보드 왼쪽 위

# 설계 규칙 (JLCPCB 2층 기준 여유 있게)
TRACK_W = 0.2
CLEARANCE = 0.15
VIA_D, VIA_DRILL = 0.6, 0.3
# 넷 클래스: (이름, 선폭, 넷 목록).
# +3V3/+1V1/GND는 0.4mm 간격 QFN 패드(폭 0.2mm)에 직접 닿아 기본 0.2mm 유지
# (Freerouting은 패드 근처에서 선을 가늘게 만들지 못함). GND는 양면 채움으로 전류를 흘린다.
NET_CLASSES = [
    ("Power5V", 0.5, ("VBUS", "+5V")),
]

# 키 중심 / 엔코더 축 중심
KEY_PITCH = 19.05
# TFT 모듈(약 56 x 34mm, 가로 배치)을 보드 가로 중앙에. 헤더는 화면 왼쪽 끝.
# 시제품 빵판 기준(헤더 왼쪽일 때 화면이 바로 보임): 위쪽 끝 = LED(8번), 아래쪽 끝 = VCC(1번).
# 모듈 치수는 일반적인 1.8" ST7735 모듈 기준 추정값 -> 실측 후 MOD_* 값만 고치면 된다.
MOD_W, MOD_H = 56.0, 34.0
MOD_CX, MOD_CY = 57.0, 26.0              # 모듈 기판 중심
MOD_HDR_IN = 2.0                          # 모듈 왼쪽 끝 -> 헤더 핀 중심 거리 (추정)
HDR_X = MOD_CX - MOD_W / 2 + MOD_HDR_IN   # 소켓 핀 열의 x
HDR_Y1 = MOD_CY + 3.5 * 2.54              # 소켓 1번(VCC) 핀 y = 아래쪽 끝 (8핀이 모듈 세로 중앙)
PANEL_CX, PANEL_CY, PANEL_W, PANEL_H = MOD_CX, MOD_CY, MOD_W, MOD_H
KEY_CX = (MOD_CX - KEY_PITCH, MOD_CX, MOD_CX + KEY_PITCH)
KEY_CY = (55.5, 55.5 + KEY_PITCH)
ENC_C = {"ENC1": (14.0, 26.0), "ENC2": (100.0, 26.0)}  # 모듈 좌우(29~85mm) 바깥, 노브 지름 20mm까지 여유

# 풋프린트 기준점 -> 기능 중심까지의 오프셋 (라이브러리 풋프린트 기준)
MX_CENTER = (-2.54, 5.08)   # SW_Cherry_MX_1.00u_PCB: 가운데 기둥 구멍
EC11_SHAFT = (7.5, 2.5)     # RotaryEncoder_Alps_EC11E: 축 중심


def mx_origin(cx, cy):
    return cx - MX_CENTER[0], cy - MX_CENTER[1]


def ec11_origin(cx, cy):
    return cx - EC11_SHAFT[0], cy - EC11_SHAFT[1]


# ref -> (x, y, 회전도) : 기능 블록별
PLACEMENT = {
    # --- USB 입력 / 전원 (위쪽 가장자리) ---
    "J1": (57.0, 3.6, 180),     # USB-C: 입구가 위(보드 밖)로, 앞면 0.6mm 돌출
    "R1": (60.0, 9.9, 0),       # CC1 5.1k (J1 A5 바로 옆)
    "R2": (53.8, 9.9, 0),       # CC2 5.1k (J1 B5 바로 옆)
    "F1": (48.2, 7.6, 0),       # 폴리퓨즈 VBUS -> +5V (USB-C 왼쪽)
    "U3": (57.0, 12.8, 0),      # USBLC6 ESD
    "U2": (66.5, 12.5, 0),      # AP2112K 3.3V LDO
    "C1": (66.5, 8.9, 0),       # +5V 10uF
    "C2": (69.8, 12.5, 90),     # +3V3 10uF
    "SW7": (42.0, 2.4, 180),    # BOOTSEL 사이드 버튼 (누르는 면이 위쪽 가장자리)
    "SW8": (72.0, 2.4, 180),    # RESET 사이드 버튼
    # --- RP2040 블록 ---
    "U1": (57.0, 25.0, 0),
    "R3": (57.6, 15.6, 90),     # USB D+ 27Ω
    "R4": (59.0, 15.6, 90),     # USB D- 27Ω
    "C12": (56.5, 19.0, 90),    # DVDD(50) 100nF
    "C8": (59.8, 19.0, 90),     # IOVDD(49) (USB 선 오른쪽)
    "C7": (60.6, 17.0, 0),      # USB_VDD(48)
    "C9": (61.8, 21.4, 0),      # ADC_AVDD(43)
    "C13": (61.8, 20.0, 0),     # VREG_VIN 1uF
    "C14": (61.8, 18.6, 0),     # VREG_VOUT 1uF
    "C3": (51.9, 22.4, 0),      # IOVDD(1)
    "C4": (51.9, 26.2, 0),      # IOVDD(10)
    "C5": (57.6, 31.0, 90),     # IOVDD(22)
    "C11": (59.1, 31.0, 90),    # DVDD(23)
    "R7": (60.6, 31.0, 90),     # RUN 풀업 10k
    "C6": (62.2, 26.0, 0),      # IOVDD(33)
    "C10": (62.6, 23.2, 0),     # IOVDD(42)
    # 크리스탈
    "Y1": (53.0, 33.6, 0),
    "R5": (56.1, 31.0, 90),     # XOUT 1k
    "C15": (49.6, 32.7, 0),     # XIN 15pF
    "C16": (49.6, 34.5, 0),     # XOUT 15pF
    # 플래시
    "U4": (49.0, 16.6, 0),
    "C17": (49.0, 12.4, 0),
    "R6": (45.0, 12.4, 0),      # BOOTSEL 1k
    # --- TFT 모듈 소켓 (1x8 2.54mm, 180도: 1번 VCC가 아래, 8번 LED가 위) ---
    "J2": (HDR_X, HDR_Y1, 180),
    "C22": (HDR_X + 3.2, HDR_Y1 - 1.0, 90),   # 모듈 5V 1uF (소켓 1·2번 핀 옆)
    # --- 백라이트 제어 (소켓 8번 LED 핀 옆, 모듈 아래) ---
    "Q1": (HDR_X + 4.5, HDR_Y1 - 7 * 2.54 - 1.5, 0),   # AO3401A SOT-23
    "R12": (HDR_X + 4.5, HDR_Y1 - 7 * 2.54 + 2.0, 0),  # 게이트 풀업 10k
    # --- SWD 디버그 패드 (패널 아래, 케이스를 열면 접근) ---
    "TP1": (61.5, 36.0, 0), "TP2": (64.5, 36.0, 0), "TP3": (67.5, 36.0, 0),
    # --- 엔코더 + 풀업/디바운스 ---
    "ENC1": (*ec11_origin(*ENC_C["ENC1"]), 0),
    "R8": (25.6, 22.5, 90), "R9": (27.1, 22.5, 90),     # 소켓(x 약 29~32) 왼쪽
    "C18": (25.6, 26.0, 90), "C19": (27.1, 26.0, 90),
    "ENC2": (*ec11_origin(*ENC_C["ENC2"]), 0),
    "R10": (84.0, 36.6, 90), "R11": (85.5, 36.6, 90),   # FPC 구역 밖 (아래)
    "C20": (84.0, 39.6, 90), "C21": (85.5, 39.6, 90),
    # --- 키 3x2 ---
    **{f"SW{i + 1}": (*mx_origin(KEY_CX[i % 3], KEY_CY[i // 3]), 0) for i in range(6)},
    # --- 고정 구멍 M3 (케이스 열압입 인서트용, 보스 지름 약 8mm 여유) ---
    "H1": (4.0, 4.0, 0), "H2": (BOARD_W - 4.0, 4.0, 0),
    "H3": (4.0, BOARD_H - 4.0, 0), "H4": (BOARD_W - 4.0, BOARD_H - 4.0, 0),
    "H5": (4.0, 60.0, 0), "H6": (BOARD_W - 4.0, 60.0, 0),   # 키 영역 좌우 가운데 (키를 눌러도 덜 휘게)
}


# ---------------- 넷리스트 파싱 ----------------
def parse_netlist(path: Path):
    t = path.read_text(encoding="utf-8")
    comp_sec = t[t.find("(components"):t.find("(libparts") if "(libparts" in t else t.find("(nets")]
    comps = {}
    for blk in re.split(r"\(comp\s", comp_sec)[1:]:
        ref = re.search(r'\(ref "([^"]+)"', blk).group(1)
        val = re.search(r'\(value "([^"]*)"', blk)
        fp = re.search(r'\(footprint "([^"]*)"', blk)
        comps[ref] = (val.group(1) if val else "", fp.group(1) if fp else "")
    nets = {}
    for blk in re.split(r"\(net\s", t[t.find("(nets"):])[1:]:
        name = re.search(r'\(name "([^"]+)"', blk).group(1)
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', blk):
            nets.setdefault(ref, {})[pin] = name
    return comps, nets


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(ORIGIN[0] + x), mm(ORIGIN[1] + y))


def add_outline(board):
    """둥근 모서리 사각형 외곽 (Edge.Cuts)."""
    w, h, r = BOARD_W, BOARD_H, CORNER_R
    segs = [((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))]
    for a, b in segs:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(*a))
        s.SetEnd(pt(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)
    import math

    for cx, cy, a0 in ((r, r, 180), (w - r, r, 270), (w - r, h - r, 0), (r, h - r, 90)):
        pts = [(cx + r * math.cos(math.radians(a0 + d)), cy + r * math.sin(math.radians(a0 + d))) for d in (0, 45, 90)]
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetArcGeometry(pt(*pts[0]), pt(*pts[1]), pt(*pts[2]))
        a.SetLayer(pcbnew.Edge_Cuts)
        a.SetWidth(mm(0.1))
        board.Add(a)


def add_panel_outline(board):
    """참고용 TFT 모듈 외곽 (User.Drawings). 모듈은 소켓에 꽂혀 약 11mm 위에 뜬다."""
    x0, y0 = PANEL_CX - PANEL_W / 2, PANEL_CY - PANEL_H / 2
    r = pcbnew.PCB_SHAPE(board)
    r.SetShape(pcbnew.SHAPE_T_RECT)
    r.SetStart(pt(x0, y0))
    r.SetEnd(pt(x0 + PANEL_W, y0 + PANEL_H))
    r.SetLayer(pcbnew.Dwgs_User)
    r.SetWidth(mm(0.15))
    board.Add(r)
    t = pcbnew.PCB_TEXT(board)
    t.SetText("TFT module 56x34 (socket J2, approx.)")
    t.SetPosition(pt(PANEL_CX, y0 + 2.0))
    t.SetLayer(pcbnew.Dwgs_User)
    t.SetTextSize(pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
    board.Add(t)


def setup_rules(board):
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(mm(TRACK_W))
    nc.SetClearance(mm(CLEARANCE))
    nc.SetViaDiameter(mm(VIA_D))
    nc.SetViaDrill(mm(VIA_DRILL))
    ds.m_MinClearance = mm(CLEARANCE)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_ViasMinSize = mm(VIA_D)
    ds.m_MinThroughDrill = mm(VIA_DRILL)
    ds.SetBoardThickness(mm(1.6))
    ns = ds.m_NetSettings
    for name, width, nets in NET_CLASSES:
        nc = pcbnew.NETCLASS(name)
        nc.SetTrackWidth(mm(width))
        nc.SetClearance(mm(CLEARANCE))
        nc.SetViaDiameter(mm(VIA_D))
        nc.SetViaDrill(mm(VIA_DRILL))
        ns.SetNetclass(name, nc)
        for n in nets:
            ns.SetNetclassPatternAssignment(n, name)


def main() -> None:
    comps, pin_nets = parse_netlist(NETLIST)
    board = pcbnew.CreateEmptyBoard()
    setup_rules(board)
    add_outline(board)

    netinfo = {}
    for ref in sorted(pin_nets):
        for name in pin_nets[ref].values():
            if name not in netinfo:
                ni = pcbnew.NETINFO_ITEM(board, name)
                board.Add(ni)
                netinfo[name] = ni

    ns = board.GetDesignSettings().m_NetSettings
    for name, ni in netinfo.items():
        ni.SetNetClass(ns.GetEffectiveNetClass(name))

    missing = [r for r in comps if r not in PLACEMENT]
    if missing:
        raise SystemExit(f"PLACEMENT에 없는 부품: {missing}")

    for ref, (value, fpid) in sorted(comps.items()):
        lib, name = fpid.split(":")
        fp = pcbnew.FootprintLoad(str(LOCAL_LIBS.get(lib, FP_DIR / f"{lib}.pretty")), name)
        if fp is None:
            raise SystemExit(f"풋프린트 없음: {fpid}")
        fp.SetReference(ref)
        fp.SetValue(value)
        if (ref[0] in "CRH" and ref[1:].isdigit()) or ref in ("U1", "U4"):
            fp.Reference().SetLayer(pcbnew.F_Fab)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        x, y, rot = PLACEMENT[ref]
        board.Add(fp)
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            n = pin_nets.get(ref, {}).get(pad.GetNumber())
            if n:
                pad.SetNet(netinfo[n])

    add_panel_outline(board)
    board.BuildConnectivity()
    pcbnew.SaveBoard(str(OUT), board)
    print(f"saved {OUT.name}: {len(comps)} footprints, {len(netinfo)} nets")


if __name__ == "__main__":
    main()
