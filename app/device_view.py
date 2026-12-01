"""완성품 모양의 매크로 패드 그래픽. 키/엔코더를 클릭해 선택하고, 실제 입력을 눌림으로 표시한다.

배치는 device_layout.json(mm 단위)에서 읽는다. image가 지정되면 케이스 그림 대신 그 이미지를 그린다.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import config

LAYOUT_PATH = Path(__file__).with_name("device_layout.json")

C_CASE = QColor("#2b2f36")
C_CASE_EDGE = QColor("#1b1e23")
C_KEY = QColor("#e9ebee")
C_KEY_SIDE = QColor("#b9bdc4")
C_KEY_TEXT = QColor("#1f2328")
C_ACCENT = QColor("#0ea5e9")
C_PRESSED = QColor("#0e7490")
C_IDLE_ARROW = QColor("#9ca3af")
C_FIXED_ARROW = QColor("#a78bfa")  # 프로필 엔코더 (편집 불가)
C_KNOB = QColor("#4b5563")
C_KNOB_TOP = QColor("#6b7280")
T_CELL = QColor("#202020")
T_TEXT = QColor("white")
T_DIM = QColor("#808080")


def load_layout() -> dict:
    with LAYOUT_PATH.open(encoding="utf-8") as f:
        return json.load(f)


class DeviceView(QWidget):
    selected = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.layout_ = load_layout()
        img = self.layout_.get("image")
        self.image = QPixmap(str(LAYOUT_PATH.parent / img)) if img else None
        self.labels = [""] * config.INPUT_COUNT
        self.current = 0
        self.hover: int | None = None
        self.pressed: set[int] = set()
        self.screen_profile = "Default"
        self.screen_conn = "USB"
        self.screen_action = "Ready"
        self.setMouseTracking(True)
        self.setMinimumSize(420, 340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # ---- 외부 API ----
    def set_labels(self, labels: list[str]) -> None:
        self.labels = list(labels)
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

    # ---- 좌표 변환 (mm -> px) ----
    def _scale(self) -> tuple[float, float, float]:
        cw, ch = self.layout_["case"]["w"], self.layout_["case"]["h"]
        margin = 16
        s = min((self.width() - 2 * margin) / cw, (self.height() - 2 * margin) / ch)
        ox = (self.width() - cw * s) / 2
        oy = (self.height() - ch * s) / 2
        return s, ox, oy

    def _rect(self, x: float, y: float, w: float, h: float) -> QRectF:
        s, ox, oy = self._scale()
        return QRectF(ox + x * s, oy + y * s, w * s, h * s)

    def _pt(self, x: float, y: float) -> QPointF:
        s, ox, oy = self._scale()
        return QPointF(ox + x * s, oy + y * s)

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

    # ---- 그리기 ----
    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        s, _, _ = self._scale()
        L = self.layout_
        case = self._rect(0, 0, L["case"]["w"], L["case"]["h"])

        if self.image and not self.image.isNull():
            p.drawPixmap(case.toRect(), self.image)
        else:
            p.setPen(QPen(C_CASE_EDGE, 2))
            p.setBrush(C_CASE)
            p.drawRoundedRect(case, L["case"]["r"] * s, L["case"]["r"] * s)

        self._draw_screen(p, s)
        for e in L["encoders"]:
            self._draw_encoder(p, s, e)
        for i, k in enumerate(L["keys"]):
            self._draw_key(p, s, i, self._rect(k["x"], k["y"], k["w"], k["h"]))
        p.end()

    def _outline(self, p: QPainter, i: int, path: QPainterPath) -> None:
        if i == self.current:
            p.setPen(QPen(C_ACCENT, 3))
        elif i == self.hover:
            p.setPen(QPen(C_ACCENT.lighter(140), 2, Qt.DashLine))
        else:
            return
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def _draw_key(self, p: QPainter, s: float, i: int, r: QRectF) -> None:
        down = i in self.pressed
        rad = 2.2 * s
        p.setPen(Qt.NoPen)
        p.setBrush(C_KEY_SIDE)
        p.drawRoundedRect(r, rad, rad)
        top = r.adjusted(1.6 * s, (1.6 if down else 0.8) * s, -1.6 * s, (-1.2 if down else -2.4) * s)
        p.setBrush(C_PRESSED if down else C_KEY)
        p.drawRoundedRect(top, rad, rad)
        p.setPen(QColor("white") if down else C_KEY_TEXT)
        p.setFont(QFont("Segoe UI", max(7, int(2.6 * s)), QFont.DemiBold))
        p.drawText(top, Qt.AlignCenter, self.labels[i] or "-")
        path = QPainterPath()
        path.addRoundedRect(r.adjusted(-1, -1, 1, 1), rad, rad)
        self._outline(p, i, path)

    def _draw_encoder(self, p: QPainter, s: float, e: dict) -> None:
        c = self._pt(e["cx"], e["cy"])
        r = e["r"] * s
        ring = e["r"] * 1.35 * s
        fixed = bool(e.get("fixed"))
        ins = e["inputs"]

        # 회전 방향 화살표 (왼쪽 = 반시계, 오른쪽 = 시계)
        for key, start in (("ccw", 120), ("cw", -60)):
            idx = ins[key]
            if idx in self.pressed:
                col = C_PRESSED
            elif not fixed and idx in (self.current, self.hover):
                col = C_ACCENT
            else:
                col = C_FIXED_ARROW if fixed else C_IDLE_ARROW
            p.setPen(QPen(col, max(2.0, 0.9 * s), Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(c.x() - ring, c.y() - ring, 2 * ring, 2 * ring), int(start * 16), 120 * 16)
            end_deg = math.radians(start + 120 if key == "ccw" else start)
            tip = QPointF(c.x() + ring * math.cos(end_deg), c.y() - ring * math.sin(end_deg))
            p.setBrush(col)
            p.setPen(Qt.NoPen)
            p.drawEllipse(tip, 1.1 * s, 1.1 * s)
            # 이름은 노브 아래 좌(반시계) / 우(시계)
            name = self._label(idx) or "-"
            lab = f"◀ {name}" if key == "ccw" else f"{name} ▶"
            p.setPen(col)
            p.setFont(QFont("Segoe UI", max(7, int(2.2 * s))))
            y = c.y() + ring + 0.8 * s
            rect = (QRectF(c.x() - ring - 4 * s, y, ring + 3.2 * s, 5 * s) if key == "ccw"
                    else QRectF(c.x() + 0.8 * s, y, ring + 3.2 * s, 5 * s))
            p.drawText(rect, (Qt.AlignRight if key == "ccw" else Qt.AlignLeft) | Qt.AlignVCenter, lab)

        # 노브
        down = ins["press"] in self.pressed
        p.setPen(QPen(C_CASE_EDGE, 1.5))
        p.setBrush(C_KNOB)
        p.drawEllipse(c, r, r)
        p.setBrush(C_PRESSED if down else C_KNOB_TOP)
        p.drawEllipse(c, r * 0.82, r * 0.82)
        p.setPen(QPen(QColor("#d1d5db"), max(1.5, 0.5 * s)))  # 표시선
        p.drawLine(QPointF(c.x(), c.y() - r * 0.75), QPointF(c.x(), c.y() - r * 0.45))
        p.setPen(QColor("white"))
        p.setFont(QFont("Segoe UI", max(7, int(2.4 * s)), QFont.DemiBold))
        p.drawText(QRectF(c.x() - r, c.y() - r * 0.3, 2 * r, r * 0.8), Qt.AlignCenter,
                   self._label(ins["press"]) or "-")
        if not fixed:
            path = QPainterPath()
            path.addEllipse(c, r + 2, r + 2)
            self._outline(p, ins["press"], path)

    def _draw_screen(self, p: QPainter, s: float) -> None:
        sc = self.layout_["screen"]
        bezel = self._rect(sc["x"], sc["y"], sc["w"], sc["h"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#111318"))
        p.drawRoundedRect(bezel, 1.5 * s, 1.5 * s)
        v = sc["view"]
        view = self._rect(sc["x"] + v["x"], sc["y"] + v["y"], v["w"], v["h"])
        p.setBrush(QColor("black"))
        p.drawRect(view)

        # 펌웨어 화면(160x128)을 축소해서 흉내 낸다 (ui.cpp 배치 기준)
        k = view.width() / 160.0

        def R(x, y, w, h):
            return QRectF(view.x() + x * k, view.y() + y * k, w * k, h * k)

        p.setFont(QFont("Segoe UI", max(5, int(9 * k))))
        p.setPen(T_TEXT)
        p.drawText(R(2, 0, 94, 16), Qt.AlignLeft | Qt.AlignVCenter, self.screen_profile[:11])
        p.setPen(QColor("#22c55e") if self.screen_conn == "BLE" else QColor("#f59e0b"))
        p.drawText(R(96, 0, 62, 16), Qt.AlignRight | Qt.AlignVCenter, self.screen_conn)
        for i in range(6):
            cell = R(2 + (i % 3) * 53, 18 + (i // 3) * 40, 51, 38)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#03787c") if i in self.pressed else T_CELL)
            p.drawRoundedRect(cell, 4 * k, 4 * k)
            p.setPen(T_TEXT)
            p.drawText(cell, Qt.AlignCenter, self.labels[i])
        p.setPen(T_DIM)
        p.setFont(QFont("Segoe UI", max(6, int(13 * k))))
        p.drawText(R(0, 102, 160, 26), Qt.AlignCenter, self.screen_action)
