"""제작 파일 내보내기 (JLCPCB 2층 + 조립 서비스 양식).

KiCad 9 Python으로 실행 (route.py 다음):
    "%LOCALAPPDATA%\\Programs\\KiCad\\9.0\\bin\\python.exe" export.py

1. 넷리스트의 부품 값을 배선된 보드에 반영 (위치·배선은 그대로)
2. DRC (미연결/오류가 있으면 중단)
3. production/ 에 거버 + 드릴 (zip), BOM, CPL(부품 위치) 생성
"""

import csv
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
BOARD = HERE / "macropad_rp2040.kicad_pcb"
NETLIST = HERE / "macropad_rp2040.net"
OUT = HERE / "production"
GERBER_DIR = OUT / "gerber"
CLI = Path(sys.executable).with_name("kicad-cli.exe")

# (값, 풋프린트 이름) -> (LCSC 번호, 제조사 품번). JLCPCB 부품 검색으로 확인 (2026-12-02)
LCSC = {
    ("10uF", "C_0603_1608Metric"): ("C19702", "CL10A106KP8NNNC"),
    ("100nF", "C_0402_1005Metric"): ("C1525", "CL05B104KO5NNNC"),
    ("1uF", "C_0402_1005Metric"): ("C52923", "CL05A105KA5NQNC"),
    ("33pF", "C_0402_1005Metric"): ("C1562", "0402CG330J500NT"),
    ("10nF", "C_0402_1005Metric"): ("C15195", "CL05B103KB5NNNC"),
    ("5.1k", "R_0402_1005Metric"): ("C25905", "0402WGF5101TCE"),
    ("27", "R_0402_1005Metric"): ("C25100", "0402WGF270JTCE"),
    ("1k", "R_0402_1005Metric"): ("C11702", "0402WGF1001TCE"),
    ("10k", "R_0402_1005Metric"): ("C25744", "0402WGF1002TCE"),
    ("500mA", "Fuse_1206_3216Metric"): ("C20799", "SMD1206P050TF"),
    ("RP2040", "QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm"): ("C2040", "RP2040"),
    ("AP2112K-3.3", "SOT-23-5"): ("C51118", "AP2112K-3.3TRG1"),
    ("USBLC6-2SC6", "SOT-23-6"): ("C7519", "USBLC6-2SC6"),
    ("W25Q64JVSSIQ", "SOIC-8_5.3x5.3mm_P1.27mm"): ("C179171", "W25Q64JVSSIQ"),
    ("12MHz", "Crystal_SMD_3225-4Pin_3.2x2.5mm"): ("C9002", "X322512MSB4SI"),
    ("USB-C", "USB_C_Receptacle_HRO_TYPE-C-31-M-12"): ("C165948", "TYPE-C-31-M-12"),
    ("AO3401A", "SOT-23"): ("C15127", "AO3401A"),
    ("BOOTSEL", "SW_SPST_EVQP7A"): ("C79167", "EVQP7A01P"),
    ("RESET", "SW_SPST_EVQP7A"): ("C79167", "EVQP7A01P"),
}

# 업체 조립에서 빼고 직접 납땜하는 부품 (스루홀), 부품이 아닌 것
HAND_SOLDER = {"SW1", "SW2", "SW3", "SW4", "SW5", "SW6", "ENC1", "ENC2", "J2"}
NOT_PARTS_PREFIX = ("H", "TP")


def run(args):
    r = subprocess.run([str(CLI), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"kicad-cli 실패: {' '.join(args)}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def netlist_values():
    t = NETLIST.read_text(encoding="utf-8")
    sec = t[t.find("(components"):t.find("(nets")]
    vals = {}
    for blk in re.split(r"\(comp\s", sec)[1:]:
        ref = re.search(r'\(ref "([^"]+)"', blk).group(1)
        vals[ref] = re.search(r'\(value "([^"]*)"', blk).group(1)
    return vals


def sync_values():
    board = pcbnew.LoadBoard(str(BOARD))
    vals = netlist_values()
    changed = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref in vals and fp.GetValue() != vals[ref]:
            changed.append(f"{ref}: {fp.GetValue()} -> {vals[ref]}")
            fp.SetValue(vals[ref])
    if changed:
        pcbnew.SaveBoard(str(BOARD), board)
    print("값 반영:", ", ".join(changed) or "변경 없음")
    return board


def check_drc():
    import json

    rpt = HERE / "build" / "drc_export.json"
    rpt.parent.mkdir(exist_ok=True)
    run(["pcb", "drc", "--format", "json", "--severity-all", "-o", str(rpt), str(BOARD)])
    d = json.loads(rpt.read_text(encoding="utf-8"))
    errors = [v for v in d["violations"] if v["severity"] == "error"]
    unconnected = d["unconnected_items"]
    print(f"DRC: 오류 {len(errors)}, 미연결 {len(unconnected)}, 경고 {len(d['violations']) - len(errors)}")
    if errors or unconnected:
        sys.exit("DRC 문제가 있어 내보내기를 중단합니다")


def export_gerbers():
    GERBER_DIR.mkdir(parents=True, exist_ok=True)
    for f in GERBER_DIR.iterdir():
        f.unlink()
    layers = "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
    # JLCPCB 권장: Protel 확장자, X2 끔, 실크에서 마스크 영역 빼기
    run(["pcb", "export", "gerbers", "-o", str(GERBER_DIR) + "/", "--layers", layers,
         "--no-x2", "--subtract-soldermask", str(BOARD)])
    run(["pcb", "export", "drill", "-o", str(GERBER_DIR) + "/", "--format", "excellon",
         "--excellon-units", "mm", "--excellon-zeros-format", "decimal", "--excellon-separate-th",
         "--drill-origin", "absolute", str(BOARD)])
    zpath = OUT / "macropad_rp2040_gerber.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(GERBER_DIR.iterdir()):
            z.write(f, f.name)
    print(f"거버: {zpath.name} ({len(list(GERBER_DIR.iterdir()))}개 파일)")


def export_bom_cpl(board):
    groups = defaultdict(list)
    hand, missing = [], []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref.startswith(NOT_PARTS_PREFIX) and ref[len(ref.rstrip("0123456789")):].isdigit() and \
                ref.rstrip("0123456789") in NOT_PARTS_PREFIX:
            continue
        key = (fp.GetValue(), fp.GetFPID().GetLibItemName().wx_str())
        if ref in HAND_SOLDER:
            hand.append((ref, *key))
            continue
        if key not in LCSC:
            missing.append((ref, *key))
            continue
        groups[key].append(ref)

    def ref_key(r):
        m = re.match(r"([A-Z]+)(\d+)", r)
        return (m.group(1), int(m.group(2))) if m else (r, 0)

    with (OUT / "macropad_rp2040_bom.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Quantity"])
        for (val, fpn), refs in sorted(groups.items(), key=lambda kv: ref_key(sorted(kv[1], key=ref_key)[0])):
            lcsc, mpn = LCSC[(val, fpn)]
            w.writerow([val, ",".join(sorted(refs, key=ref_key)), fpn, lcsc, mpn, len(refs)])

    with (OUT / "macropad_rp2040_hand_solder.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Comment", "Footprint", "Note"])
        for ref, val, fpn in sorted(hand, key=lambda x: ref_key(x[0])):
            note = ("체리 MX2A 저소음 적축 (스루홀)" if ref.startswith("SW") else
                    "1x8 2.54mm 암 헤더 소켓 (1.8\" ST7735 TFT 모듈을 꽂음, 헤더 왼쪽일 때 위 LED, 아래 VCC)"
                    if ref == "J2" else "EC11 엔코더 6mm D축 (스루홀)")
            w.writerow([ref, val, fpn, note])

    # CPL: JLCPCB 양식 (Designator, Mid X, Mid Y, Layer, Rotation). Y는 위쪽이 + (KiCad와 반대)
    ox, oy = board.GetDesignSettings().GetAuxOrigin()
    assembled = {r for refs in groups.values() for r in refs}
    with (OUT / "macropad_rp2040_cpl.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for fp in sorted(board.GetFootprints(), key=lambda x: ref_key(x.GetReference())):
            ref = fp.GetReference()
            if ref not in assembled:
                continue
            pos = fp.GetPosition()
            x = pcbnew.ToMM(pos.x - ox)
            y = -pcbnew.ToMM(pos.y - oy)
            layer = "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom"
            w.writerow([ref, f"{x:.3f}mm", f"{y:.3f}mm", layer, f"{fp.GetOrientationDegrees() % 360:.0f}"])

    n_parts = sum(len(v) for v in groups.values())
    print(f"BOM: {len(groups)}종 {n_parts}개 (업체 조립), 직접 납땜 {len(hand)}개")
    if missing:
        sys.exit(f"LCSC 번호가 없는 부품: {missing}")


def main():
    OUT.mkdir(exist_ok=True)
    board = sync_values()
    check_drc()
    export_gerbers()
    board = pcbnew.LoadBoard(str(BOARD))
    export_bom_cpl(board)
    print("출력:", OUT)


if __name__ == "__main__":
    main()
