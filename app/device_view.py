"""완성품 모양의 매크로 패드 그래픽. 키/엔코더를 클릭해 선택하고, 실제 입력을 눌림으로 표시한다.

배치는 device_layout.json(mm 단위)에서 읽는다. image가 지정되면 케이스 그림 대신 그 이미지를 그린다.
스타일: docs/ui-design-spec-v2.md 5장 (무대 글로우, 흑연 케이스, 핫스팟 도트, 선택 입력 콜아웃).
"""

from __future__ import annotations

import json
import math
import time

from .library import MIME
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import config

LAYOUT_PATH = Path(__file__).with_name("device_layout.json")

C_STAGE = QColor("#0D0E10")
C_SEL = QColor("#22D3EE")      # accent_bright
C_ACCENT = QColor("#00C2E0")   # accent
C_TEXT = QColor("#F2F4F7")
C_SECOND = QColor("#9CA3AF")
C_MUTED = QColor("#666D7A")
C_ON_ACCENT = QColor("#090B0E")


def _mix(c1: QColor, c2: QColor, t: float) -> QColor:
    """두 색을 0..1 비율로 선형 보간한다."""
    t = 0.0 if t <= 0.0 else (1.0 if t >= 1.0 else t)
    inv = 1.0 - t
    return QColor(
        int(c1.red() * inv + c2.red() * t),
        int(c1.green() * inv + c2.green() * t),
        int(c1.blue() * inv + c2.blue() * t),
        int(c1.alpha() * inv + c2.alpha() * t),
    )


def _make_dot_brush(step: int = 24) -> QBrush:
    """배경 미세 도트 그리드 타일(24x24, ~2.3KB)을 한 번만 생성해 재사용한다."""
    pm = QPixmap(step, step)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 7))
    p.drawEllipse(QPointF(step / 2.0, step / 2.0), 0.8, 0.8)
    p.end()
    return QBrush(pm)


def load_layout() -> dict:
    with LAYOUT_PATH.open(encoding="utf-8") as f:
        return json.load(f)


class DeviceView(QWidget):
    selected = Signal(int)
    action_dropped = Signal(int, dict)  # 입력 번호, 라이브러리 동작

    def __init__(self) -> None:
        super().__init__()
        self.layout_ = load_layout()
        img = self.layout_.get("image")
        self.image = QPixmap(str(LAYOUT_PATH.parent / img)) if img else None
        self.labels = [""] * config.INPUT_COUNT
        self.summaries = [""] * config.INPUT_COUNT
        self.current = 0
        self.hover: int | None = None
        self._fixed_tip = False
        self.drag_target: int | None = None  # 라이브러리에서 끌고 있는 동안 놓을 입력
        self.screen_profile = "Default"
        self.screen_conn = "USB"
        self.screen_action = "Ready"
        self.screen_prof_page = (0, 1)  # (active, total)
        self.icons: list = [None] * 6  # TFT 칸 사용자 지정 아이콘 (QImage)

        # 초경량 애니메이션 상태 (float 리스트 + 유휴 시 자동 정지 단일 타이머)
        enc_max = max((max(e["inputs"].values()) for e in self.layout_["encoders"]), default=0)
        self._n_inputs = max(config.INPUT_COUNT, enc_max + 1)
        self._flash_t = [0.0] * self._n_inputs   # 입력/적용 시안 플래시 (0..1)
        self._dip_t = [0.0] * self._n_inputs     # 물리적 눌림 깊이 (0..1)
        self._hover_t = [0.0] * self._n_inputs   # 부드러운 호버 강도 (0..1)
        n_enc = len(self.layout_["encoders"])
        self._knob_angle = [0.0] * n_enc         # 엔코더 노브 현재 각도(도)
        self._knob_target = [0.0] * n_enc        # 엔코더 노브 목표 각도(도)
        self._glow_mm = self._input_mm(0) or QPointF(
            self.layout_["case"]["w"] / 2.0, self.layout_["case"]["h"] / 2.0
        )
        self._callout_t = 1.0                    # 콜아웃 진입 진행도 (0..1)
        self._drag_phase = 0.0                   # 드래그 타겟 점선 오프셋
        self._dot_brush = _make_dot_brush(24)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._tick)
        self._last_tick = 0.0

        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # ---- 초경량 애니메이션 루프 (유휴 시 타이머 정지 → CPU 0%) ----
    def _ensure_anim(self) -> None:
        if not self.isVisible():
            return
        if not self._anim_timer.isActive():
            self._last_tick = time.monotonic()
            self._anim_timer.start()

    def _encoder_for_input(self, i: int) -> tuple[int, str] | None:
        for ei, e in enumerate(self.layout_["encoders"]):
            for role, idx in e["inputs"].items():
                if idx == i:
                    return ei, role
        return None

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now
        active = False

        # 1) 플래시 & 눌림 깊이 감쇠
        df = dt / 0.26
        dd = dt / 0.15
        for i in range(self._n_inputs):
            v = self._flash_t[i]
            if v > 0.0:
                nv = v - df
                self._flash_t[i] = nv if nv > 0.005 else 0.0
                if self._flash_t[i] > 0.0:
                    active = True
            d = self._dip_t[i]
            if d > 0.0:
                nd = d - dd
                self._dip_t[i] = nd if nd > 0.005 else 0.0
                if self._dip_t[i] > 0.0:
                    active = True

            # 2) 호버 부드러운 전환
            target_h = 1.0 if i == self.hover else 0.0
            hv = self._hover_t[i]
            if hv != target_h:
                step = dt / (0.085 if target_h > hv else 0.14)
                hv = min(1.0, hv + step) if target_h > hv else max(0.0, hv - step)
                self._hover_t[i] = hv
                if hv != target_h:
                    active = True

        # 3) 엔코더 노브 회전 감쇠
        k_alpha = 1.0 - math.exp(-18.0 * dt)
        for ei in range(len(self._knob_angle)):
            diff = self._knob_target[ei] - self._knob_angle[ei]
            if abs(diff) > 0.15:
                self._knob_angle[ei] += diff * k_alpha
                active = True
            elif diff != 0.0:
                self._knob_angle[ei] = self._knob_target[ei] % 360.0
                self._knob_target[ei] = self._knob_angle[ei]

        # 4) 선택 언더글로우 위치 추적 (mm 좌표)
        target_mm = self._input_mm(self.current)
        if target_mm is not None:
            dx = target_mm.x() - self._glow_mm.x()
            dy = target_mm.y() - self._glow_mm.y()
            if dx * dx + dy * dy > 0.04:
                g_alpha = 1.0 - math.exp(-14.0 * dt)
                self._glow_mm = QPointF(self._glow_mm.x() + dx * g_alpha, self._glow_mm.y() + dy * g_alpha)
                active = True
            elif dx != 0.0 or dy != 0.0:
                self._glow_mm = target_mm

        # 5) 콜아웃 진입 페이드/슬라이드
        if self._callout_t < 1.0:
            self._callout_t = min(1.0, self._callout_t + dt / 0.14)
            if self._callout_t < 1.0:
                active = True

        # 6) 드롭 타겟 점선 흐름 (드래그 중에만)
        if self.drag_target is not None:
            self._drag_phase = (self._drag_phase + dt * 18.0) % 7.0
            active = True

        self.update()
        if not active:
            self._anim_timer.stop()

    def hideEvent(self, ev) -> None:
        if self._anim_timer.isActive():
            self._anim_timer.stop()
        for i in range(self._n_inputs):
            self._flash_t[i] = 0.0
            self._dip_t[i] = 0.0
            self._hover_t[i] = 0.0
        for ei in range(len(self._knob_angle)):
            self._knob_angle[ei] = self._knob_target[ei] % 360.0
            self._knob_target[ei] = self._knob_angle[ei]
        target_mm = self._input_mm(self.current)
        if target_mm is not None:
            self._glow_mm = target_mm
        self._callout_t = 1.0
        if self._fixed_tip:
            QToolTip.hideText()
            self._fixed_tip = False
        super().hideEvent(ev)

    # ---- 외부 API ----
    def set_labels(self, labels: list[str]) -> None:
        self.labels = list(labels)
        self.update()

    def set_icons(self, icons: list) -> None:
        self.icons = list(icons) + [None] * (6 - len(icons))
        self.update()

    def set_icon(self, i: int, img) -> None:
        if 0 <= i < len(self.icons):
            self.icons[i] = img
            self.update()

    # ---- 드래그 앤 드롭 (동작 라이브러리) ----
    def _drop_target(self, ev) -> int | None:
        h = self._hit(ev.position())
        return h[0] if h and h[1] else None

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(MIME):
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev) -> None:
        t = self._drop_target(ev)
        if t != self.drag_target:
            self.drag_target = t
            if t is not None:
                self._ensure_anim()
            self.update()
        ev.acceptProposedAction() if t is not None else ev.ignore()

    def dragLeaveEvent(self, ev) -> None:
        self.drag_target = None
        self.update()

    def dropEvent(self, ev) -> None:
        t = self._drop_target(ev)
        self.drag_target = None
        self.update()
        if t is None or not ev.mimeData().hasFormat(MIME):
            ev.ignore()
            return
        data = json.loads(bytes(ev.mimeData().data(MIME)).decode("utf-8"))
        ev.acceptProposedAction()
        self.action_dropped.emit(t, data)

    def set_summaries(self, summaries: list[str]) -> None:
        """입력별 동작 요약(콜아웃 2행). 빈 문자열 = 동작 없음."""
        self.summaries = list(summaries)
        self.update()

    def set_screen(self, profile: str | None = None, conn: str | None = None,
                   action: str | None = None, prof_page: tuple[int, int] | None = None) -> None:
        if profile is not None:
            self.screen_profile = profile
        if conn is not None:
            self.screen_conn = conn
        if action is not None:
            self.screen_action = action
        if prof_page is not None:
            self.screen_prof_page = prof_page
        self.update()

    def select(self, i: int) -> None:
        changed = (i != self.current)
        self.current = i
        if 0 <= i < self._n_inputs:
            self._dip_t[i] = max(self._dip_t[i], 0.55)
            enc = self._encoder_for_input(i)
            if enc and enc[1] in ("cw", "ccw"):
                self._knob_target[enc[0]] += 18.0 if enc[1] == "cw" else -18.0
        if changed:
            self._callout_t = 0.0
        self._ensure_anim()
        self.update()
        self.selected.emit(i)

    def flash(self, i: int) -> None:
        if 0 <= i < self._n_inputs:
            self._flash_t[i] = 1.0
            self._dip_t[i] = 1.0
            enc = self._encoder_for_input(i)
            if enc and enc[1] in ("cw", "ccw"):
                self._knob_target[enc[0]] += 30.0 if enc[1] == "cw" else -30.0
        lab = self._label(i)
        if lab:
            self.screen_action = lab
        self._ensure_anim()
        self.update()

    # ---- 라벨 ----
    def _label(self, i: int) -> str:
        if i < len(self.labels):
            return self.labels[i]
        for e in self.layout_["encoders"]:
            for k, idx in e["inputs"].items():
                if idx == i:
                    return e.get("labels", {}).get(k, "")
        return ""

    def _summary(self, i: int) -> str:
        return self.summaries[i] if i < len(self.summaries) else ""

    # ---- 좌표 변환 (mm -> px) ----
    def _scale(self) -> tuple[float, float, float]:
        cw, ch = self.layout_["case"]["w"], self.layout_["case"]["h"]
        mx = max(24.0, min(140.0, self.width() * 0.18))
        my = max(40.0, min(64.0, self.height() * 0.11))
        s = max(0.1, min((self.width() - 2 * mx) / cw, (self.height() - 2 * my) / ch))
        ox = (self.width() - cw * s) / 2
        oy = (self.height() - ch * s) / 2
        return s, ox, oy

    def _rect(self, x: float, y: float, w: float, h: float) -> QRectF:
        s, ox, oy = self._scale()
        return QRectF(ox + x * s, oy + y * s, w * s, h * s)

    def _pt(self, x: float, y: float) -> QPointF:
        s, ox, oy = self._scale()
        return QPointF(ox + x * s, oy + y * s)

    def _case(self) -> QRectF:
        c = self.layout_["case"]
        return self._rect(0, 0, c["w"], c["h"])

    def _editable_encoder(self) -> dict | None:
        return next((e for e in self.layout_["encoders"] if not e.get("fixed")), None)

    # ---- 히트 테스트: (입력 번호, 편집 가능 여부) ----
    def _hit(self, pos: QPointF) -> tuple[int, bool] | None:
        for i, k in enumerate(self.layout_["keys"]):
            if self._rect(k["x"], k["y"], k["w"], k["h"]).contains(pos):
                return i, True
        s, _, _ = self._scale()
        for e in self.layout_["encoders"]:
            c = self._pt(e["cx"], e["cy"])
            d = math.hypot(pos.x() - c.x(), pos.y() - c.y()) / s  # mm
            if d <= e["r"] * 0.8:
                return e["inputs"]["press"], not e.get("fixed")
            if d <= e["r"] * 1.6:
                key = "cw" if pos.x() >= c.x() else "ccw"
                return e["inputs"][key], not e.get("fixed")
        return None

    def mouseMoveEvent(self, ev) -> None:
        h = self._hit(ev.position())
        hv = h[0] if h and h[1] else None
        if hv != self.hover:
            self.hover = hv
            self.setCursor(Qt.PointingHandCursor if hv is not None else Qt.ArrowCursor)
            self._ensure_anim()
            self.update()
        if h and not h[1]:
            if not self._fixed_tip or not QToolTip.isVisible():
                QToolTip.showText(ev.globalPosition().toPoint(),
                                  "프로필 전환용 엔코더 (돌리기: 이전/다음, 누르기: 첫 번째 프로필)", self)
                self._fixed_tip = True
        elif self._fixed_tip:
            QToolTip.hideText()
            self._fixed_tip = False

    def leaveEvent(self, ev) -> None:
        if self._fixed_tip:
            QToolTip.hideText()
            self._fixed_tip = False
        if self.hover is not None:
            self.hover = None
            self._ensure_anim()
            self.update()

    def mousePressEvent(self, ev) -> None:
        h = self._hit(ev.position())
        if h and h[1]:
            self.select(h[0])
        elif h:  # 프로필 전환 엔코더: 편집할 수 없다는 것을 바로 알려 준다
            QToolTip.showText(ev.globalPosition().toPoint(),
                              "오른쪽 엔코더는 프로필 전환 전용이라 편집할 수 없습니다.\n"
                              "돌리기: 이전/다음 프로필 · 누르기: 첫 번째 프로필", self)

    # ---- 입력 위치 (글로우 / 핫스팟 / 콜아웃) ----
    def _input_mm(self, i: int) -> QPointF | None:
        keys = self.layout_["keys"]
        if i < len(keys):
            k = keys[i]
            return QPointF(k["x"] + k["w"] / 2.0, k["y"] + k["h"] / 2.0)
        e = self._editable_encoder()
        if not e:
            return None
        ring = e["r"] * 1.35
        if i == e["inputs"]["press"]:
            return QPointF(e["cx"], e["cy"])
        if i == e["inputs"]["ccw"]:
            return QPointF(e["cx"] - ring, e["cy"])
        if i == e["inputs"]["cw"]:
            return QPointF(e["cx"] + ring, e["cy"])
        return None

    def _input_center(self, i: int) -> QPointF | None:
        pt = self._input_mm(i)
        return self._pt(pt.x(), pt.y()) if pt is not None else None

    def _hotspot_pt(self, i: int, s: float) -> QPointF | None:
        keys = self.layout_["keys"]
        if i < len(keys):
            k = keys[i]
            r = self._rect(k["x"], k["y"], k["w"], k["h"])
            top = r.adjusted(1.6 * s, 0.8 * s, -1.6 * s, -2.4 * s)
            return QPointF(top.right() - 2.6 * s, top.top() + 2.6 * s)
        e = self._editable_encoder()
        if not e:
            return None
        ring = e["r"] * 1.35 + 1.8
        if i == e["inputs"]["press"]:
            return self._pt(e["cx"], e["cy"] + e["r"] * 0.62)
        if i == e["inputs"]["ccw"]:
            return self._pt(e["cx"] - ring, e["cy"])
        if i == e["inputs"]["cw"]:
            return self._pt(e["cx"] + ring, e["cy"])
        return None

    def _callout_route(self, i: int) -> tuple[QPointF, str, list] | None:
        """(앵커, 방향, 꺾임점 목록). 방향: left / right / down / up / upright."""
        keys = self.layout_["keys"]
        if i < len(keys):
            k = keys[i]
            col = i % 3
            if col == 0:
                return self._pt(k["x"], k["y"] + k["h"] / 2), "left", []
            if col == 2:
                return self._pt(k["x"] + k["w"], k["y"] + k["h"] / 2), "right", []
            if i >= 3:  # 가운데 아래 키: 바로 아래로
                return self._pt(k["x"] + k["w"] / 2, k["y"] + k["h"]), "down", []
            # 가운데 위 키: 아래 줄 키 사이 틈을 따라 내려간다
            gap_y = k["y"] + k["h"] + 0.5  # 위아래 줄 사이 틈
            return (self._pt(k["x"] + 2.0, k["y"] + k["h"]), "down",
                    [self._pt(k["x"] + 1.0, gap_y), self._pt(k["x"] - 0.55, gap_y)])
        e = self._editable_encoder()
        if not e:
            return None
        ring = e["r"] * 1.35
        if i == e["inputs"]["press"]:
            return self._pt(e["cx"], e["cy"] - e["r"]), "up", []
        if i == e["inputs"]["ccw"]:
            return self._pt(e["cx"] - ring, e["cy"]), "left", []
        if i == e["inputs"]["cw"]:
            a = math.radians(45)
            return self._pt(e["cx"] + ring * math.cos(a), e["cy"] - ring * math.sin(a)), "upright", []
        return None

    # ---- 그리기 ----
    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        s, _, _ = self._scale()
        L = self.layout_
        case = self._case()
        rad = L["case"]["r"] * s

        self._draw_stage(p, case)
        if self.image and not self.image.isNull():
            p.drawPixmap(case.toRect(), self.image)
        else:
            p.setPen(Qt.NoPen)
            for dy, spread, alpha in ((14, 4, 0.18), (7, 2, 0.28), (2, 0, 0.42)):  # 부유 그림자 3겹
                p.setBrush(QColor(0, 0, 0, int(255 * alpha)))
                p.drawRoundedRect(case.adjusted(-spread, dy - spread * 0.3, spread, dy + spread * 0.5),
                                  rad + spread * 0.5, rad + spread * 0.5)
            cg = QLinearGradient(case.topLeft(), case.bottomLeft())
            cg.setColorAt(0.0, QColor("#22252C"))
            cg.setColorAt(1.0, QColor("#16181E"))
            p.setBrush(cg)
            p.setPen(QPen(QColor("#090A0C"), 1.5))
            p.drawRoundedRect(case, rad, rad)
            p.setBrush(Qt.NoBrush)
            rim = QLinearGradient(case.topLeft(), case.bottomLeft())  # 상단 광원 CNC 림
            rim.setColorAt(0.0, QColor(255, 255, 255, 36))
            rim.setColorAt(1.0, QColor(255, 255, 255, 8))
            p.setPen(QPen(rim, 1.0))
            p.drawRoundedRect(case.adjusted(1, 1, -1, -1), rad - 1, rad - 1)

        self._draw_screen(p, s)
        for ei, e in enumerate(L["encoders"]):
            self._draw_encoder(p, s, ei, e)
        for i, k in enumerate(L["keys"]):
            self._draw_key(p, s, i, self._rect(k["x"], k["y"], k["w"], k["h"]))
        for i in range(config.INPUT_COUNT):
            pt = self._hotspot_pt(i, s)
            if pt is not None and i != self.current:  # 선택 입력은 콜아웃 앵커가 대신한다
                self._draw_hotspot(p, pt, False, i == self.hover, bool(self._summary(i)))
        self._draw_callout(p, s, case)
        if self.drag_target is not None:
            self._draw_drop_target(p, s, self.drag_target)
        p.end()

    def _draw_drop_target(self, p: QPainter, s: float, i: int) -> None:
        """드롭 대상: 반투명 시안 오버레이 + 2px 점선."""
        keys = self.layout_["keys"]
        path = QPainterPath()
        if i < len(keys):
            k = keys[i]
            r = self._rect(k["x"], k["y"], k["w"], k["h"]).adjusted(-2, -2, 2, 2)
            path.addRoundedRect(r, 2.2 * s + 2, 2.2 * s + 2)
        else:
            e = self._editable_encoder()
            if not e:
                return
            c = self._pt(e["cx"], e["cy"])
            if i == e["inputs"]["press"]:
                rr = e["r"] * 0.95 * s
                path.addEllipse(c, rr, rr)
            else:  # 회전: 해당 방향 120도 아크만
                ring = e["r"] * 1.35 * s
                start = 120 if i == e["inputs"]["ccw"] else -60
                pen = QPen(QColor(0, 194, 224, 90), 8, Qt.SolidLine, Qt.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                box = QRectF(c.x() - ring, c.y() - ring, 2 * ring, 2 * ring)
                p.drawArc(box, int(start * 16), 120 * 16)
                dash = QPen(C_SEL, 2, Qt.DashLine, Qt.RoundCap)
                dash.setDashPattern([4, 3])
                dash.setDashOffset(-self._drag_phase)
                p.setPen(dash)
                p.drawArc(box, int(start * 16), 120 * 16)
                return
        p.setBrush(QColor(0, 194, 224, 56))
        pen = QPen(C_SEL, 2, Qt.DashLine)
        pen.setDashPattern([4, 3])
        pen.setDashOffset(-self._drag_phase)
        p.setPen(pen)
        p.drawPath(path)

    def _draw_stage(self, p: QPainter, case: QRectF) -> None:
        p.fillRect(self.rect(), C_STAGE)
        p.fillRect(self.rect(), self._dot_brush)  # 24x24 타일 브러시 재사용 (매 프레임 루프 제거)
        center = case.center()
        size = max(case.width(), case.height())
        amb = QRadialGradient(center, size * 0.65)  # 스튜디오 확산광
        for pos, a in ((0.0, 24), (0.25, 14), (0.5, 6), (0.75, 2), (1.0, 0)):
            amb.setColorAt(pos, QColor(255, 255, 255, a))
        p.setPen(Qt.NoPen)
        p.setBrush(amb)
        p.drawRect(self.rect())
        sel_pt = self._pt(self._glow_mm.x(), self._glow_mm.y())  # 선택 입력을 부드럽게 따라가는 시안 언더글로우
        glow = QRadialGradient(sel_pt, size * 0.62)
        glow.setColorAt(0.0, QColor(0, 194, 224, 32))
        glow.setColorAt(0.45, QColor(0, 194, 224, 11))
        glow.setColorAt(1.0, QColor(0, 194, 224, 0))
        p.setBrush(glow)
        p.drawRect(self.rect())

    def _draw_key(self, p: QPainter, s: float, i: int, r: QRectF) -> None:
        fl = self._flash_t[i]
        dip = self._dip_t[i]
        hov_t = self._hover_t[i]
        fl_e = fl * (2.0 - fl)  # ease-out 플래시 강도
        sel = i == self.current
        rad = 2.2 * s
        if fl > 0.02:  # 입력 반응 리플 링 (바깥으로 살짝 퍼지며 소멸)
            spread = 1.5 + (1.0 - fl) * 4.5
            ripple = QPainterPath()
            ripple.addRoundedRect(r.adjusted(-spread, -spread, spread, spread), rad + spread * 0.6, rad + spread * 0.6)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(34, 211, 238, int(135 * fl * fl)), 1.6))
            p.drawPath(ripple)
        if sel:  # 2겹 글로우 링
            ring = QPainterPath()
            ring.addRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), rad + 1, rad + 1)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(0, 194, 224, 51), 5))
            p.drawPath(ring)
            p.setPen(QPen(C_SEL, 1.8))
            p.drawPath(ring)
        p.setPen(Qt.NoPen)  # 스위치 웰 + 측면
        p.setBrush(QColor("#0A0B0E"))
        p.drawRoundedRect(r, rad, rad)
        p.setBrush(QColor("#1A1D23"))
        p.drawRoundedRect(r.adjusted(0.6 * s, 0.6 * s, -0.6 * s, -0.6 * s), rad, rad)
        dy = 1.35 * s * (dip ** 0.75) if dip > 0.0 else 0.0
        top = r.adjusted(1.6 * s, 0.8 * s + dy, -1.6 * s, -2.4 * s + dy)
        if sel:
            c0, c1 = QColor("#2C353D"), QColor("#222A31")
        else:
            c0 = _mix(QColor("#292D35"), QColor("#313640"), hov_t)
            c1 = _mix(QColor("#20232A"), QColor("#262A33"), hov_t)
        if fl_e > 0.0:
            c0 = _mix(c0, QColor("#00C2E0"), fl_e)
            c1 = _mix(c1, QColor("#009EB8"), fl_e)
        g = QLinearGradient(top.topLeft(), top.bottomLeft())
        g.setColorAt(0, c0)
        g.setColorAt(1, c1)
        p.setBrush(g)
        if hov_t > 0.02 and not sel and fl_e < 0.5:
            p.setPen(QPen(QColor(34, 211, 238, int(140 * hov_t * (1.0 - fl_e))), 1.2))
        else:
            p.setPen(Qt.NoPen)
        p.drawRoundedRect(top, rad, rad)
        p.setPen(QPen(QColor(255, 255, 255, int(26 + 34 * fl_e)), 1))  # 상단 엣지 스페큘러
        p.drawLine(QPointF(top.left() + rad, top.top() + 0.5), QPointF(top.right() - rad, top.top() + 0.5))
        text = self.labels[i]
        base_txt = C_TEXT if text else QColor("#4B515C")
        p.setPen(_mix(base_txt, C_ON_ACCENT, fl_e) if fl_e > 0.0 else base_txt)
        p.setFont(QFont("Segoe UI", max(7, int(2.6 * s)), QFont.Bold if fl_e > 0.4 else QFont.DemiBold))
        p.drawText(top, Qt.AlignCenter, text or "-")

    def _arrow(self, p: QPainter, c: QPointF, ring: float, deg: float, ccw: bool, size: float, col: QColor) -> None:
        """아크 끝에 접선 방향 삼각형 화살표."""
        a = math.radians(deg)
        tip = QPointF(c.x() + ring * math.cos(a), c.y() - ring * math.sin(a))
        t = a + (math.pi / 2 if ccw else -math.pi / 2)
        d = QPointF(math.cos(t), -math.sin(t))
        n = QPointF(-d.y(), d.x())
        poly = QPolygonF([tip + d * size, tip - d * size * 0.6 + n * size * 0.8, tip - d * size * 0.6 - n * size * 0.8])
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawPolygon(poly)

    FIXED_OPACITY = 0.38  # 편집할 수 없는 프로필 전환 엔코더는 흐리게

    def _draw_encoder(self, p: QPainter, s: float, ei: int, e: dict) -> None:
        if not e.get("fixed"):
            self._draw_encoder_body(p, s, ei, e)
            return
        p.save()
        p.setOpacity(self.FIXED_OPACITY)
        self._draw_encoder_body(p, s, ei, e)
        p.restore()

    def _draw_encoder_body(self, p: QPainter, s: float, ei: int, e: dict) -> None:
        c = self._pt(e["cx"], e["cy"])
        r = e["r"] * s
        ring = e["r"] * 1.35 * s
        fixed = bool(e.get("fixed"))
        ins = e["inputs"]

        for key, start in (("ccw", 120), ("cw", -60)):
            idx = ins[key]
            fl = self._flash_t[idx] if idx < self._n_inputs else 0.0
            fl_e = fl * (2.0 - fl)
            hov_t = 0.0 if fixed else (self._hover_t[idx] if idx < self._n_inputs else 0.0)
            width = max(1.5, 0.65 * s)
            bold = False
            if fixed:
                base_col = QColor("#363A43")
            elif idx == self.current:
                base_col, width, bold = C_SEL, width + 0.7, True
            else:
                base_col = _mix(QColor("#5A6270"), QColor("#67E8F9"), hov_t)
            flash_col = QColor("#818CF8") if fixed else C_SEL
            col = _mix(base_col, flash_col, fl_e) if fl_e > 0.0 else base_col
            width += 1.1 * fl_e
            p.setPen(QPen(col, width, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(c.x() - ring, c.y() - ring, 2 * ring, 2 * ring), int(start * 16), 120 * 16)
            self._arrow(p, c, ring, start + 120 if key == "ccw" else start, key == "ccw", 1.4 * s, col)
            name = self._label(idx) or "-"
            lab = f"◀ {name}" if key == "ccw" else f"{name} ▶"
            base_lab = col if bold else (QColor("#5A6070") if fixed else _mix(C_SECOND, QColor("#67E8F9"), hov_t))
            lab_col = _mix(base_lab, col, fl_e) if fl_e > 0.0 else base_lab
            p.setPen(lab_col)
            p.setFont(QFont("Segoe UI", max(7, int(2.2 * s)), QFont.DemiBold if (bold or fl_e > 0.3) else QFont.Normal))
            y = c.y() + ring + 1.2 * s
            rect = (QRectF(c.x() - ring - 4.5 * s, y, ring + 2.9 * s, 5 * s) if key == "ccw"
                    else QRectF(c.x() + 1.6 * s, y, ring + 2.9 * s, 5 * s))
            p.drawText(rect, (Qt.AlignRight if key == "ccw" else Qt.AlignLeft) | Qt.AlignVCenter, lab)

        pidx = ins["press"]
        fl = self._flash_t[pidx] if pidx < self._n_inputs else 0.0
        fl_e = fl * (2.0 - fl)
        dip = self._dip_t[pidx] if pidx < self._n_inputs else 0.0
        sel = not fixed and pidx == self.current
        hov_t = 0.0 if fixed else (self._hover_t[pidx] if pidx < self._n_inputs else 0.0)
        if fl > 0.02:  # 노브 누름 리플
            sp = 3.0 + (1.0 - fl) * 4.5
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(34, 211, 238, int(130 * fl * fl)), 1.6))
            p.drawEllipse(c, r + sp, r + sp)
        if sel or hov_t > 0.02:
            p.setBrush(Qt.NoBrush)
            if sel:
                p.setPen(QPen(QColor(0, 194, 224, 51), 5))
                p.drawEllipse(c, r + 3, r + 3)
                p.setPen(QPen(C_SEL, 1.8))
            else:
                p.setPen(QPen(QColor(34, 211, 238, int(140 * hov_t)), 1.2))
            p.drawEllipse(c, r + 3, r + 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0A0B0E"))  # 그림자 링
        p.drawEllipse(c, r + 1, r + 1)
        p.setBrush(QColor("#1B1E24"))  # 아노다이징 바디
        p.drawEllipse(c, r, r)
        p.setPen(QPen(QColor(255, 255, 255, 10), 1))  # 동심원 림
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.92, r * 0.92)
        cap_r = r * (0.82 - 0.03 * (dip ** 0.75))
        rg = QRadialGradient(c - QPointF(0, r * 0.3), r * 0.95)
        k0 = _mix(QColor("#343944"), QColor("#3C4350"), hov_t)
        k1 = QColor("#1F2229")
        if fl_e > 0.0:
            k0 = _mix(k0, QColor("#22D6F2"), fl_e)
            k1 = _mix(k1, QColor("#009EB8"), fl_e)
        rg.setColorAt(0, k0)
        rg.setColorAt(1, k1)
        p.setPen(Qt.NoPen)
        p.setBrush(rg)
        p.drawEllipse(c, cap_r, cap_r)
        p.setPen(QPen(QColor(255, 255, 255, int(20 + 28 * fl_e)), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, cap_r, cap_r)
        # 실제 회전 각도가 반영되는 노브 인디케이터 선 (0도 = 12시)
        ang = math.radians(self._knob_angle[ei] if ei < len(self._knob_angle) else 0.0)
        dx, dy = math.sin(ang), -math.cos(ang)
        p.setPen(QPen(C_SEL if (sel or fl_e > 0.2) else QColor("#C4CAD4"), max(1.5, 0.5 * s), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x() + dx * cap_r * 0.90, c.y() + dy * cap_r * 0.90),
                   QPointF(c.x() + dx * cap_r * 0.56, c.y() + dy * cap_r * 0.56))
        p.setPen(_mix(C_TEXT, C_ON_ACCENT, fl_e) if fl_e > 0.0 else C_TEXT)
        p.setFont(QFont("Segoe UI", max(7, int(2.4 * s)), QFont.DemiBold))
        p.drawText(QRectF(c.x() - r, c.y() - r * 0.3, 2 * r, r * 0.8), Qt.AlignCenter, self._label(pidx) or "-")
        if fixed:  # 편집 불가: 프로필 전환 전용 캡션
            p.setPen(C_MUTED)
            p.setFont(QFont("Segoe UI", max(6, int(1.8 * s)), QFont.DemiBold))
            p.drawText(QRectF(c.x() - r, c.y() - ring - 5.2 * s, 2 * r, 3.5 * s), Qt.AlignCenter, "PROFILE")

    def _draw_screen(self, p: QPainter, s: float) -> None:
        sc = self.layout_["screen"]
        bezel = self._rect(sc["x"], sc["y"], sc["w"], sc["h"])
        p.setPen(QPen(QColor("#262A33"), 1))
        p.setBrush(QColor("#090A0D"))
        p.drawRoundedRect(bezel, 1.5 * s, 1.5 * s)
        v = sc["view"]
        view = self._rect(sc["x"] + v["x"], sc["y"] + v["y"], v["w"], v["h"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#050608"))
        p.drawRect(view)

        k = view.width() / 160.0  # 펌웨어 화면(160x128)을 축소해서 흉내 낸다 (ui.cpp 배치 기준)

        def R(x, y, w, h):
            return QRectF(view.x() + x * k, view.y() + y * k, w * k, h * k)

        # 상단 상태바: 시안 도트 + 프로필명 + HH:MM 시계 + USB/BLE 배지 + 1px 구분선
        p.setPen(Qt.NoPen)
        p.setBrush(C_ACCENT)
        p.drawEllipse(QPointF(view.x() + 5 * k, view.y() + 8 * k), 2 * k, 2 * k)
        p.setFont(QFont("Segoe UI", max(5, int(8.5 * k)), QFont.DemiBold))
        p.setPen(C_TEXT)
        p.drawText(R(10, 0, 74, 16), Qt.AlignLeft | Qt.AlignVCenter, self.screen_profile[:8])
        p.setFont(QFont("Segoe UI", max(5, int(8 * k))))
        p.setPen(C_SECOND)
        p.drawText(R(86, 0, 37, 16), Qt.AlignRight | Qt.AlignVCenter, time.strftime("%H:%M"))
        pill = R(127, 2, 31, 12)
        if self.screen_conn == "BLE":
            pill_bg, pill_fg = QColor("#0B2E1E"), QColor("#4ADE80")
        elif self.screen_conn == "USB":
            pill_bg, pill_fg = QColor("#072430"), QColor("#22D3EE")
        else:
            pill_bg, pill_fg = QColor("#1D2026"), QColor("#666D7A")
        p.setPen(Qt.NoPen)
        p.setBrush(pill_bg)
        p.drawRoundedRect(pill, 3 * k, 3 * k)
        p.setFont(QFont("Segoe UI", max(4, int(6.8 * k)), QFont.Bold))
        p.setPen(pill_fg)
        p.drawText(pill, Qt.AlignCenter, self.screen_conn or "-")
        p.setPen(QPen(QColor("#282C34"), max(0.8, 1.0 * k)))
        p.drawLine(QPointF(view.x(), view.y() + 16 * k), QPointF(view.right(), view.y() + 16 * k))

        small_f = QFont("Segoe UI", max(5, int(8.5 * k)))
        big_f = QFont("Segoe UI")  # 펌웨어: 칸에 들어가면 굵은 큰 글꼴, 길면 작은 글꼴
        big_f.setPixelSize(max(8, int(13 * k)))
        big_f.setWeight(QFont.Bold)
        big_fm = QFontMetricsF(big_f)
        for i in range(6):
            cell = R(2 + (i % 3) * 53, 19 + (i // 3) * 50, 51, 48)  # 펌웨어 ui.cpp와 같은 배치
            icon = self.icons[i] if i < len(self.icons) else None
            fl = self._flash_t[i]
            fl_e = fl * (2.0 - fl)
            if icon is not None:
                p.save()
                clip = QPainterPath()
                clip.addRoundedRect(cell, 4 * k, 4 * k)
                p.setClipPath(clip)
                p.drawImage(cell, icon)
                if fl_e > 0.02:
                    p.fillRect(cell, QColor(0, 194, 224, int(140 * fl_e)))
                p.restore()
                if i == self.current or fl_e > 0.05:  # 밝은 아이콘 위에서도 보이게 어두운 선 + 시안 선
                    p.setBrush(Qt.NoBrush)
                    r = cell.adjusted(0.6, 0.6, -0.6, -0.6)
                    p.setPen(QPen(QColor(0, 0, 0, 170), 2.4))
                    p.drawRoundedRect(r, 4 * k, 4 * k)
                    p.setPen(QPen(C_SEL, 1.4 + 0.6 * fl_e))
                    p.drawRoundedRect(r, 4 * k, 4 * k)
                continue
            p.setPen(QPen(C_SEL, 1.3) if i == self.current else QPen(QColor("#282C34"), max(0.7, 0.8 * k)))
            p.setBrush(_mix(QColor("#16191F"), C_ACCENT, fl_e) if fl_e > 0.0 else QColor("#16191F"))
            p.drawRoundedRect(cell, 4 * k, 4 * k)
            p.setPen(_mix(C_TEXT, C_ON_ACCENT, fl_e) if fl_e > 0.0 else C_TEXT)
            fits = big_fm.horizontalAdvance(self.labels[i]) <= cell.width() - 4 * k
            p.setFont(big_f if fits else small_f)
            p.drawText(cell, Qt.AlignCenter, self.labels[i])

        # 하단: 프로필 페이지 도트 (프로필이 2개 이상일 때)
        active_p, total_p = self.screen_prof_page
        if total_p > 1:
            # 최대 8개만 그린다. 9개 이상이면 현재 프로필이 보이도록 8칸 창을 옮긴다 (펌웨어 ui.cpp와 같은 규칙)
            cnt = min(8, total_p)
            first = min(max(0, active_p - cnt // 2), total_p - cnt)
            sp = 8 * k
            start_x = view.x() + (160 * k - (cnt - 1) * sp) / 2.0
            dy_dot = view.y() + 124 * k
            p.setPen(Qt.NoPen)
            for di in range(cnt):
                is_cur = first + di == active_p
                p.setBrush(C_ACCENT if is_cur else QColor("#363B46"))
                rad_d = (2.0 if is_cur else 1.2) * k
                p.drawEllipse(QPointF(start_x + di * sp, dy_dot), rad_d, rad_d)

    # ---- 핫스팟 & 콜아웃 ----
    def _draw_hotspot(self, p: QPainter, pt: QPointF, active: bool, hover: bool, has_action: bool) -> None:
        p.setPen(Qt.NoPen)
        if active:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(34, 211, 238, 102), 1.2))
            p.drawEllipse(pt, 5.5, 5.5)
            p.setPen(Qt.NoPen)
            p.setBrush(C_SEL)
            p.drawEllipse(pt, 2.8, 2.8)
        elif hover:
            p.setBrush(C_SEL)
            p.drawEllipse(pt, 2.4, 2.4)
        else:
            p.setBrush(QColor(0, 194, 224, 115) if has_action else QColor("#3B404B"))
            p.drawEllipse(pt, 1.9, 1.9)

    def _draw_callout(self, p: QPainter, s: float, case: QRectF) -> None:
        i = self.current
        route = self._callout_route(i)
        if route is None:
            return
        anchor, direction, elbows = route
        tag = config.INPUT_NAMES[i] if i < len(config.INPUT_NAMES) else f"IN{i}"
        name = self._label(i) or "-"
        summary = self._summary(i)
        if len(summary) > 18:
            summary = summary[:17] + "…"

        mono = ["Cascadia Mono", "Consolas", "Malgun Gothic"]
        sans = ["Segoe UI", "Malgun Gothic"]
        f_tag = QFont("Cascadia Mono")
        f_tag.setFamilies(mono)
        f_tag.setPointSizeF(8.5)
        f_tag.setWeight(QFont.DemiBold)
        f_name = QFont("Segoe UI", 9, QFont.DemiBold)
        f_name.setFamilies(sans)
        f_sum = QFont("Segoe UI")
        f_sum.setFamilies(sans if any(ord(ch) > 127 for ch in summary) else mono)  # 한글은 산세리프
        f_sum.setPointSizeF(8.5)
        m_tag, m_name, m_sum = QFontMetricsF(f_tag), QFontMetricsF(f_name), QFontMetricsF(f_sum)
        line1 = m_tag.horizontalAdvance(tag + "  ") + m_name.horizontalAdvance(name)
        w = max(line1, m_sum.horizontalAdvance(summary) if summary else 0) + 20
        h = 44.0 if summary else 26.0

        gap = 12.0
        bounds = QRectF(6, 6, self.width() - 12, self.height() - 12)
        is_key = i < len(self.layout_["keys"])
        # 측면 공간이 조금 모자라면 박스를 줄여(글자 말줄임) 같은 줄에 두고,
        # 아주 좁을 때만 케이스 바깥으로 짧게 빠진 뒤 위/아래로 꺾는다
        MIN_W = w - 12.0  # 이름이 잘리지 않을 정도까지만 줄인다
        if direction == "left":
            avail = case.left() - gap - bounds.left()
            if MIN_W <= avail < w:
                w = avail
        elif direction == "right":
            avail = bounds.right() - case.right() - gap
            if MIN_W <= avail < w:
                w = avail
        if direction == "left" and case.left() - gap - w < bounds.left():
            direction = "left-down" if is_key else "left-up"
        if direction == "right" and case.right() + gap + w > bounds.right():
            direction = "right-up" if i < 3 else "right-down"

        pts = [anchor, *elbows]
        if direction in ("left-down", "left-up", "right-down", "right-up"):
            x = case.left() - 10 if direction.startswith("left") else case.right() + 10
            pts.append(QPointF(x, anchor.y()))
            direction = "down" if direction.endswith("down") else "up"
            anchor_x = x
        else:
            anchor_x = pts[-1].x()
        if direction == "left":
            end = QPointF(case.left() - gap, anchor.y())
            box = QRectF(end.x() - w, end.y() - h / 2, w, h)
        elif direction == "right":
            end = QPointF(case.right() + gap, anchor.y())
            box = QRectF(end.x(), end.y() - h / 2, w, h)
        elif direction == "down":
            end = QPointF(anchor_x, case.bottom() + gap)
            box = QRectF(end.x() - w / 2, end.y(), w, h)
        else:  # up / upright
            if direction == "upright":
                d = 2.0 * s
                pts.append(QPointF(anchor.x() + d, anchor.y() - d))
            x = pts[-1].x()
            end = QPointF(x, case.top() - gap)
            box = QRectF(end.x() - w / 2, end.y() - h, w, h)
        pts.append(end)

        # 화면 안으로 클램프 (선 끝도 박스 가장자리에 맞춘다)
        dx = max(bounds.left() - box.left(), 0) - max(box.right() - bounds.right(), 0)
        dy = max(bounds.top() - box.top(), 0) - max(box.bottom() - bounds.bottom(), 0)
        box.translate(dx, dy)
        if direction in ("down",) and dy:
            pts[-1] = QPointF(pts[-1].x(), box.top())
        if direction in ("up", "upright") and dy:
            pts[-1] = QPointF(pts[-1].x(), box.bottom())

        # 진입 페이드 + 미세 슬라이드 (ease-out cubic)
        ct = 1.0 - (1.0 - self._callout_t) ** 3
        slide = (1.0 - ct) * 5.0
        if slide > 0.05:
            if direction == "left":
                box.translate(slide, 0)
            elif direction == "right":
                box.translate(-slide, 0)
            elif direction == "down":
                box.translate(0, -slide)
            else:
                box.translate(0, slide)

        p.save()
        if ct < 0.999:
            p.setOpacity(0.25 + 0.75 * ct)

        p.setPen(QPen(C_ACCENT, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF(pts))
        p.setBrush(Qt.NoBrush)  # 앵커: 헤일로 + 중심점
        p.setPen(QPen(QColor(34, 211, 238, 102), 1.2))
        p.drawEllipse(anchor, 5.5, 5.5)
        p.setBrush(C_SEL)
        p.setPen(QPen(C_STAGE, 1.2))
        p.drawEllipse(anchor, 3.0, 3.0)

        p.setBrush(QColor("#16191F"))
        p.setPen(QPen(QColor(0, 194, 224, 115), 1.0))
        p.drawRoundedRect(box, 7.0, 7.0)
        inner = box.adjusted(10, 6, -10, -6) if summary else box.adjusted(10, 4, -10, -4)
        top_r = QRectF(inner.x(), inner.y(), inner.width(), 17 if summary else inner.height())
        p.setFont(f_tag)
        p.setPen(C_SEL)
        p.drawText(top_r, Qt.AlignLeft | Qt.AlignVCenter, tag)
        p.setFont(f_name)
        p.setPen(C_TEXT)
        name_r = top_r.adjusted(m_tag.horizontalAdvance(tag + "  "), 0, 0, 0)
        p.drawText(name_r, Qt.AlignLeft | Qt.AlignVCenter,
                   m_name.elidedText(name, Qt.ElideRight, max(0.0, name_r.width())))
        if summary:
            p.setFont(f_sum)
            p.setPen(C_SECOND)
            p.drawText(QRectF(inner.x(), inner.y() + 17, inner.width(), inner.height() - 17),
                       Qt.AlignLeft | Qt.AlignVCenter, m_sum.elidedText(summary, Qt.ElideRight, inner.width()))
        p.restore()
