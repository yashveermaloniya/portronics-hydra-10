"""Custom-painted 68-key Hydra 10 keyboard with live effect preview.

Hardware LED indices come from ``core.KEYS`` (never modified), while the
on-screen arrangement renders the Kreo-style compact 65% geometry:

* 5 rows (no F-row, no rotary knob), horizontal pitch 1u, vertical pitch 0.875u
* Keycap width (w - 0.07)u, height 0.80u, corner radius 0.145u
* Bottom-row right modifiers 1u each (ends at 13u)
* Contiguous inverted-T arrow cluster: Left=13u, Down=14u, Right=15u, Up=14u
* Right column (Del, Home, PgUp, PgDn) at x=15.5u
* Case = bbox(keys) + 0.4u padding on every side, radius 0.15u
* Canvas includes >= 1.5x blur radius margin on every side for the purple halo
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from backend import rgb_controller as core

# Reference legends: full labels and arrow glyphs.
_LABELS: dict[str, str] = {
    "Tab": "TAB",
    "Caps": "CAPSLK",
    "Enter": "ENTER",
    "Shift": "SHIFT",
    "Backspace": "Backspace",
    "Ctrl": "CTRL",
    "Win": "WIN",
    "Alt": "ALT",
    "Fn": "FN",
    "Home": "Home",
    "Del": "Del",
    "PgUp": "PgUp",
    "PgDn": "PgDn",
    "Up": "↑",
    "Left": "←",
    "Down": "↓",
    "Right": "→",
    "Space": "Space",
}

# Reference arrangement overrides keyed by hardware LED index.
_REF_OVERRIDES: dict[int, tuple[float, float]] = {
    # Right column (aligned to rows 0..3 at x=15.5u)
    91: (15.5, 1.0),   # Del
    92: (15.5, 1.0),   # Home
    93: (15.5, 1.0),   # PgUp
    94: (15.5, 1.0),   # PgDn
    # Bottom-row right modifiers (1u each, ending at 13.0u)
    53: (10.0, 1.0),   # Alt
    59: (11.0, 1.0),   # Fn
    65: (12.0, 1.0),   # Ctrl
    # Contiguous inverted-T arrow cluster
    88: (14.0, 1.0),   # Up (row 3)
    83: (13.0, 1.0),   # Left (row 4)
    89: (14.0, 1.0),   # Down (row 4)
    95: (15.0, 1.0),   # Right (row 4)
}

_ROW_PITCH_U = 0.875      # vertical row pitch in u (~1.143:1, ~1.15:1)
_GAP_X_U = 0.07           # horizontal gutter between caps -> 1u cap = 0.93u
_CAP_H_U = 0.80           # keycap height in u (vertical gutter = 0.075u)
_CAP_RADIUS_U = 0.145
_CASE_PAD_U = 0.40
_CASE_RADIUS_U = 0.15

_ROWS = 5
_KEYS_W_U = 16.5 - _GAP_X_U                         # 16.43u
_KEYS_H_U = (_ROWS - 1) * _ROW_PITCH_U + _CAP_H_U   # 4.30u
_CASE_W_U = _KEYS_W_U + 2.0 * _CASE_PAD_U           # 17.23u
_CASE_H_U = _KEYS_H_U + 2.0 * _CASE_PAD_U           # 5.10u


@dataclass(frozen=True)
class DisplayKey:
    label: str
    row: int
    x: float
    w: float
    led: int


def display_keys() -> list[DisplayKey]:
    """Return core.KEYS mapped onto the Kreo-style reference geometry."""
    out: list[DisplayKey] = []
    for k in core.KEYS:
        x, w = _REF_OVERRIDES.get(k.led, (k.x, k.w))
        out.append(DisplayKey(label=k.label, row=k.row, x=x, w=w, led=k.led))
    return out


DISPLAY_KEYS: list[DisplayKey] = display_keys()


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = _clamp(t, 0.0, 1.0)
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class KeyboardWidget(QWidget):
    """Draws the board in reference geometry and animates the selected effect."""

    keyClicked = Signal(int)

    def __init__(self, state: core.LightingState, engine: core.EffectEngine, parent=None):
        super().__init__(parent)
        self.state = state
        self.engine = engine
        self.palette_tokens: dict[str, str] = {}
        self.selection: set[int] = set()
        self._hover_led: int | None = None
        self._colors: list[tuple[int, int, int]] = [(0, 0, 0)] * 96
        self._rects: dict[int, QRectF] = {}
        self._case = QRectF()
        self._last_scale = 50.0
        self._last_blur_radius = 22.0
        self._last_halo_margin = 34.0
        self._glow_key: tuple | None = None
        self._glow: QPixmap | None = None
        self._t0 = time.perf_counter()
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # 30 FPS preview; hardware stays at its own rate
        self._timer.timeout.connect(self._tick)

        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMinimumHeight(210)
        self.setMouseTracking(True)

    # -- public -----------------------------------------------------------
    def set_palette(self, tokens: dict[str, str]):
        self.palette_tokens = tokens
        self._glow_key = None
        self.update()

    def set_selected(self, led: int | None):
        self.selection = set() if led is None else {led}
        self.update()

    def set_selection(self, leds):
        self.selection = set(leds)
        self.update()

    def refresh_now(self):
        self._tick()

    def select_all(self):
        self.selection = {k.led for k in core.KEYS}
        self.update()

    def reverse_selection(self):
        everything = {k.led for k in core.KEYS}
        self.selection = everything - self.selection
        self.update()

    def clear_selection(self):
        self.selection = set()
        self.update()

    # -- visibility -------------------------------------------------------
    def showEvent(self, event):
        # Only the visible board animates, so a hidden page costs no CPU.
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    # -- preview ----------------------------------------------------------
    def _tick(self):
        try:
            t_ms = (time.perf_counter() - self._t0) * 1000.0
            self._colors = self.engine.frame(self.state, t_ms)
        except Exception:
            self._colors = [(0, 0, 0)] * 96
        self.update()

    # -- geometry ---------------------------------------------------------
    def _halo_for_scale(self, s: float) -> tuple[float, float]:
        """Return (blur_radius, canvas_margin) ensuring margin >= 1.5 * blur_radius."""
        blur_radius = _clamp(s * 0.40, 16.0, 28.0)
        margin = math.ceil(blur_radius * 1.55)
        return blur_radius, margin

    def _scale_for_width(self, width: float, max_h: float | None = None) -> float:
        """One factor for both axes so the case never stretches.

        Pure function of ``width`` (and optional ``max_h``) so Qt's
        ``heightForWidth`` layout pass is always consistent across resizes.
        """
        target_w = width * 0.80
        # Iterate once so halo margin matches the resulting scale.
        s = _clamp(target_w / _CASE_W_U, 28.0, 82.0)
        for _ in range(2):
            _blur, margin = self._halo_for_scale(s)
            avail_w = max(80.0, width - 2.0 * margin)
            cap = min(avail_w, target_w)
            s = cap / _CASE_W_U
            if max_h is not None:
                avail_h = max(80.0, max_h - 2.0 * margin)
                s = min(s, avail_h / _CASE_H_U)
            s = _clamp(s, 28.0, 82.0)
        return s

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        s = self._scale_for_width(float(max(320, width)))
        _blur, margin = self._halo_for_scale(s)
        return int(math.ceil(_CASE_H_U * s + 2.0 * margin))

    def sizeHint(self) -> QSize:
        w = max(760, self.width() or 980)
        return QSize(w, self.heightForWidth(w))

    def minimumSizeHint(self) -> QSize:
        return QSize(640, 210)

    def resizeEvent(self, event):
        if self.maximumHeight() > 10000:
            target_h = self.heightForWidth(self.width())
            if abs(self.height() - target_h) > 2:
                self.updateGeometry()
        super().resizeEvent(event)

    # -- glow -------------------------------------------------------------
    def _glow_pixmap(
        self,
        accent: QColor,
        dark: bool,
        blur_radius: float,
        case_radius: float,
    ) -> QPixmap:
        key = (
            self.width(),
            self.height(),
            round(self._case.x(), 1),
            round(self._case.y(), 1),
            round(self._case.width(), 1),
            round(self._case.height(), 1),
            accent.name(),
            dark,
        )
        if self._glow is not None and self._glow_key == key:
            return self._glow

        pixmap = QPixmap(max(1, self.width()), max(1, self.height()))
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)

        # Spread stays strictly within 1.40 * blur_radius (< 1.55 * margin) so
        # the purple halo is never clipped by the widget edges.
        peak = 6.5 if dark else 5.2
        spread_max = blur_radius * 1.40
        layers = 36
        for i in range(layers):
            t = i / (layers - 1)
            spread = spread_max * t
            alpha = peak * (1.0 - t) ** 1.75
            colour = QColor(accent)
            colour.setAlpha(max(1, int(alpha)))
            painter.setBrush(colour)
            painter.drawRoundedRect(
                self._case.adjusted(-spread, -spread, spread, spread),
                case_radius + spread,
                case_radius + spread,
            )
        painter.end()
        self._glow = pixmap
        self._glow_key = key
        return pixmap

    # -- painting ---------------------------------------------------------
    def paintEvent(self, _event):
        p = self.palette_tokens
        if not p:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        s = self._scale_for_width(float(self.width()), float(self.height()))
        blur_radius, halo_margin = self._halo_for_scale(s)
        self._last_scale = s
        self._last_blur_radius = blur_radius
        self._last_halo_margin = halo_margin

        pitch_y = _ROW_PITCH_U * s
        gap_x = _GAP_X_U * s
        cap_h = _CAP_H_U * s
        pad = _CASE_PAD_U * s
        case_radius = max(6.0, _CASE_RADIUS_U * s)

        keys_w = _KEYS_W_U * s
        keys_h = _KEYS_H_U * s
        case_w = keys_w + 2.0 * pad
        case_h = keys_h + 2.0 * pad
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        self._case = QRectF(cx - case_w / 2.0, cy - case_h / 2.0, case_w, case_h)
        x0 = self._case.left() + pad
        y0 = self._case.top() + pad

        dark = QColor(p["bg"]).lightness() < 128
        accent = QColor(p["glow"])

        painter.drawPixmap(0, 0, self._glow_pixmap(accent, dark, blur_radius, case_radius))

        # Case body
        if dark:
            grad = QLinearGradient(self._case.topLeft(), self._case.bottomLeft())
            grad.setColorAt(0.0, QColor("#26262A"))
            grad.setColorAt(1.0, QColor("#1D1D20"))
            border = QColor(167, 139, 250, 90)
        else:
            grad = QLinearGradient(self._case.topLeft(), self._case.bottomLeft())
            grad.setColorAt(0.0, QColor("#E6E4EE"))
            grad.setColorAt(1.0, QColor("#DDDCE7"))
            border = QColor(139, 92, 246, 85)

        painter.setPen(QPen(border, 1.0))
        painter.setBrush(grad)
        painter.drawRoundedRect(self._case, case_radius, case_radius)

        lip = QColor(255, 255, 255, 20 if dark else 190)
        painter.setPen(QPen(lip, 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(
            QPointF(self._case.left() + case_radius, self._case.top() + 0.5),
            QPointF(self._case.right() - case_radius, self._case.top() + 0.5),
        )

        neutral_cap = QColor("#1E1E20") if dark else QColor(p["cap"])
        neutral_edge_top = QColor("#45454A") if dark else QColor("#E4E4EA")
        neutral_edge_bot = QColor("#3A3A3E") if dark else QColor("#D2D2DA")
        label_colour = QColor("#FFFFFF") if dark else QColor(p["cap_text"])
        radius = max(3.5, _CAP_RADIUS_U * s)
        font_px = max(9, int(round(s * 0.17)))

        font = QFont("Bahnschrift")
        font.setWeight(QFont.DemiBold)
        font.setPixelSize(font_px)

        arrow_font = QFont("Segoe UI")
        arrow_font.setWeight(QFont.DemiBold)
        arrow_font.setPixelSize(max(10, int(round(s * 0.21))))

        self._rects.clear()
        for key in DISPLAY_KEYS:
            x = x0 + key.x * s
            y = y0 + key.row * pitch_y
            rect = QRectF(x, y, max(6.0, key.w * s - gap_x), cap_h)
            self._rects[key.led] = rect

            rgb = self._colors[key.led] if key.led < len(self._colors) else (0, 0, 0)
            lit = sum(rgb) > 24
            led = QColor(rgb[0], rgb[1], rgb[2])
            selected = key.led in self.selection
            hovered = key.led == self._hover_led and not selected

            # Soft shadow below (0 3px 5px rgba(0,0,0,.6) in dark; softer in light)
            if dark:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(0, 0, 0, 65))
                painter.drawRoundedRect(
                    rect.adjusted(-0.5, 2.0, 0.5, 4.0), radius + 0.5, radius + 0.5
                )
                painter.setBrush(QColor(0, 0, 0, 115))
                painter.drawRoundedRect(
                    rect.adjusted(0.0, 1.5, 0.0, 2.8), radius, radius
                )
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(0, 0, 0, 28))
                painter.drawRoundedRect(
                    rect.adjusted(-0.5, 1.5, 0.5, 2.6), radius, radius
                )

            # Backlight underglow behind lit keycap
            if lit and not selected:
                outer_bloom = QColor(led)
                outer_bloom.setAlpha(42 if dark else 34)
                painter.setPen(Qt.NoPen)
                painter.setBrush(outer_bloom)
                painter.drawRoundedRect(
                    rect.adjusted(-2.2, -2.2, 2.2, 2.2), radius + 2.0, radius + 2.0
                )
                inner_bloom = QColor(led)
                inner_bloom.setAlpha(85 if dark else 55)
                painter.setBrush(inner_bloom)
                painter.drawRoundedRect(
                    rect.adjusted(-0.8, -0.8, 0.8, 0.8), radius + 0.8, radius + 0.8
                )

            # Neutral cap face with subtle backlight tint (never flooded cyan)
            if selected:
                face = QColor(p["accent"])
            elif lit:
                face = _mix(neutral_cap, led, 0.11 if dark else 0.14)
            else:
                face = QColor(neutral_cap)
            if hovered:
                face = face.lighter(116 if dark else 96)

            if selected:
                edge_brush = QColor(p["accent_soft"])
                pen_width = 2.0
            elif lit:
                edge_top = _mix(neutral_edge_top, led, 0.72)
                edge_bot = _mix(neutral_edge_bot, led, 0.62)
                edge_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                edge_grad.setColorAt(0.0, edge_top)
                edge_grad.setColorAt(1.0, edge_bot)
                edge_brush = edge_grad
                pen_width = 1.15
            else:
                edge_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                edge_grad.setColorAt(0.0, neutral_edge_top)
                edge_grad.setColorAt(1.0, neutral_edge_bot)
                edge_brush = edge_grad
                pen_width = 1.0

            painter.setPen(QPen(edge_brush, pen_width))
            painter.setBrush(face)
            painter.drawRoundedRect(rect, radius, radius)

            # Inner top highlight: rgba(255,255,255,.06) in dark
            bevel = QColor(255, 255, 255, 16 if dark else 190)
            painter.setPen(QPen(bevel, 1.0))
            painter.setBrush(Qt.NoBrush)
            inset = radius * 0.85
            painter.drawLine(
                QPointF(rect.left() + inset, rect.top() + 1.0),
                QPointF(rect.right() - inset, rect.top() + 1.0),
            )

            label = _LABELS.get(key.label, key.label)
            painter.setFont(arrow_font if label in ("↑", "←", "↓", "→") else font)
            painter.setPen(QPen(QColor("#FFFFFF") if selected else label_colour))
            painter.drawText(rect, Qt.AlignCenter, label)

        painter.end()

    # -- interaction ------------------------------------------------------
    def _led_at(self, pos) -> int | None:
        for led, rect in self._rects.items():
            if rect.contains(pos):
                return led
        return None

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        led = self._led_at(event.position())
        if led is None:
            self.selection.clear()
            self.update()
            return
        if event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
            if led in self.selection:
                self.selection.discard(led)
            else:
                self.selection.add(led)
        else:
            self.selection = {led}
        self.update()
        self.keyClicked.emit(led)

    def mouseMoveEvent(self, event):
        led = self._led_at(event.position())
        if led != self._hover_led:
            self._hover_led = led
            self.setCursor(Qt.PointingHandCursor if led is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event):
        self._hover_led = None
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)
