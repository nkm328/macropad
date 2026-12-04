"""완성품 모양의 매크로 패드 그래픽. 키/엔코더를 클릭해 선택하고, 실제 입력을 눌림으로 표시한다.

배치는 device_layout.json(mm 단위)에서 읽는다. image가 지정되면 케이스 그림 대신 그 이미지를 그린다.
스타일: docs/ui-design-spec-v2.md 5장 (무대 글로우, 흑연 케이스, 핫스팟 도트, 선택 입력 콜아웃).
"""

from __future__ import annotations

import json
import math

from .library import MIME
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QPolygonF, QRadialGradient)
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
        self.pressed: set[int] = set()
        self.drag_target: int | None = None  # 라이브러리에서 끌고 있는 동안 놓을 입력
        self.screen_profile = "Default"
        self.screen_conn = "USB"
        self.screen_action = "Ready"
        self.icons: list = [None] * 6  # TFT 칸 사용자 지정 아이콘 (QImage)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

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
                   action: str | None = None) -> None:
        if profile is not None:
            self.screen_profile = profile
        if conn is not None:
            self.screen_conn = conn
        if action is not None:
            self.screen_action = action
        self.update()

    def select(self, i: int) -> None:
        self.current = i
        self.update()
        self.selected.emit(i)

    def flash(self, i: int) -> None:
        self.pressed.add(i)
        lab = self._label(i)
        if lab:
            self.screen_action = lab
        self.update()
        QTimer.singleShot(180, lambda: (self.pressed.discard(i), self.update()))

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
            self.update()
        if h and not h[1]:
            QToolTip.showText(ev.globalPosition().toPoint(),
                              "프로필 전환용 엔코더 (돌리기: 이전/다음, 누르기: 첫 번째 프로필)", self)

    def leaveEvent(self, ev) -> None:
        self.hover = None
        self.update()

    def mousePressEvent(self, ev) -> None:
        h = self._hit(ev.position())
        if h and h[1]:
            self.select(h[0])

    # ---- 입력 위치 (글로우 / 핫스팟 / 콜아웃) ----
    def _input_center(self, i: int) -> QPointF | None:
        keys = self.layout_["keys"]
        if i < len(keys):
            k = keys[i]
            return self._rect(k["x"], k["y"], k["w"], k["h"]).center()
        e = self._editable_encoder()
        if not e:
            return None
        ring = e["r"] * 1.35
        if i == e["inputs"]["press"]:
            return self._pt(e["cx"], e["cy"])
        if i == e["inputs"]["ccw"]:
            return self._pt(e["cx"] - ring, e["cy"])
        if i == e["inputs"]["cw"]:
            return self._pt(e["cx"] + ring, e["cy"])
        return None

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
        for e in L["encoders"]:
            self._draw_encoder(p, s, e)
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
                p.setPen(dash)
                p.drawArc(box, int(start * 16), 120 * 16)
                return
        p.setBrush(QColor(0, 194, 224, 56))
        pen = QPen(C_SEL, 2, Qt.DashLine)
        pen.setDashPattern([4, 3])
        p.setPen(pen)
        p.drawPath(path)

    def _draw_stage(self, p: QPainter, case: QRectF) -> None:
        p.fillRect(self.rect(), C_STAGE)
        p.setPen(Qt.NoPen)  # 미세 도트 그리드 (글로우 밴딩을 흐리고 스튜디오 질감)
        p.setBrush(QColor(255, 255, 255, 7))
        step = 24
        for y in range(step // 2, self.height(), step):
            for x in range(step // 2, self.width(), step):
                p.drawEllipse(QPointF(x, y), 0.8, 0.8)
        center = case.center()
        size = max(case.width(), case.height())
        amb = QRadialGradient(center, size * 0.65)  # 스튜디오 확산광
        for pos, a in ((0.0, 24), (0.25, 14), (0.5, 6), (0.75, 2), (1.0, 0)):
            amb.setColorAt(pos, QColor(255, 255, 255, a))
        p.setPen(Qt.NoPen)
        p.setBrush(amb)
        p.drawRect(self.rect())
        sel_pt = self._input_center(self.current) or center  # 선택 입력 쪽 시안 언더글로우
        glow = QRadialGradient(sel_pt, size * 0.62)
        glow.setColorAt(0.0, QColor(0, 194, 224, 30))
        glow.setColorAt(0.45, QColor(0, 194, 224, 10))
        glow.setColorAt(1.0, QColor(0, 194, 224, 0))
        p.setBrush(glow)
        p.drawRect(self.rect())

    def _draw_key(self, p: QPainter, s: float, i: int, r: QRectF) -> None:
        down = i in self.pressed
        sel, hov = i == self.current, i == self.hover
        rad = 2.2 * s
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
        dy = 1.2 * s if down else 0
        top = r.adjusted(1.6 * s, 0.8 * s + dy, -1.6 * s, -2.4 * s + dy)
        g = QLinearGradient(top.topLeft(), top.bottomLeft())
        if down:
            g.setColorAt(0, QColor("#00C2E0"))
            g.setColorAt(1, QColor("#009EB8"))
        elif sel:
            g.setColorAt(0, QColor("#2C353D"))
            g.setColorAt(1, QColor("#222A31"))
        elif hov:
            g.setColorAt(0, QColor("#313640"))
            g.setColorAt(1, QColor("#262A33"))
        else:
            g.setColorAt(0, QColor("#292D35"))
            g.setColorAt(1, QColor("#20232A"))
        p.setBrush(g)
        p.setPen(QPen(QColor(34, 211, 238, 140), 1.2) if hov and not sel and not down else Qt.NoPen)
        p.drawRoundedRect(top, rad, rad)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))  # 상단 엣지 스페큘러
        p.drawLine(QPointF(top.left() + rad, top.top() + 0.5), QPointF(top.right() - rad, top.top() + 0.5))
        text = self.labels[i]
        p.setPen(C_ON_ACCENT if down else (C_TEXT if text else QColor("#4B515C")))
        p.setFont(QFont("Segoe UI", max(7, int(2.6 * s)), QFont.Bold if down else QFont.DemiBold))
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

    def _draw_encoder(self, p: QPainter, s: float, e: dict) -> None:
        c = self._pt(e["cx"], e["cy"])
        r = e["r"] * s
        ring = e["r"] * 1.35 * s
        fixed = bool(e.get("fixed"))
        ins = e["inputs"]

        for key, start in (("ccw", 120), ("cw", -60)):
            idx = ins[key]
            width = max(1.5, 0.65 * s)
            bold = False
            if idx in self.pressed:
                col = QColor("#818CF8") if fixed else C_ACCENT
            elif fixed:
                col = QColor("#363A43")
            elif idx == self.current:
                col, width, bold = C_SEL, width + 0.7, True
            elif idx == self.hover:
                col = QColor("#67E8F9")
            else:
                col = QColor("#5A6270")
            p.setPen(QPen(col, width, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(c.x() - ring, c.y() - ring, 2 * ring, 2 * ring), int(start * 16), 120 * 16)
            self._arrow(p, c, ring, start + 120 if key == "ccw" else start, key == "ccw", 1.4 * s, col)
            name = self._label(idx) or "-"
            lab = f"◀ {name}" if key == "ccw" else f"{name} ▶"
            lab_col = col if (bold or idx in self.pressed) else (QColor("#5A6070") if fixed else C_SECOND)
            p.setPen(lab_col)
            p.setFont(QFont("Segoe UI", max(7, int(2.2 * s)), QFont.DemiBold if bold else QFont.Normal))
            y = c.y() + ring + 1.2 * s
            rect = (QRectF(c.x() - ring - 4.5 * s, y, ring + 2.9 * s, 5 * s) if key == "ccw"
                    else QRectF(c.x() + 1.6 * s, y, ring + 2.9 * s, 5 * s))
            p.drawText(rect, (Qt.AlignRight if key == "ccw" else Qt.AlignLeft) | Qt.AlignVCenter, lab)

        pidx = ins["press"]
        down = pidx in self.pressed
        sel = not fixed and pidx == self.current
        hov = not fixed and pidx == self.hover
        if sel or hov:
            p.setBrush(Qt.NoBrush)
            if sel:
                p.setPen(QPen(QColor(0, 194, 224, 51), 5))
                p.drawEllipse(c, r + 3, r + 3)
            p.setPen(QPen(C_SEL if sel else QColor(34, 211, 238, 140), 1.8 if sel else 1.2))
            p.drawEllipse(c, r + 3, r + 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0A0B0E"))  # 그림자 링
        p.drawEllipse(c, r + 1, r + 1)
        p.setBrush(QColor("#1B1E24"))  # 아노다이징 바디
        p.drawEllipse(c, r, r)
        p.setPen(QPen(QColor(255, 255, 255, 10), 1))  # 동심원 림
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.92, r * 0.92)
        rg = QRadialGradient(c - QPointF(0, r * 0.3), r * 0.95)
        if down:
            rg.setColorAt(0, QColor("#22D6F2"))
            rg.setColorAt(1, QColor("#009EB8"))
        else:
            rg.setColorAt(0, QColor("#3A404C" if hov else "#343944"))
            rg.setColorAt(1, QColor("#1F2229"))
        p.setPen(Qt.NoPen)
        p.setBrush(rg)
        p.drawEllipse(c, r * 0.82, r * 0.82)
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.82, r * 0.82)
        p.setPen(QPen(C_SEL if sel else QColor("#C4CAD4"), max(1.5, 0.5 * s), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x(), c.y() - r * 0.74), QPointF(c.x(), c.y() - r * 0.46))
        p.setPen(C_ON_ACCENT if down else C_TEXT)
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

        p.setFont(QFont("Segoe UI", max(5, int(9 * k))))
        p.setPen(C_TEXT)
        p.drawText(R(2, 0, 94, 16), Qt.AlignLeft | Qt.AlignVCenter, self.screen_profile[:11])
        conn_col = {"BLE": "#4ADE80", "USB": "#22D3EE"}.get(self.screen_conn, "#666D7A")
        p.setPen(QColor(conn_col))
        p.drawText(R(96, 0, 62, 16), Qt.AlignRight | Qt.AlignVCenter, self.screen_conn or "-")
        for i in range(6):
            cell = R(2 + (i % 3) * 53, 18 + (i // 3) * 40, 51, 38)
            icon = self.icons[i] if i < len(self.icons) else None
            if icon is not None and i not in self.pressed:
                p.save()
                clip = QPainterPath()
                clip.addRoundedRect(cell, 4 * k, 4 * k)
                p.setClipPath(clip)
                p.drawImage(cell, icon)
                p.restore()
                if i == self.current:  # 밝은 아이콘 위에서도 보이게 어두운 선 + 시안 선
                    p.setBrush(Qt.NoBrush)
                    r = cell.adjusted(0.6, 0.6, -0.6, -0.6)
                    p.setPen(QPen(QColor(0, 0, 0, 170), 2.4))
                    p.drawRoundedRect(r, 4 * k, 4 * k)
                    p.setPen(QPen(C_SEL, 1.4))
                    p.drawRoundedRect(r, 4 * k, 4 * k)
                continue
            p.setPen(QPen(C_SEL, 1.3) if i == self.current else Qt.NoPen)
            p.setBrush(C_ACCENT if i in self.pressed else QColor("#16191F"))
            p.drawRoundedRect(cell, 4 * k, 4 * k)
            p.setPen(C_ON_ACCENT if i in self.pressed else C_TEXT)
            p.drawText(cell, Qt.AlignCenter, self.labels[i])
        p.setPen(C_MUTED)
        p.setFont(QFont("Segoe UI", max(6, int(13 * k))))
        p.drawText(R(0, 102, 160, 26), Qt.AlignCenter, self.screen_action)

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
