"""기본 타이틀바 없는 창: 헤더 드래그 이동, 가장자리 리사이즈, 창 버튼 (docs/ui-design-spec-v2.md 2~3장)."""

from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QFrame, QTabBar, QWidget

EDGE = 6  # 리사이즈 히트 영역(px)


class WindowButton(QAbstractButton):
    """kind: 'min' | 'max' | 'restore' | 'close'. 46x40, 10px 선 아이콘."""

    TIPS = {"min": "최소화", "max": "최대화", "restore": "이전 크기로 복원", "close": "트레이로 숨기기"}

    def __init__(self, kind: str, parent=None) -> None:
        super().__init__(parent)
        self._hover = False
        self.setFixedSize(46, 40)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.ArrowCursor)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self.setToolTip(self.TIPS[kind])
        self.update()

    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        close = self.kind == "close"
        active = self._hover or self.isDown()
        if self.isDown():
            p.fillRect(self.rect(), QColor("#B80D1B" if close else "#2E323C"))
        elif self._hover:
            p.fillRect(self.rect(), QColor("#E81123" if close else "#252830"))
        fg = QColor("#FFFFFF") if (close and active) else QColor("#F2F4F7") if active else QColor("#9CA3AF")
        cx, cy = self.width() / 2.0, self.height() / 2.0
        pen = QPen(fg, 1.0, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if self.kind == "min":
            y = int(cy) + 0.5
            p.drawLine(QPointF(cx - 5, y), QPointF(cx + 5, y))
        elif self.kind == "max":
            p.drawRect(QRectF(int(cx - 5) + 0.5, int(cy - 5) + 0.5, 9.0, 9.0))
        elif self.kind == "restore":
            p.drawRect(QRectF(int(cx - 5) + 0.5, int(cy - 3) + 0.5, 7.0, 7.0))
            x0, y0 = int(cx - 3) + 0.5, int(cy - 5) + 0.5
            p.drawPolyline([QPointF(x0, y0 + 2), QPointF(x0, y0), QPointF(x0 + 7, y0),
                            QPointF(x0 + 7, y0 + 7), QPointF(x0 + 5, y0 + 7)])
        else:
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(fg, 1.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
            p.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))
        p.end()


def toggle_maximize(w: QWidget) -> None:
    w.showNormal() if w.isMaximized() else w.showMaximized()


class TitleBar(QFrame):
    """빈 곳(라벨 포함)을 드래그하면 창 이동, 더블클릭하면 최대화/복원."""

    def _draggable(self, e) -> bool:
        child = self.childAt(e.position().toPoint())
        return not isinstance(child, (QAbstractButton, QTabBar))

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton and self._draggable(e) and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.LeftButton and self._draggable(e):
            toggle_maximize(self.window())
            e.accept()
            return
        super().mouseDoubleClickEvent(e)


class EdgeResizer(QObject):
    """프레임 없는 창의 가장자리 리사이즈. 앱 전역 이벤트 필터로 자식 위젯 위에서도 동작."""

    @staticmethod
    def _cursor_for(edges):
        l, r = bool(edges & Qt.LeftEdge), bool(edges & Qt.RightEdge)
        t, b = bool(edges & Qt.TopEdge), bool(edges & Qt.BottomEdge)
        if (l and t) or (r and b):
            return Qt.SizeFDiagCursor
        if (r and t) or (l and b):
            return Qt.SizeBDiagCursor
        if l or r:
            return Qt.SizeHorCursor
        if t or b:
            return Qt.SizeVerCursor
        return None

    def __init__(self, win: QWidget) -> None:
        super().__init__(win)
        self.win = win
        self.overriding = False
        QApplication.instance().installEventFilter(self)

    def _edges(self, gpos):
        e = Qt.Edges()
        if self.win.isMaximized() or not self.win.isVisible():
            return e
        p = self.win.mapFromGlobal(gpos)
        w, h = self.win.width(), self.win.height()
        if not (0 <= p.x() < w and 0 <= p.y() < h):
            return e
        if p.x() < EDGE:
            e |= Qt.LeftEdge
        elif p.x() >= w - EDGE:
            e |= Qt.RightEdge
        if p.y() < EDGE:
            e |= Qt.TopEdge
        elif p.y() >= h - EDGE:
            e |= Qt.BottomEdge
        return e

    def _set_cursor(self, edges) -> None:
        cur = self._cursor_for(edges) if edges is not None else None
        if cur is not None:
            if self.overriding:
                QApplication.changeOverrideCursor(QCursor(cur))
            else:
                QApplication.setOverrideCursor(QCursor(cur))
                self.overriding = True
        elif self.overriding:
            QApplication.restoreOverrideCursor()
            self.overriding = False

    def eventFilter(self, obj, ev) -> bool:
        t = ev.type()
        if t not in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.Leave):
            return False
        if not isinstance(obj, QWidget) or not obj.isWidgetType() or obj.window() is not self.win:
            return False
        if t == QEvent.Leave:
            if obj is self.win:
                self._set_cursor(None)
            return False
        if t == QEvent.MouseMove and QApplication.mouseButtons() != Qt.NoButton:
            return False
        edges = self._edges(QCursor.pos())
        if t == QEvent.MouseButtonPress:
            if edges and ev.button() == Qt.LeftButton and self.win.windowHandle():
                self._set_cursor(None)
                self.win.windowHandle().startSystemResize(edges)
                return True
            return False
        self._set_cursor(edges)
        return False


def apply_win11_frame(w: QWidget, border: str = "#262930") -> bool:
    """Windows 11: 둥근 모서리 + DWM 1px 외곽선. 성공하면 True (Win10 등에선 False)."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 22000:
        return False
    try:
        import ctypes
        hwnd = int(w.winId())
        dwm = ctypes.windll.dwmapi
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        if dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref)) != 0:
            return False
        c = QColor(border)
        colorref = ctypes.c_uint(c.red() | (c.green() << 8) | (c.blue() << 16))
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(colorref), ctypes.sizeof(colorref))
        return True
    except Exception:
        return False
