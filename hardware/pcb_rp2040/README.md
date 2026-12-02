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

- J2(FPC 커넥터, Hirose FH12-10S-0.5SH = 아래쪽 접점): FPC가 패널 오른쪽에서 아래로 꺾여 패널 밑으로 되감겨 꽂히는 구조 기준. 패널 FPC의 금속 접점이 화면과 같은 면인지 실물 확인 (반대면이면 위쪽 접점 FH12A로 교체).
- J2 핀 순서: 커넥터 패드 k = 패널 핀 (11-k)로 반전 배선됨 (`schematic.py`의 `panel_pin`). 패드 10 = LED+, 패드 1 = D/C.
- 패널 FPC 길이 34mm: 케이스 설계 시 패널 위치에서 J2까지 닿는지 확인.
- JLCPCB 주문 시 부품 미리보기에서 회전 방향 확인 (특히 U1 RP2040, U2/U3 SOT-23, J1 USB-C, J2 FPC, SW7/SW8). KiCad와 JLCPCB 라이브러리의 기준 방향이 다르면 CPL의 Rotation을 고친다.
- LCSC 번호는 `export.py`의 `LCSC` 표 (2026-12-02 확인). 주문 시 재고 재확인.

## 제작 파일 (`production/`, 커밋하지 않음)

| 파일 | 내용 |
|---|---|
| `macropad_rp2040_gerber.zip` | 거버 9층 + 드릴(PTH/NPTH). JLCPCB에 그대로 업로드 |
| `macropad_rp2040_bom.csv` | 업체 조립 BOM (LCSC 번호 포함) |
| `macropad_rp2040_cpl.csv` | 부품 위치 (윗면만) |
| `macropad_rp2040_hand_solder.csv` | 직접 납땜할 스루홀 부품 (MX 스위치 6, EC11 2) |
