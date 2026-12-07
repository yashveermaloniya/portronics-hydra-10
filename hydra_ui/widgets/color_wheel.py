"""Round HSV colour wheel with a value bar."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

_MAX_DIAMETER = 190.0
_BAR_GAP = 12.0
_BAR_HEIGHT = 12.0
_MARGIN_X = 8.0   # accommodates 6.8 px marker radius at x=0 and x=width
_MARGIN_TOP = 4.0
_MARGIN_BOT = 4.0


class ColorWheel(QWidget):
    colorChanged = Signal(QColor)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.h = 187.0
        self.s = 1.0
        self.v = 1.0
        self._sync = False
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setSizePolicy(policy)
        self.setMinimumSize(140, 158)
        self.setMaximumSize(int(_MAX_DIAMETER + 2 * _MARGIN_X),
                            int(_MAX_DIAMETER + _BAR_GAP + _BAR_HEIGHT + _MARGIN_TOP + _MARGIN_BOT))
        self.setCursor(Qt.PointingHandCursor)

    # -- sizing -----------------------------------------------------------
    def sizeHint(self) -> QSize:
        return QSize(
            int(_MAX_DIAMETER + 2 * _MARGIN_X),
            int(_MAX_DIAMETER + _BAR_GAP + _BAR_HEIGHT + _MARGIN_TOP + _MARGIN_BOT),
        )

    def minimumSizeHint(self) -> QSize:
        return QSize(140, 158)

    # -- public -----------------------------------------------------------
    def color(self) -> QColor:
        return QColor.fromHsvF(
            (self.h % 360.0) / 360.0,
            max(0.0, min(1.0, self.s)),
            max(0.0, min(1.0, self.v)),
        )

    def set_color(self, color: QColor):
        if not color.isValid():
            return
        h, s, v, _ = color.getHsvF()
        self._sync = True
        if h >= 0.0:
            self.h = float(h * 360.0)
        self.s = max(0.0, min(1.0, float(s)))
        self.v = max(0.0, min(1.0, float(v)))
        self._sync = False
        self.update()

    # -- geometry ---------------------------------------------------------
    def _wheel_rect(self) -> QRectF:
        avail_w = max(80.0, self.width() - 2.0 * _MARGIN_X)
        avail_h = max(80.0, self.height() - _MARGIN_TOP - _BAR_GAP - _BAR_HEIGHT - _MARGIN_BOT)
        side = min(_MAX_DIAMETER, avail_w, avail_h)
        return QRectF((self.width() - side) / 2.0, _MARGIN_TOP, side, side)

    def _bar_rect(self) -> QRectF:
        wheel = self._wheel_rect()
        return QRectF(wheel.left(), wheel.bottom() + _BAR_GAP, wheel.width(), _BAR_HEIGHT)

    # -- painting ---------------------------------------------------------
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        if not self.isEnabled():
            painter.setOpacity(0.35)
        wheel = self._wheel_rect()
        center = wheel.center()
        radius = wheel.width() / 2.0

        conical = QConicalGradient(center, 0.0)
        for i in range(361):
            conical.setColorAt(i / 360.0, QColor.fromHsv(i % 360, 255, 255))
        painter.setPen(Qt.NoPen)
        painter.setBrush(conical)
        painter.drawEllipse(wheel)

        sat = QRadialGradient(center, radius)
        sat.setColorAt(0.0, QColor(255, 255, 255, 255))
        sat.setColorAt(0.72, QColor(255, 255, 255, 90))
        sat.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(sat)
        painter.drawEllipse(wheel)

        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(wheel.adjusted(0.5, 0.5, -0.5, -0.5))

        angle = math.radians(self.h)
        mx = center.x() + math.cos(angle) * radius * self.s
        my = center.y() - math.sin(angle) * radius * self.s
        painter.setPen(QPen(QColor(255, 255, 255, 230), 2.2))
        painter.setBrush(self.color())
        painter.drawEllipse(QPointF(mx, my), 6.0, 6.0)
        painter.setPen(QPen(QColor(0, 0, 0, 110), 1))
        painter.drawEllipse(QPointF(mx, my), 7.6, 7.6)

        bar = self._bar_rect()
        grad = QLinearGradient(bar.topLeft(), bar.topRight())
        grad.setColorAt(0.0, QColor(0, 0, 0))
        grad.setColorAt(1.0, QColor.fromHsv(int(round(self.h)) % 360, 255, 255))
        painter.setPen(Qt.NoPen)
        painter.setBrush(grad)
        painter.drawRoundedRect(bar, 6, 6)

        px = bar.left() + self.v * bar.width()
        painter.setPen(QPen(QColor(255, 255, 255, 240), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(bar, 6, 6)
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(QPointF(px, bar.center().y()), 5.5, 5.5)
        painter.setPen(QPen(QColor(0, 0, 0, 120), 1))
        painter.drawEllipse(QPointF(px, bar.center().y()), 6.8, 6.8)
        painter.end()

    # -- interaction ------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        wheel = self._wheel_rect()
        if wheel.contains(pos):
            center = wheel.center()
            dx = pos.x() - center.x()
            dy = center.y() - pos.y()
            self.h = math.degrees(math.atan2(dy, dx)) % 360.0
            self.s = max(0.0, min(1.0, math.hypot(dx, dy) / (wheel.width() / 2.0)))
            self._emit()
            return
        bar = self._bar_rect()
        if bar.adjusted(-4, -8, 4, 8).contains(pos):
            self.v = max(0.0, min(1.0, (pos.x() - bar.left()) / bar.width()))
            self._emit()

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton):
            return
        self.mousePressEvent(event)

    def _emit(self):
        self.update()
        if not self._sync:
            self.colorChanged.emit(self.color())
