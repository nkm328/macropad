"""Macropad RP2040 회로 (SKiDL). 실행하면 macropad_rp2040.net 넷리스트를 만든다.

실행 (KiCad 9 기본 라이브러리 사용):
    python schematic.py

구성: RP2040 + 4MB QSPI 플래시 + 12MHz 크리스탈 / USB-C(USB 2.0) + ESD + 폴리퓨즈 / 3.3V LDO /
      MX 키 6개 / EC11 엔코더 2개 / 1.8" ST7735 TFT 모듈(8핀 헤더를 암 헤더 소켓에 꽂음, 백라이트 상시 켜짐) / BOOTSEL·RESET 사이드 버튼 / SWD 패드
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

# ===================== TFT 모듈 (1.8" ST7735 128x160, KMR-1.8 계열 빨간 보드, 8핀 2.54mm 헤더) =====================
# 시제품(ESP32 빵판)에서 동작 확인한 모듈을 그대로 꽂는다. PCB에는 1x8 암 헤더 소켓(J2)만 단다.
# 모듈 핀(실크 순서): 1 VCC, 2 GND, 3 CS, 4 RESET, 5 A0, 6 SDA, 7 SCK, 8 LED
#   VCC: 5V (모듈 J1 열림 상태 = 모듈 AMS1117이 3.3V 생성, 시제품과 같음). J1을 쇼트한 모듈이면 VCC에 5V 금지.
#   LED: 백라이트. Q1(P-MOSFET)로 3.3V를 켜고 끈다 (GP21 PWM, 아래 백라이트 블록)
#   로직: 3.3V (RP2040 직결)
# 조립: 모듈 화면이 위, 헤더가 화면 왼쪽(시제품 빵판과 같은 방향) -> 위쪽 끝 LED, 아래쪽 끝 VCC.
#       반대쪽 끝은 케이스 윗판이 받친다.
J2 = part("Connector_Generic", "Conn_01x08", "TFT module", "Connector_PinSocket_2.54mm:PinSocket_1x08_P2.54mm_Vertical",
          "PinSocket_1x08_2.54mm", "J2")
J2[1] += v5               # VCC
J2[2] += gnd              # GND
tft_led = Net("TFT_LED")
J2[8] += tft_led          # LED (백라이트, Q1 드레인)
for pin, (name, gp) in zip((3, 4, 5, 6, 7), {"CS": 17, "RESET": 20, "DC": 16, "SDA": 19, "SCK": 18}.items()):
    n = Net(f"TFT_{name}")
    U1[f"GPIO{gp}"] += n
    J2[pin] += n
c = C("1uF", mpn="CL05A105KA5NQNC")  # 모듈 전원(5V) 디커플링 (소켓 가까이)
c[1] += v5
c[2] += gnd

# ===================== TFT 백라이트 제어 (밝기 PWM, PC 잠금/절전 시 끄기) =====================
# 하이사이드 P-MOSFET: S = +3V3, D = 모듈 LED 핀, G = GP21.
#   GP21 LOW  -> Vgs = -3.3V -> 켜짐 (AO3401A Vgs(th) -0.5 ~ -1.3V, Rds(on) @-2.5V 약 85mOhm)
#   GP21 HIGH -> Vgs = 0     -> 꺼짐
#   펌웨어가 시작하기 전(리셋, 부팅 중 GPIO 입력 상태)에는 R13 풀업으로 꺼져 있다 -> 부팅 직후 깨진 화면이 보이지 않음
# 모듈 백라이트 전류(약 20~40mA, 모듈 쪽 저항으로 제한)는 시제품의 3.3V 직결과 같다. AO3401A 최대 4A로 여유.
# PWM 주파수는 펌웨어에서 약 1kHz (깜빡임이 보이지 않고 MOSFET 스위칭 손실 무시 수준).
bl = Net("TFT_BL")
U1["GPIO21"] += bl
q1 = part("Transistor_FET", "AO3401A", "AO3401A", "Package_TO_SOT_SMD:SOT-23", "AO3401A", "Q1")
q1["G"] += bl
q1["S"] += v3
q1["D"] += tft_led
r_bl = R("10k", "0402WGF1002TCE")  # 게이트 풀업 (기본 꺼짐)
r_bl[1] += v3
r_bl[2] += bl

# ===================== 기구 =====================
# 케이스 고정: M3 6개 (네 모서리 + 키 영역이 휘지 않게 좌우 가운데). 3D 프린팅 케이스의 열압입 인서트용
for i in range(6):
    part("Mechanical", "MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3", ref=f"H{i + 1}")

# 남는 GPIO는 연결하지 않음 (GP12~15, GP22~29) -> ERC 미연결 경고 제외. GP21 = 백라이트
for gp in (12, 13, 14, 15, 22, 23, 24, 25, 26, 27, 28, 29):
    U1[f"GPIO{gp}" + ("/ADC" + str(gp - 26) if gp >= 26 else "")].do_erc = False

if __name__ == "__main__":
    from skidl import ERC

    ERC()
    out = Path(__file__).with_name("macropad_rp2040.net")
    generate_netlist(file_=str(out))
    print("netlist:", out)
