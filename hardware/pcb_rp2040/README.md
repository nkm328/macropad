# RP2040 Macropad PCB

114 × 88mm, 2층. 계획과 부품 선정 이유는 [docs/rp2040-plan.md](../../docs/rp2040-plan.md).

## 다시 만들기

```sh
cd hardware/pcb_rp2040
python schematic.py                                   # 회로(SKiDL) -> macropad_rp2040.net, ERC
"%LOCALAPPDATA%\Programs\KiCad\9.0\bin\python.exe" build_pcb.py   # 배치 -> macropad_rp2040.kicad_pcb
"%LOCALAPPDATA%\Programs\KiCad\9.0\bin\python.exe" route.py       # Freerouting 자동 배선 + 양면 GND 채움
kicad-cli pcb drc macropad_rp2040.kicad_pcb           # 검사
"%LOCALAPPDATA%\Programs\KiCad\9.0\bin\python.exe" export.py      # 값 반영 + DRC + 거버/BOM/CPL -> production/
```

- `route.py`는 `%LOCALAPPDATA%\freerouting\freerouting-1.9.0.jar`와 Java 17이 필요하다. 배선 중 Freerouting 창이 잠깐 떴다가 닫힌다.
- 배치를 바꾸지 않고 보드만 다시 만든 경우 `FR_REUSE=1`로 `route.py`를 실행하면 이전 배선(`build/*.ses`)을 그대로 가져온다 (Freerouting 약 20분 생략).
- 배치를 바꿀 때는 `build_pcb.py`의 `PLACEMENT`만 고친다. 부품 좌표는 보드 왼쪽 위 기준 mm.
- 중간 파일(DSN/SES, DRC 결과, 렌더링)은 `build/`에 생기며 커밋하지 않는다.

## 설계 규칙

| 항목 | 값 |
|---|---|
| 선폭 / 간격 | 기본 0.2mm / 0.15mm, VBUS·+5V 0.5mm (넷 클래스 Power5V). +3V3·+1V1·GND는 QFN 0.4mm 핀 때문에 0.2mm, GND는 양면 채움 |
| 비아 | 지름 0.6mm, 드릴 0.3mm |
| GND | 양면 채움, 간격 0.25mm, 서멀 연결 |
| 사용자 규칙 | `macropad_rp2040.kicad_dru`: 서멀 스포크 최소 1개 |

## 남은 확인 사항 (제작 전)

- TFT: 시제품에서 쓰는 1.8" ST7735 128x160 빨간 모듈(8핀 헤더)을 J2(1x8 2.54mm 암 헤더 소켓)에 꽂는다.
  - 핀: 1 VCC(5V, 모듈 레귤레이터 사용 = 모듈 J1 열림), 2 GND, 3 CS, 4 RESET, 5 A0, 6 SDA, 7 SCK, 8 LED(백라이트: Q1 AO3401A 하이사이드로 3.3V 공급, GP21 PWM 약 1kHz. GP21 LOW = 켜짐, R12 10k 풀업으로 부팅 중에는 꺼짐)
  - 방향: 화면이 위, 헤더가 화면 왼쪽(시제품 빵판과 같은 방향). 위쪽 끝이 LED(8번), 아래쪽 끝이 VCC(1번). 꽂기 전에 모듈 실크의 VCC와 J2 실크 "1"(아래쪽)을 맞춘다.
  - 모듈 반대쪽 끝은 케이스 윗판(또는 케이스의 받침)이 받친다. 모듈 고정 구멍은 쓰지 않는다.
  - 모듈 외곽(User.Drawings, 56x34mm)과 헤더 위치는 일반 모듈 기준 추정값. 실측 후 build_pcb.py의 MOD_* 값만 고치면 된다.
  - 높이: 소켓(약 8.5mm) + 모듈 헤더 받침(약 2.5mm) -> 모듈 기판이 PCB 위 약 11mm. 모듈 아래 부품 높이는 문제없음.
- 고정 구멍: M3 6개(H1~H6, 지름 3.2mm). 네 모서리(가장자리에서 4mm)와 좌우 가운데(y=60mm). 3D 프린팅 케이스에 열압입 인서트(M3)를 넣고 나사로 고정.
- JLCPCB 주문 시 부품 미리보기에서 회전 방향 확인 (특히 U1 RP2040, U2/U3 SOT-23, J1 USB-C, SW7/SW8). KiCad와 JLCPCB 라이브러리의 기준 방향이 다르면 CPL의 Rotation을 고친다.
- LCSC 번호는 `export.py`의 `LCSC` 표 (2026-12-02 확인). 주문 시 재고 재확인.

## 제작 파일 (`production/`, 커밋하지 않음)

| 파일 | 내용 |
|---|---|
| `macropad_rp2040_gerber.zip` | 거버 9층 + 드릴(PTH/NPTH). JLCPCB에 그대로 업로드 |
| `macropad_rp2040_bom.csv` | 업체 조립 BOM (LCSC 번호 포함) |
| `macropad_rp2040_cpl.csv` | 부품 위치 (윗면만) |
| `macropad_rp2040_hand_solder.csv` | 직접 납땜할 부품 (MX 스위치 6, EC11 2, TFT 모듈 소켓) |
