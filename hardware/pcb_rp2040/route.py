"""배치된 보드를 Freerouting으로 자동 배선하고 GND를 채운다.

KiCad 9 Python으로 실행 (build_pcb.py 다음):
    "%LOCALAPPDATA%\\Programs\\KiCad\\9.0\\bin\\python.exe" route.py

순서: DSN 내보내기 -> Freerouting(Java, 헤드리스) -> SES 가져오기 -> 양면 GND 채움 -> 저장
Freerouting jar: %LOCALAPPDATA%\\freerouting\\freerouting-1.9.0.jar (저장소에 포함하지 않음)
"""

import os
import subprocess
import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
BOARD = HERE / "macropad_rp2040.kicad_pcb"
DSN = HERE / "build" / "macropad_rp2040.dsn"
SES = HERE / "build" / "macropad_rp2040.ses"
JAR = Path(os.environ["LOCALAPPDATA"]) / "freerouting" / "freerouting-1.9.0.jar"
PASSES = int(os.environ.get("FR_PASSES", "250"))  # 250에서 미연결 0 확인 (2026-12-02)

GND_CLEARANCE = 0.25   # 채움과 다른 넷 사이 간격
ZONE_MIN_W = 0.25


def add_gnd_zone(board, layer):
    gnd = board.FindNet("GND")
    bb = board.GetBoardEdgesBoundingBox()
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(gnd)
    z.SetLocalClearance(pcbnew.FromMM(GND_CLEARANCE))
    z.SetMinThickness(pcbnew.FromMM(ZONE_MIN_W))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(pcbnew.FromMM(0.3))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.3))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    poly = z.Outline()
    poly.NewOutline()
    for x, y in ((bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()),
                 (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())):
        poly.Append(x, y)
    board.Add(z)
    return z


def main() -> None:
    if not JAR.exists():
        sys.exit(f"Freerouting jar 없음: {JAR}")
    DSN.parent.mkdir(exist_ok=True)
    board = pcbnew.LoadBoard(str(BOARD))

    # 기존 배선/채움 제거 후 다시 배선 (반복 실행 가능)
    for t in list(board.GetTracks()):
        board.Remove(t)
    for z in list(board.Zones()):
        board.Remove(z)

    # FR_REUSE=1: 배치가 그대로일 때 이전 배선 결과(SES)를 다시 가져온다 (Freerouting 생략)
    if os.environ.get("FR_REUSE") == "1" and SES.exists():
        print("SES 재사용:", SES.name)
    else:
        if not pcbnew.ExportSpecctraDSN(board, str(DSN)):
            sys.exit("DSN 내보내기 실패")
        print("DSN:", DSN.name)

        if SES.exists():
            SES.unlink()
        cmd = ["java", "-jar", str(JAR), "-da",
               "-de", str(DSN), "-do", str(SES), "-mp", str(PASSES), "-mt", "1"]
        print("routing:", " ".join(cmd[-6:]))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        tail = (r.stdout + r.stderr).strip().splitlines()[-8:]
        print("\n".join("  fr> " + x for x in tail))
        if not SES.exists():
            sys.exit("Freerouting 결과(SES)가 없습니다")

    if not pcbnew.ImportSpecctraSES(board, str(SES)):
        sys.exit("SES 가져오기 실패")

    zones = [add_gnd_zone(board, pcbnew.F_Cu), add_gnd_zone(board, pcbnew.B_Cu)]
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    board.BuildConnectivity()
    pcbnew.SaveBoard(str(BOARD), board)
    n_tracks = sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_TRACK")
    n_vias = sum(1 for t in board.GetTracks() if t.GetClass() == "PCB_VIA")
    print(f"saved: tracks {n_tracks}, vias {n_vias}, zones {len(zones)}")


if __name__ == "__main__":
    main()
