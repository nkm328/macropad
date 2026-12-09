"""Macropad 케이스 (3D 프린팅, 뱀부랩 A1 + PLA). 실행하면 out/에 STL과 렌더 이미지를 만든다.

    python hardware/case/case.py            # STL + 렌더
    python hardware/case/case.py --stl      # STL만

좌표: PCB 왼쪽 위 = (0, 0), x 오른쪽, y 앞쪽(사용자 쪽), z 위 (PCB 윗면 = 0). 단위 mm.
PCB 값(크기, 구멍, 키/엔코더/소켓 위치)은 hardware/pcb_rp2040/build_pcb.py와 같다.
P 표에서 '(추정)'이라고 적힌 값은 캘리퍼스로 실측한 뒤 고친다 (docs/mechanical-design.md 5절).

구조 (docs/mechanical-design.md):
  아래 트레이: 바닥 + 낮은 벽 + PCB 받침 기둥 6개(나사 관통). 나사는 바닥에서 위로 넣는다.
  위 덮개: 스위치 플레이트(PCB 위 3.5~5.0mm, MX 클립이 물림) + 바깥 벽 + TFT를 감싸는 디스플레이 섬.
           덮개 안쪽 기둥 6개에 M3 열압입 인서트. 나사: 트레이 바닥 -> 받침 기둥 -> PCB 구멍 -> 인서트.
  조립 순서: 덮개 플레이트에 스위치를 끼움 -> PCB에 얹어 납땜 -> 트레이에 넣고 바닥에서 나사 6개.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import CrossSection, JoinType, Manifold

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
PCB_GLB = HERE.parent / "pcb_rp2040" / "build" / "board.glb"

# ======================= 파라미터 =======================
P = {
    # --- PCB (확정, build_pcb.py) ---
    "pcb_w": 114.0, "pcb_h": 88.0, "pcb_t": 1.6, "pcb_r": 3.0,
    "holes": [(4, 4), (110, 4), (4, 84), (110, 84), (4, 60), (110, 60)],
    "key_cx": (38.0, 57.0, 76.0), "key_cy": (55.5, 74.55),
    "enc": [(14.0, 26.0), (100.0, 26.0)],
    "usb_x": 57.0,                     # USB-C 중심 x (위쪽 가장자리)
    "side_btn_x": (42.0, 72.0),        # BOOTSEL, RESET (위쪽 가장자리, 옆으로 누름)
    # --- 케이스 ---
    "wall": 2.4, "gap": 0.5, "corner_r": 5.0,
    "floor": 2.0, "under_pcb": 4.0,    # PCB 아래 공간 (스루홀 핀 약 3.3mm)
    "plate_top": 5.0, "plate_t": 1.5,  # MX 플레이트: PCB 윗면에서 5.0mm, 두께 1.5 (규격)
    "sw_hole": 14.0,                   # MX 플레이트 구멍 (공차 시험으로 13.9~14.1 조정)
    "boss_d": 7.0, "insert_hole": 4.0, "insert_depth": 5.0,   # M3 열압입 인서트 (외경 약 4.5 기준)
    "screw_clear": 3.4, "screw_head_d": 6.2, "screw_head_h": 1.8,
    # --- 인체공학 ---
    "tilt_deg": 8.0,                   # 앞쪽이 낮게 기울임 (화면을 눈 쪽으로, 타건 각도). 0 = 평평
    "front_round": 3.0,                # 앞쪽 아래 모서리 둥글기 (손바닥 닿는 곳)
    "top_front_round": 2.0,            # 덮개 윗면 앞 모서리 둥글기
    "weight_pocket": (24.6, 5.2),      # 무게추 홈 지름/깊이: M12 와셔(외경 24, 두께 2.5) 2장씩
    "weight_pos": [(30, 30), (84, 30), (30, 64), (84, 64)],
    "foot_d": 10.4, "foot_depth": 0.6, # 붙이는 고무발 자리
    "foot_pos": [(10, 10), (104, 10), (10, 78), (104, 78)],
    # --- 부품 (추정 -> 실측 후 수정) ---
    "enc_body": (12.6, 13.6, 6.6),     # (추정) EC11 본체 가로/세로/높이 -> 플레이트 구멍
    "knob_d": 18.0, "knob_h": 14.0, "knob_lift": 1.5,   # (추정) 노브 18mm(널링): 화면 섬과 4mm 띄움
    "mod_w": 56.0, "mod_h": 34.0, "mod_cx": 57.0, "mod_cy": 26.0,   # (추정) TFT 모듈 기판
    "socket_h": 5.0, "header_base": 2.5,  # (추정) 낮은 암 헤더 소켓(약 5mm), 모듈 핀 헤더 받침
    "mod_t": 1.6, "glass_t": 2.6,       # (추정) 모듈 기판 두께, 유리+프레임 두께
    "glass_w": 46.0, "glass_h": 34.0, "glass_dx": 2.5,   # (추정) 유리 크기, 모듈 중심에서 오른쪽으로 치우침
    "active_w": 35.0, "active_h": 28.0, "active_dx": 2.5,  # (추정) 그림이 나오는 영역 (1.8" 128x160)
    "island_wall": 1.6, "mod_gap": 0.3, "bezel_lip": 0.8,   # 섬 벽 / 모듈 둘레 여유 (키캡과 1.6mm 띄움)
    "keycap": (18.0, 18.0, 12.0, 7.0),  # (추정) 키캡 아래 가로/세로, 윗면 크기, 높이 (DSA)
    "keycap_bottom": 6.6,               # (추정) 키캡 아래쪽 높이(안 눌림) z
    "usb_hole": (11.5, 5.5),            # USB-C 케이블 구멍 가로/세로
}


# ======================= 도형 도우미 =======================
def rrect(w, h, r):
    return CrossSection.square([w - 2 * r, h - 2 * r], center=True).offset(r, JoinType.Round, circular_segments=48)


def rbox(x0, y0, z0, w, h, t, r):
    """둥근 모서리 상자 (x0,y0 = 왼쪽 위 모서리)."""
    return Manifold.extrude(rrect(w, h, max(r, 0.01)), t).translate([x0 + w / 2, y0 + h / 2, z0])


def box(x0, y0, z0, w, h, t):
    return Manifold.cube([w, h, t]).translate([x0, y0, z0])


def cyl(cx, cy, z0, d, t, seg=48):
    return Manifold.cylinder(t, d / 2, d / 2, seg).translate([cx, cy, z0])


def round_edge_x(m: Manifold, y_edge: float, z_edge: float, r: float, up: bool) -> Manifold:
    """x 방향으로 뻗은 앞쪽 모서리(y=y_edge, z=z_edge)를 반지름 r로 둥글게 깎는다.
    up=True: 재료가 모서리 아래쪽(윗면 모서리), False: 재료가 위쪽(바닥 모서리)."""
    if r <= 0:
        return m
    x0, x1 = -50.0, P["pcb_w"] + 50.0
    if up:
        cut = box(x0, y_edge - r, z_edge - r, x1 - x0, r + 1, r + 1)
        cz = z_edge - r
    else:
        cut = box(x0, y_edge - r, z_edge - 1, x1 - x0, r + 1, r + 1)
        cz = z_edge + r
    rod = Manifold.cylinder(x1 - x0 + 2, r, r, 64).rotate([0, 90, 0]).translate([x0 - 1, y_edge - r, cz])
    return m - (cut - rod)


def tilt_matrix():
    """PCB 좌표 -> 책상 좌표: 앞쪽(y 큰 쪽) 바닥 모서리를 축으로 tilt_deg만큼 뒤쪽을 들어 올린다."""
    import math
    th = math.radians(P["tilt_deg"])
    Z = z_levels()
    _, oy, _, oh = outer()
    y_front = oy + oh
    t1 = trimesh.transformations.translation_matrix([0, -y_front, -Z["floor_bot"]])
    rot = trimesh.transformations.rotation_matrix(-th, [1, 0, 0])  # 뒤쪽(y 작은 쪽)이 올라감
    return rot @ t1


def to_trimesh(m: Manifold) -> trimesh.Trimesh:
    mesh = m.to_mesh()
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=False)


# ======================= 계산된 높이 =======================
def z_levels():
    mod_bottom = P["socket_h"] + P["header_base"]
    glass_top = mod_bottom + P["mod_t"] + P["glass_t"]
    return {
        "floor_bot": -P["pcb_t"] - P["under_pcb"] - P["floor"],
        "floor_top": -P["pcb_t"] - P["under_pcb"],
        "split": -P["pcb_t"],          # 트레이 벽 윗면 = PCB 아랫면 높이
        "mod_bottom": mod_bottom,
        "glass_top": glass_top,
        "island_top": glass_top + P["bezel_lip"],
    }


def outer():
    g, w = P["gap"], P["wall"]
    return -g - w, -g - w, P["pcb_w"] + 2 * (g + w), P["pcb_h"] + 2 * (g + w)


# ======================= 아래 트레이 =======================
def make_tray() -> Manifold:
    """기울기 쐐기를 포함한 트레이. 바닥면(책상에 닿는 면)은 tilt_deg만큼 기운 평면."""
    import math
    Z = z_levels()
    ox, oy, ow, oh = outer()
    g = P["gap"]
    th = math.radians(P["tilt_deg"])
    y_front = oy + oh
    wedge = oh * math.tan(th)                    # 뒤쪽이 이만큼 더 높다 (PCB 좌표에서는 바닥이 더 내려감)
    z_low = Z["floor_bot"] - wedge - 1
    body = rbox(ox, oy, z_low, ow, oh, Z["split"] - z_low, P["corner_r"])
    # 책상 평면 아래를 잘라낸다. 평면: (y_front, floor_bot)을 지나고 z = floor_bot + (y - y_front)·tanθ
    # (뒤쪽으로 갈수록 내려감). 윗면이 z=0인 큰 상자를 원점에서 x축으로 +θ 돌린 뒤 앞 아래 모서리로 옮긴다.
    L = 400.0
    cutter = Manifold.cube([L, 2 * L, L]).translate([-L / 2, -L, -L])
    cutter = cutter.rotate([P["tilt_deg"], 0, 0]).translate([P["pcb_w"] / 2, y_front, Z["floor_bot"]])
    t = body - cutter
    cavity = rbox(-g, -g, Z["floor_top"], P["pcb_w"] + 2 * g, P["pcb_h"] + 2 * g,
                  Z["split"] - Z["floor_top"] + 1, P["corner_r"] - P["wall"])
    t -= cavity

    def desk_z(y):  # (x 무관) PCB 좌표에서 책상 면의 높이
        return Z["floor_bot"] - (y_front - y) * math.tan(th)

    for x, y in P["holes"]:
        t += cyl(x, y, Z["floor_top"], P["boss_d"], Z["split"] - Z["floor_top"])   # PCB 받침
        t -= cyl(x, y, desk_z(y) - 5, P["screw_clear"], 40)                        # 나사 관통
        # 나사 머리 자리: 바닥에서 floor_bot + head_h 까지 파서 나사 길이(M3x10)를 기울기와 상관없이 같게
        top_of_head = Z["floor_bot"] + P["screw_head_h"]
        t -= cyl(x, y, desk_z(y) - 5, P["screw_head_d"], top_of_head - (desk_z(y) - 5))
    wd, wdep = P["weight_pocket"]
    for x, y in P["weight_pos"]:   # 무게추 홈 (바닥에서 수직으로, 책상 면 기준 깊이)
        t -= cyl(x, y, desk_z(y) - 5, wd, 5 + wdep)
    for x, y in P["foot_pos"]:     # 고무발 자리
        t -= cyl(x, y, desk_z(y) - 5, P["foot_d"], 5 + P["foot_depth"])
    return round_edge_x(t, y_front, Z["floor_bot"], P["front_round"], up=False)


# ======================= 위 덮개 =======================
def make_top() -> Manifold:
    Z = z_levels()
    ox, oy, ow, oh = outer()
    g, w = P["gap"], P["wall"]
    pt, ptk = P["plate_top"], P["plate_t"]
    # 바깥 벽 (트레이 위에서 플레이트까지) + 플레이트
    shell = rbox(ox, oy, Z["split"], ow, oh, pt - Z["split"], P["corner_r"])
    shell = round_edge_x(shell, oy + oh, pt, P["top_front_round"], up=True)
    inner = rbox(-g, -g, Z["split"] - 1, P["pcb_w"] + 2 * g, P["pcb_h"] + 2 * g,
                 pt - ptk - Z["split"] + 1, P["corner_r"] - w)
    top = shell - inner
    # 디스플레이 섬 (모듈 둘레 벽 + 윗면 베젤)
    iw = P["island_wall"]
    mg = P["mod_gap"]
    mx0 = P["mod_cx"] - P["mod_w"] / 2 - mg
    my0 = P["mod_cy"] - P["mod_h"] / 2 - mg
    mw, mh = P["mod_w"] + 2 * mg, P["mod_h"] + 2 * mg
    island = rbox(mx0 - iw, my0 - iw, pt - 0.01, mw + 2 * iw, mh + 2 * iw, Z["island_top"] - pt + 0.01, 3.0)
    island -= box(mx0, my0, pt - ptk - 1, mw, mh, Z["glass_top"] - (pt - ptk) + 1)           # 모듈 공간
    ax = P["mod_cx"] + P["active_dx"] - P["active_w"] / 2 - 0.6
    ay = P["mod_cy"] - P["active_h"] / 2 - 0.6
    island -= rbox(ax, ay, Z["glass_top"] - 1, P["active_w"] + 1.2, P["active_h"] + 1.2, 5, 0.8)  # 화면 창
    top += island
    top -= box(mx0, my0, pt - ptk - 1, mw, mh, ptk + 2)                                      # 섬 아래 플레이트 비움
    # 모듈 반대쪽 끝 받침 (헤더 반대편, 모듈 아래 부품을 피해 가장자리만)
    top += box(P["mod_cx"] + P["mod_w"] / 2 - 3.5, P["mod_cy"] - 6, pt - ptk, 3.0, 12, Z["mod_bottom"] - (pt - ptk))
    # 키 스위치 구멍
    s = P["sw_hole"]
    for cy in P["key_cy"]:
        for cx in P["key_cx"]:
            top -= box(cx - s / 2, cy - s / 2, pt - ptk - 1, s, s, ptk + 2)
    # 엔코더 본체 구멍 (본체가 플레이트보다 높음) + 노브 쪽은 원형으로 넓힘
    bw, bh, _ = P["enc_body"]
    for ex, ey in P["enc"]:
        top -= box(ex - bw / 2 - 0.4, ey - bh / 2 - 0.4, pt - ptk - 1, bw + 0.8, bh + 0.8, ptk + 2)
    # 덮개 기둥 + 인서트 구멍 (PCB 윗면까지 내려옴)
    for x, y in P["holes"]:
        top += cyl(x, y, 0.0, P["boss_d"], pt)
        top -= cyl(x, y, -0.01, P["insert_hole"], P["insert_depth"])
    # 뒷벽: USB-C 구멍, BOOTSEL/RESET 핀 구멍
    uw, uh = P["usb_hole"]
    top -= box(P["usb_x"] - uw / 2, oy - 1, -0.6, uw, w + 3, uh)
    for bx in P["side_btn_x"]:
        top -= Manifold.cylinder(w + 3, 1.1, 1.1, 24).rotate([-90, 0, 0]).translate([bx, oy - 1, 1.2])
    return top


# ======================= 공차 시험 조각 =======================
def make_test_coupon() -> Manifold:
    """인서트 구멍 3종(3.8/4.0/4.2), 스위치 구멍 3종(13.9/14.0/14.1), USB 구멍. 약 12분 출력."""
    # 앞쪽 (y 0~20): 두께 6mm 블록에 인서트 구멍 3종 + USB 구멍
    block = rbox(0, 0, 0, 80, 20, 6.0, 3.0)
    for i, d in enumerate((3.8, 4.0, 4.2)):
        block -= cyl(10 + i * 14, 10, 6.0 - P["insert_depth"], d, P["insert_depth"] + 0.1)
    uw, uh = P["usb_hole"]
    block -= box(62 - uw / 2, -1, 0.5, uw, 22, uh)
    # 뒤쪽 (y 20~40): 플레이트 두께 1.5mm에 스위치 구멍 3종
    plate = rbox(0, 19, 0, 80, 21, P["plate_t"], 3.0)
    for i, s in enumerate((13.9, 14.0, 14.1)):
        plate -= box(14 + i * 26 - s / 2, 30 - s / 2, -1, s, s, 5)
    return block + plate


# ======================= 렌더 =======================
def pcb_mesh():
    s = trimesh.load(str(PCB_GLB))
    m = s.to_geometry() if isinstance(s, trimesh.Scene) else s
    v = np.asarray(m.vertices) * 1000.0
    v = np.column_stack([v[:, 0] - 100.0, v[:, 2] - 100.0, v[:, 1]])  # glTF(Y 위) -> (x, y 앞, z 위)
    return trimesh.Trimesh(v, m.faces, process=False)


def parts_meshes():
    """케이스 밖에 보이는 부품 (렌더용, 단순 형상)."""
    Z = z_levels()
    out = []
    kw, kh, kt, kz = P["keycap"]
    for cy in P["key_cy"]:
        for cx in P["key_cx"]:
            bottom = np.array([[-kw / 2, -kh / 2], [kw / 2, -kh / 2], [kw / 2, kh / 2], [-kw / 2, kh / 2]])
            topv = bottom * (kt / kw)
            verts = np.vstack([np.column_stack([bottom, np.full(4, 0)]), np.column_stack([topv, np.full(4, kz)])])
            cap = to_trimesh(Manifold.hull_points(verts.tolist()))
            cap.apply_translation([cx, cy, P["keycap_bottom"]])
            out.append(("keycap", cap))
    for ex, ey in P["enc"]:
        r, h = P["knob_d"] / 2, P["knob_h"]
        knob = Manifold.cylinder(h, r, r * 0.94, 72)
        for k in range(24):  # 널링 홈
            knob -= Manifold.cube([1.0, 1.4, h - 2]).translate([-0.5, r - 0.6, 1]).rotate([0, 0, k * 15])
        km = to_trimesh(knob)
        km.apply_translation([ex, ey, P["plate_top"] + P["knob_lift"]])
        out.append(("knob", km))
    mb = Z["mod_bottom"]
    board = trimesh.creation.box([P["mod_w"], P["mod_h"], P["mod_t"]])
    board.apply_translation([P["mod_cx"], P["mod_cy"], mb + P["mod_t"] / 2])
    out.append(("module", board))
    glass = trimesh.creation.box([P["glass_w"], P["glass_h"] - 1, P["glass_t"]])
    glass.apply_translation([P["mod_cx"] + P["glass_dx"], P["mod_cy"], mb + P["mod_t"] + P["glass_t"] / 2])
    out.append(("glass", glass))
    act = trimesh.creation.box([P["active_w"], P["active_h"], 0.1])
    act.apply_translation([P["mod_cx"] + P["active_dx"], P["mod_cy"], Z["glass_top"] + 0.02])
    out.append(("screen", act))
    return out


def render(tray, top, path_main, path_exploded, path_side=None):
    import pyvista as pv

    pv.OFF_SCREEN = True
    colors = {"case": "#2A2D33", "keycap": "#3A3F48", "knob": "#1E2025", "module": "#B3261E",
              "glass": "#0B0C0E", "screen": "#1F8FA6", "pcb": "#1D5C3A", "desk": "#C9B79C"}
    T = tilt_matrix()

    def placed(m, dz=0.0):
        t = to_trimesh(m) if isinstance(m, Manifold) else m.copy()
        if dz:
            t.apply_translation([0, 0, dz])
        t.apply_transform(T)
        return pv.wrap(t)

    def scene(offset_top=0.0, offset_parts=0.0, out=None, cam=None, desk=True, size=(1600, 1100), parallel=False):
        pl = pv.Plotter(off_screen=True, window_size=size)
        pl.set_background("#F3F4F6", top="#FFFFFF")
        if desk:
            plane = pv.Plane(center=(P["pcb_w"] / 2, -P["pcb_h"] / 2, -0.05), direction=(0, 0, 1),
                             i_size=420, j_size=320)
            pl.add_mesh(plane, color=colors["desk"], specular=0.05)
        pl.add_mesh(placed(tray), color=colors["case"], specular=0.2)
        pl.add_mesh(placed(top, offset_top), color=colors["case"], specular=0.25)
        if PCB_GLB.exists():
            pl.add_mesh(placed(pcb_mesh()), color=colors["pcb"], specular=0.1)
        for name, m in parts_meshes():
            pl.add_mesh(placed(m, offset_parts), color=colors[name], specular=0.3)
        pl.camera_position = cam
        if parallel:
            pl.enable_parallel_projection()
            pl.reset_camera()
            pl.camera.zoom(1.25)
        pl.screenshot(str(out))
        pl.close()

    # 책상 좌표: 앞쪽 모서리가 y=0, 본체는 y<0 쪽 (뒤쪽)
    cx, cy = P["pcb_w"] / 2, -P["pcb_h"] / 2
    scene(out=path_main, cam=[(cx - 60, cy + 210, 150), (cx, cy, 10), (0, 0, 1)])
    scene(offset_top=35, offset_parts=60, out=path_exploded, desk=False,
          cam=[(cx - 150, cy + 260, 230), (cx, cy, 30), (0, 0, 1)])
    if path_side:  # 옆에서 본 모습 (기울기와 높이 확인)
        scene(out=path_side, desk=False, size=(1600, 600), parallel=True,
              cam=[(cx + 400, cy, 15), (cx, cy, 15), (0, 0, 1)])


def main() -> None:
    OUT.mkdir(exist_ok=True)
    tray, top = make_tray(), make_top()
    to_trimesh(tray).export(OUT / "macropad_tray.stl")
    # 덮개는 놓인 방향 그대로 출력 (윗면이 위). 플레이트 아래(케이스 안쪽)만 트리 서포트가 필요하고
    # 보이는 면(플레이트 윗면, 디스플레이 섬)에는 서포트 자국이 남지 않는다.
    top_print = to_trimesh(top)
    top_print.apply_translation([0, 0, -top_print.bounds[0][2]])
    top_print.export(OUT / "macropad_top.stl")
    tray_print = to_trimesh(tray)
    tray_print.apply_transform(tilt_matrix())  # 기울어진 바닥면이 베드에 닿는 방향
    tray_print.apply_translation([0, 0, -tray_print.bounds[0][2]])
    tray_print.export(OUT / "macropad_tray.stl")
    to_trimesh(make_test_coupon()).export(OUT / "test_coupon.stl")
    Z = z_levels()
    print(f"트레이 {to_trimesh(tray).bounds.round(1).tolist()}")
    print(f"덮개   {to_trimesh(top).bounds.round(1).tolist()}")
    print(f"높이: 바닥 {Z['floor_bot']:.1f} / 플레이트 {P['plate_top']} / 화면 유리 {Z['glass_top']:.1f} / "
          f"디스플레이 섬 {Z['island_top']:.1f} / 키캡 윗면 {P['keycap_bottom'] + P['keycap'][3]:.1f} mm")
    print(f"전체 높이(바닥~섬, 기울이기 전): {Z['island_top'] - Z['floor_bot']:.1f} mm")
    T = tilt_matrix()
    for name, (x, y, z) in {"앞쪽 키캡 윗면": (57, P["key_cy"][1], P["keycap_bottom"] + P["keycap"][3]),
                            "뒤쪽 키캡 윗면": (57, P["key_cy"][0], P["keycap_bottom"] + P["keycap"][3]),
                            "화면 테두리 앞": (57, P["mod_cy"] + P["mod_h"] / 2, Z["island_top"]),
                            "본체 뒤쪽 꼭대기": (57, -2.9, P["plate_top"])}.items():
        print(f"  책상에서 {name}: {(T @ np.array([x, y, z, 1.0]))[2]:.1f} mm")
    island_front = P["mod_cy"] + P["mod_h"] / 2 + P["mod_gap"] + P["island_wall"]
    key_back = P["key_cy"][0] - P["keycap"][1] / 2
    knob_gap = (P["mod_cx"] - P["mod_w"] / 2 - P["mod_gap"] - P["island_wall"]) - (P["enc"][0][0] + P["knob_d"] / 2)
    print(f"간격: 섬 앞벽~키캡 {key_back - island_front:.1f} mm, 섬 옆벽~노브 {knob_gap:.1f} mm")
    if "--view" in sys.argv:
        view(tray, top)
    elif "--stl" not in sys.argv:
        render(tray, top, OUT / "render_main.png", OUT / "render_exploded.png", OUT / "render_side.png")
        print("렌더:", OUT / "render_main.png")


def view(tray, top) -> None:
    """마우스로 돌려 볼 수 있는 3D 창 (왼쪽 끌기: 회전, 휠: 확대, 가운데/Shift 끌기: 이동).
    키: E = 분해/조립 전환, P = PCB 보이기/숨기기."""
    import pyvista as pv

    colors = {"case": "#2A2D33", "keycap": "#3A3F48", "knob": "#1E2025", "module": "#B3261E",
              "glass": "#0B0C0E", "screen": "#1F8FA6", "pcb": "#1D5C3A"}
    T = tilt_matrix()

    def placed(m, dz=0.0):
        t = to_trimesh(m) if isinstance(m, Manifold) else m.copy()
        if dz:
            t.apply_translation([0, 0, dz])
        t.apply_transform(T)
        return pv.wrap(t)

    pl = pv.Plotter(window_size=(1400, 950), title="Macropad 케이스 (추정 치수) - E: 분해/조립, P: PCB")
    pl.set_background("#EEF0F3", top="#FFFFFF")
    plane = pv.Plane(center=(P["pcb_w"] / 2, -P["pcb_h"] / 2, -0.05), direction=(0, 0, 1), i_size=300, j_size=220)
    pl.add_mesh(plane, color="#C9B79C", specular=0.05)
    state = {"exploded": False}
    actors = {}

    def build():
        for a in actors.values():
            for x in a:
                pl.remove_actor(x, render=False)
        actors.clear()
        dt, dp = (35, 60) if state["exploded"] else (0, 0)
        actors["case"] = [pl.add_mesh(placed(tray), color=colors["case"], specular=0.2),
                          pl.add_mesh(placed(top, dt), color=colors["case"], specular=0.25)]
        actors["pcb"] = [pl.add_mesh(placed(pcb_mesh()), color=colors["pcb"], specular=0.1)] if PCB_GLB.exists() else []
        actors["parts"] = [pl.add_mesh(placed(m, dp), color=colors[n], specular=0.3) for n, m in parts_meshes()]
        pl.render()

    def toggle_explode():
        state["exploded"] = not state["exploded"]
        build()

    def toggle_pcb():
        for a in actors.get("pcb", []):
            a.SetVisibility(not a.GetVisibility())
        pl.render()

    build()
    pl.add_key_event("e", toggle_explode)
    pl.add_key_event("p", toggle_pcb)
    pl.add_text("왼쪽 끌기: 회전  /  휠: 확대  /  Shift+끌기: 이동  /  E: 분해-조립  /  P: PCB", font_size=10,
                color="#333333", position="upper_left")
    cx, cy = P["pcb_w"] / 2, -P["pcb_h"] / 2
    pl.camera_position = [(cx - 60, cy + 210, 150), (cx, cy, 10), (0, 0, 1)]
    pl.show()


if __name__ == "__main__":
    main()
