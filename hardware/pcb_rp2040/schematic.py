"""Macropad RP2040 회로 (SKiDL). 실행하면 macropad_rp2040.net 넷리스트를 만든다.

실행 (KiCad 9 기본 라이브러리 사용):
    python schematic.py

구성: RP2040 + 4MB QSPI 플래시 + 12MHz 크리스탈 / USB-C(USB 2.0) + ESD + 폴리퓨즈 / 3.3V LDO /
      MX 키 6개 / EC11 엔코더 2개 / 1.8" TFT 패널(10핀 FPC, 백라이트 상시 켜짐) / BOOTSEL·RESET 사이드 버튼 / SWD 패드
RP2040 주변 회로는 Raspberry Pi "Hardware design with RP2040" 최소 설계 기준.
핀 배치는 docs/rp2040-plan.md 2절과 같다.
"""

import os
from pathlib import Path

KICAD = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "9.0" / "share" / "kicad"
os.environ.setdefault("KICAD9_SYMBOL_DIR", str(KICAD / "symbols"))
os.environ.setdefault("KICAD9_FOOTPRINT_DIR", str(KICAD / "footprints"))

from skidl import KICAD9, POWER, Net, Part, generate_netlist, set_default_tool  # noqa: E402

set_default_tool(KICAD9)

# ---- 부품 정의: (라이브러리, 심볼, 값, 풋프린트, 제조사 품번) ----
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"

# BOM 출력용 (참조 -> 제조사 품번). LCSC 번호는 주문 시 JLCPCB BOM 매칭으로 확정
MPN: dict[str, str] = {}


_tag_count: dict[str, int] = {}


def part(lib, name, value, footprint, mpn="", ref=None):
    p = Part(lib, name, value=value, footprint=footprint)
    if ref:
        p.ref = ref
    # 고정 태그: 같은 코드를 다시 실행해도 PCB 쪽 부품 식별자가 바뀌지 않게
    key = ref or f"{name}_{value}"
    _tag_count[key] = _tag_count.get(key, 0) + 1
    p.tag = f"{key}_{_tag_count[key]}"
    p._mpn = mpn
    return p


def R(value, mpn=""):
    return part("Device", "R", value, R0402, mpn)


def C(value, fp=C0402, mpn=""):
    return part("Device", "C", value, fp, mpn)


# ---- 전원 넷 ----
gnd = Net("GND")
vbus = Net("VBUS")       # USB-C 커넥터 쪽 (퓨즈 전)
v5 = Net("+5V")          # 퓨즈 후
v3 = Net("+3V3")
v1 = Net("+1V1")         # RP2040 내부 레귤레이터 출력 (DVDD)
for n in (gnd, vbus, v5, v3, v1):
    n.drive = POWER  # 전원 넷 표시 (PWR_FLAG와 같은 역할)

# ===================== USB-C 입력 =====================
J1 = part("Connector", "USB_C_Receptacle_USB2.0_16P", "USB-C",
          "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", "TYPE-C-31-M-12", "J1")
J1["GND"] += gnd
J1["SHIELD"] += gnd
J1["VBUS"] += vbus
usb_dp_c, usb_dm_c = Net("USB_DP_C"), Net("USB_DM_C")
J1["D+"] += usb_dp_c
J1["D-"] += usb_dm_c
for cc in ("CC1", "CC2"):  # 5.1k 풀다운: 호스트에 5V를 요청
    r = R("5.1k", "0402WGF5101TCE")
    r[1] += J1[cc]
    r[2] += gnd
# SBU1/SBU2는 USB 2.0에서 사용하지 않음 (미연결)
J1["SBU1"].do_erc = False
J1["SBU2"].do_erc = False

F1 = part("Device", "Polyfuse", "500mA", "Fuse:Fuse_1206_3216Metric", "SMD1206P050TF", "F1")
F1[1] += vbus
F1[2] += v5

U3 = part("Power_Protection", "USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6",
          "USBLC6-2SC6", "U3")
U3["VBUS"] += v5
U3["GND"] += gnd
U3["I/O1"] += usb_dm_c
U3["I/O2"] += usb_dp_c

usb_dp, usb_dm = Net("USB_DP"), Net("USB_DM")
for a, b in ((usb_dp_c, usb_dp), (usb_dm_c, usb_dm)):  # 27Ω 직렬 저항 (RP2040 데이터시트 권장)
    r = R("27", "0402WGF270JTCE")
    r[1] += a
    r[2] += b

# ===================== 3.3V 레귤레이터 =====================
U2 = part("Regulator_Linear", "AP2112K-3.3", "AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5",
          "AP2112K-3.3TRG1", "U2")
U2["VIN"] += v5
U2["EN"] += v5
U2["GND"] += gnd
U2["VOUT"] += v3
for net in (v5, v3):
    c = C("10uF", C0603, "CL10A106KP8NNNC")
    c[1] += net
    c[2] += gnd

# ===================== RP2040 =====================
U1 = part("MCU_RaspberryPi", "RP2040", "RP2040", "Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm",
          "RP2040", "U1")
U1["GND"] += gnd
U1["TESTEN"] += gnd
U1["IOVDD"] += v3
U1["USB_VDD"] += v3
U1["ADC_AVDD"] += v3
U1["VREG_VIN"] += v3
U1["VREG_VOUT"] += v1
U1["DVDD"] += v1
U1["USB_DP"] += usb_dp
U1["USB_DM"] += usb_dm

# 디커플링: IOVDD 6 + USB_VDD + ADC_AVDD = 100nF x8, DVDD 2 = 100nF x2, VREG_VIN/VOUT = 1uF x2
for _ in range(8):
    c = C("100nF", mpn="CL05B104KO5NNNC")
    c[1] += v3
    c[2] += gnd
for _ in range(2):
    c = C("100nF", mpn="CL05B104KO5NNNC")
    c[1] += v1
    c[2] += gnd
for net in (v3, v1):
    c = C("1uF", mpn="CL05A105KA5NQNC")
    c[1] += net
    c[2] += gnd

# 12MHz 크리스탈 X322512MSB4SI (CL 20pF): XOUT에 1k 직렬 (데이터시트 최소 설계).
# 부하 커패시터 = 2 x (CL - 부유 용량 약 3~4pF) ≈ 33pF
Y1 = part("Device", "Crystal_GND24", "12MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
          "X322512MSB4SI", "Y1")
xin, xout_x = Net("XIN"), Net("XOUT_X")
U1["XIN"] += xin
Y1[1] += xin
r_x = R("1k", "0402WGF1001TCE")
r_x[1] += U1["XOUT"]
r_x[2] += xout_x
Y1[3] += xout_x
Y1["G"] += gnd
for net in (xin, xout_x):
    c = C("33pF", mpn="0402CG330J500NT")
    c[1] += net
    c[2] += gnd

# QSPI 플래시 (W25Q64JV 8MB, 208mil SOIC-8). 심볼은 핀 배치가 같은 W25Q32JVSS 사용 (JLCPCB C179171)
U4 = part("Memory_Flash", "W25Q32JVSS", "W25Q64JVSSIQ", "Package_SO:SOIC-8_5.3x5.3mm_P1.27mm",
          "W25Q64JVSSIQ", "U4")
qspi_ss = Net("QSPI_SS")
U1["~{QSPI_SS}"] += qspi_ss
U4["~{CS}"] += qspi_ss
U4["CLK"] += U1["QSPI_SCLK"]
U4["DI/IO_{0}"] += U1["QSPI_SD0"]
U4["DO/IO_{1}"] += U1["QSPI_SD1"]
U4["~{WP}/IO_{2}"] += U1["QSPI_SD2"]
U4["~{HOLD}/~{RESET}/IO_{3}"] += U1["QSPI_SD3"]
U4["VCC"] += v3
U4["GND"] += gnd
c = C("100nF", mpn="CL05B104KO5NNNC")
c[1] += v3
c[2] += gnd

# BOOT·RESET 버튼: 보드 위쪽 가장자리에 옆으로 누르는(사이드) 택트 스위치 (케이스 옆면 구멍으로 누름)
SIDE_SW = "Button_Switch_SMD:SW_SPST_EVQP7A"
SIDE_SW_MPN = "EVQ-P7A01P"

# BOOTSEL 버튼: QSPI_SS -> 1k -> 버튼 -> GND (누른 채 리셋하면 USB 부트로더, 비상 복구용)
SW_BOOT = part("Switch", "SW_Push", "BOOTSEL", SIDE_SW, SIDE_SW_MPN, "SW7")
r_b = R("1k", "0402WGF1001TCE")
r_b[1] += qspi_ss
r_b[2] += SW_BOOT[1]
SW_BOOT[2] += gnd

# RESET 버튼: RUN -> GND (RUN 내부 풀업 사용, 10k 외부 풀업 추가로 안정화)
run = Net("RUN")
U1["RUN"] += run
SW_RST = part("Switch", "SW_Push", "RESET", SIDE_SW, SIDE_SW_MPN, "SW8")
SW_RST[1] += run
SW_RST[2] += gnd
r_run = R("10k", "0402WGF1002TCE")
r_run[1] += v3
r_run[2] += run

# SWD 디버그 패드 (SWCLK, SWDIO, GND): 디버거(Picoprobe 등)로 펌웨어 추적용. 평소에는 쓰지 않음
for name, net in (("SWCLK", Net("SWCLK")), ("SWDIO", Net("SWDIO")), ("GND", gnd)):
    if name != "GND":
        U1[name] += net
    tp = part("Connector", "TestPoint", name, "TestPoint:TestPoint_Pad_D1.0mm",
              ref={"SWCLK": "TP1", "SWDIO": "TP2", "GND": "TP3"}[name])
    tp[1] += net

# ===================== 입력: 키 6개 (GP0~GP5, 내부 풀업) =====================
for i in range(6):
    sw = part("Switch", "SW_Push", f"KEY{i + 1}", "Button_Switch_Keyboard:SW_Cherry_MX_1.00u_PCB",
              "Cherry MX2A Silent Red", f"SW{i + 1}")
    n = Net(f"KEY{i + 1}")
    U1[f"GPIO{i}"] += n
    sw[1] += n
    sw[2] += gnd

# ===================== 입력: EC11 엔코더 2개 =====================
# A/B는 10k 풀업 + 10nF 디바운스, 누르기(S1)는 내부 풀업. 왼쪽 = 매크로, 오른쪽 = 프로필
for idx, (ref, pa, pb, ps) in enumerate((("ENC1", 6, 7, 8), ("ENC2", 9, 10, 11))):
    enc = part("Device", "RotaryEncoder_Switch", "EC11", "Rotary_Encoder:RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm",
               "EC11E15244G1", ref)
    na, nb, ns = Net(f"{ref}_A"), Net(f"{ref}_B"), Net(f"{ref}_SW")
    U1[f"GPIO{pa}"] += na
    U1[f"GPIO{pb}"] += nb
    U1[f"GPIO{ps}"] += ns
    enc["A"] += na
    enc["B"] += nb
    enc["C"] += gnd
    enc["S1"] += ns
    enc["S2"] += gnd
    for net in (na, nb):
        rp = R("10k", "0402WGF1002TCE")
        rp[1] += v3
        rp[2] += net
        cd = C("10nF", mpn="CL05B103KB5NNNC")
        cd[1] += net
        cd[2] += gnd

# ===================== TFT 패널 (Raystar RFA180G-ALW-DNN, 10핀 0.5mm FPC) =====================
# 데이터시트 핀 정의: 1 LED+, 2 LED-, 3 SPI4W, 4 VCC, 5 GND, 6 CS, 7 RST, 8 SDA, 9 SCL, 10 D/C
# VCC 2.5~3.7V -> 3.3V. SPI4W=1 -> 4선식 SPI. 패널 FPC는 0.3mm 두께(보강판), 0.5mm 피치 ZIF 커넥터에 꽂는다.
#
# 커넥터: Hirose FH12-10S-0.5SH(55) = 아래쪽 접점 (위쪽 접점은 FH12A).
# 조립 방향: 패널(화면 위)이 케이스에 고정되고, FPC가 패널 오른쪽 끝에서 아래로 꺾여 패널 밑으로 되감겨
#            입구가 오른쪽(+x)인 J2에 꽂힌다 -> 패널 앞면 쪽 FPC 접점이 아래를 향하므로 아래쪽 접점 커넥터.
#            (전제: 패널 FPC의 금속 접점이 화면과 같은 면. 실물 확인 필요, 반대면이면 FH12A로 교체)
# 핀 순서: 가로 배치(FPC 오른쪽)에서 패널 1번 핀은 위쪽, 되감겨도 위아래 위치가 유지된다.
#          J2(90° 회전)의 1번 패드는 아래쪽이므로 커넥터 패드 k = 패널 핀 (11 - k).
J2 = part("Connector_Generic_MountingPin", "Conn_01x10_MountingPin", "TFT FPC", "Connector_FFC-FPC:Hirose_FH12-10S-0.5SH_1x10-1MP_P0.50mm_Horizontal",
          "FH12-10S-0.5SH(55)", "J2")


def panel_pin(n: int):
    """패널 FPC 핀 번호 -> J2 패드 (핀 순서 반전)."""
    return J2[11 - n]


tft_led_a = Net("TFT_LED_A")
panel_pin(1).__iadd__(tft_led_a)   # LED+
panel_pin(2).__iadd__(gnd)         # LED- (백라이트 상시 켜짐)
panel_pin(3).__iadd__(v3)          # SPI4W = 1 (4선식)
panel_pin(4).__iadd__(v3)          # VCC
panel_pin(5).__iadd__(gnd)         # GND
J2["MountPin"] += gnd  # 커넥터 고정 패드
for pin, (name, gp) in zip((6, 7, 8, 9, 10), {"CS": 17, "RESET": 20, "SDA": 19, "SCK": 18, "DC": 16}.items()):
    n = Net(f"TFT_{name}")
    U1[f"GPIO{gp}"] += n
    panel_pin(pin).__iadd__(n)
c = C("1uF", mpn="CL05A105KA5NQNC")  # 패널 전원 디커플링 (커넥터 가까이)
c[1] += v3
c[2] += gnd

# 백라이트: 항상 켜짐 (켜고 끄는 회로 없음). LED 1개 (Vf 2.9~3.4V, 권장 40mA, 최대값 표기 없음)
# 5V -> 56Ω -> LED+, LED- -> GND. Vf·USB 전압 편차 포함 약 29~42mA (47Ω이면 최대 약 50mA로 권장값 초과)
# 저항 소비 최대 약 0.1W -> 0603(0.1W) 대신 0805(0.125W)
r_bl = part("Device", "R", "56", "Resistor_SMD:R_0805_2012Metric", "RC0805FR-0756RL")
r_bl[1] += v5
r_bl[2] += tft_led_a

# ===================== 기구 =====================
for i in range(4):
    part("Mechanical", "MountingHole", "M2", "MountingHole:MountingHole_2.2mm_M2", ref=f"H{i + 1}")

# 남는 GPIO는 연결하지 않음 (GP12~15, GP21~29) -> ERC 미연결 경고 제외
for gp in (12, 13, 14, 15, 21, 22, 23, 24, 25, 26, 27, 28, 29):
    U1[f"GPIO{gp}" + ("/ADC" + str(gp - 26) if gp >= 26 else "")].do_erc = False

if __name__ == "__main__":
    from skidl import ERC

    ERC()
    out = Path(__file__).with_name("macropad_rp2040.net")
    generate_netlist(file_=str(out))
    print("netlist:", out)
