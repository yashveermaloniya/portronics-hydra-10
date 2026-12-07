"""Small on/off switch used by the Colour control."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton


class ToggleSwitch(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(42, 24)
        self.setCursor(Qt.PointingHandCursor)
        self._tokens: dict[str, str] = {"accent": "#A855F7", "border": "#34343A",
                                        "panel2": "#2A2A2E", "muted": "#9A9AA5"}

    def set_palette(self, tokens: dict[str, str]):
        self._tokens = tokens
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = self._tokens
        track = QRectF(1.0, 2.0, self.width() - 2.0, self.height() - 4.0)
        radius = track.height() / 2.0
        enabled = self.isEnabled()

        if self.isChecked():
            fill = QColor(t["accent"])
            edge = QColor(t["accent"])
        else:
            fill = QColor(t["panel2"])
            edge = QColor(t["border"])
        if not enabled:
            fill.setAlpha(90)
            edge.setAlpha(90)

        p.setPen(QPen(edge, 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(track, radius, radius)

        knob_d = track.height() - 4.0
        x = track.right() - knob_d - 2.0 if self.isChecked() else track.left() + 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF") if enabled else QColor(255, 255, 255, 150))
        p.drawEllipse(QRectF(x, track.top() + 2.0, knob_d, knob_d))
        p.end()
