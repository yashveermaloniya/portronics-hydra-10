"""Lighting Settings page: modes, parameters, colour and host extras."""

from __future__ import annotations

import time

from PySide6.QtCore import QRegularExpression, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QColorDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from backend import rgb_controller as core
from hydra_ui import profiles
from hydra_ui.dialogs import music_permission
from hydra_ui.extras import AudioReactive, ScreenSampler
from hydra_ui.widgets.color_wheel import ColorWheel
from hydra_ui.widgets.keyboard import KeyboardWidget
from hydra_ui.widgets.toggle import ToggleSwitch

MODES: list[tuple[str, str]] = [
    ("off", "Off"),
    ("solid", "Constant"),
    ("breathing", "Breath"),
    ("spectrum", "Spectrum"),
    ("rainbow", "Rainbow"),
    ("rainbow_wave", "Wave"),
    ("cloud", "Cloud"),
    ("neon", "Neon"),
    ("vortex", "Vortex"),
    ("flower", "Flower"),
    ("fly", "Fly"),
    ("traversal", "Traversal"),
    ("rain", "Rain"),
    ("pulse", "Pulse"),
    ("ripple", "Ripple"),
    ("ray", "Ray"),
    ("laser", "Laser"),
    ("point", "Point"),
    ("diffusion", "Diffusion"),
    ("per_key", "Per-Key"),
    ("screen", "Screen Sync"),
    ("music", "Music Sync"),
]

SOURCES = ("per_key", "screen", "music")
SINGLE_COLOUR = {"solid", "breathing", "pulse", "fly", "traversal", "rain", "ripple", "ray", "laser", "point"}
PALETTE_EFFECTS = {"spectrum", "rainbow", "rainbow_wave", "cloud", "neon", "vortex", "flower", "diffusion"}

PRESETS = [
    ("Red", "#ff3b30"),
    ("Orange", "#ff9500"),
    ("Yellow", "#ffd60a"),
    ("Green", "#34c759"),
    ("Cyan", "#22d3ee"),
    ("Blue", "#2f6bff"),
    ("Magenta", "#d946ef"),
    ("White", "#ffffff"),
    ("Black", "#000000"),
]

SLEEP_HINT = (
    "The board turns its lighting off after a period with no key presses. "
    "The timer lives in the keyboard firmware: continuous lighting frames did "
    "not reset it in testing, so this app cannot extend it. Press any key to "
    "wake the board."
)


class LightingPage(QWidget):
    startRequested = Signal()
    stopRequested = Signal()
    stockRequested = Signal()

    def __init__(self, state: core.LightingState, engine: core.EffectEngine, parent=None):
        super().__init__(parent)
        self.state = state
        self.engine = engine
        self.screen = ScreenSampler()
        self.audio: AudioReactive | None = None
        self._undo: list[dict[int, str]] = []
        self._syncing = False
        self._palette_tokens: dict[str, str] = {}
        self._streaming = False

        self._build_ui()
        self.apply_state_to_ui()
        self._meter_timer = QTimer(self)
        self._meter_timer.setInterval(100)
        self._meter_timer.timeout.connect(self._update_meters)
        self._meter_timer.start()
        self._update_extras_status()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll, 1)

        content = QWidget()
        scroll.setWidget(content)
        root = QVBoxLayout(content)
        root.setContentsMargins(2, 4, 10, 4)
        root.setSpacing(10)

        board_row = QHBoxLayout()
        board_row.setSpacing(14)
        self.keyboard = KeyboardWidget(self.state, self.engine)
        self.keyboard.keyClicked.connect(self._on_key_clicked)
        board_row.addWidget(self.keyboard, 1)
        board_row.addWidget(self._build_selection_bar())
        root.addLayout(board_row)

        cards = QGridLayout()
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setHorizontalSpacing(14)
        cards.setVerticalSpacing(0)
        cards.setColumnStretch(0, 10)
        cards.setColumnStretch(1, 10)
        cards.setColumnStretch(2, 11)

        self.modes_card = self._build_modes()
        self.params_card = self._build_parameters()
        self.colour_card = self._build_colour()

        cards.addWidget(self.modes_card, 0, 0)
        cards.addWidget(self.params_card, 0, 1)
        cards.addWidget(self.colour_card, 0, 2)
        root.addLayout(cards, 0)

        self.context = self._build_context()
        self.context.setVisible(False)
        root.addWidget(self.context, 0)
        root.addStretch(1)

        outer.addWidget(self._build_footer())

    def _build_selection_bar(self) -> QWidget:
        box = QWidget()
        box.setFixedWidth(174)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 10, 0, 6)
        lay.setSpacing(8)

        for text, tip, slot in (
            ("Select all keys", "Select every key on the board", self._select_all),
            ("Reverse selection key", "Invert the current selection", self._reverse_selection),
            ("Uncheck", "Clear the selection", self._uncheck),
        ):
            btn = QPushButton(text)
            btn.setProperty("role", "ghost")
            btn.setToolTip(tip)
            btn.setFixedHeight(36)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(slot)
            lay.addWidget(btn)

        lay.addStretch(1)
        hint = QLabel("Ctrl-click a key to add or remove it.")
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        return box

    def _select_all(self):
        self.keyboard.select_all()

    def _reverse_selection(self):
        self.keyboard.reverse_selection()

    def _uncheck(self):
        self.keyboard.clear_selection()

    def _build_modes(self) -> QWidget:
        box = QFrame()
        box.setObjectName("Card")
        box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        title = QLabel("Backlight lamp")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}

        effects = [item for item in MODES if item[0] not in SOURCES]
        sources = [item for item in MODES if item[0] in SOURCES]

        mode_scroll = QScrollArea()
        mode_scroll.setWidgetResizable(True)
        mode_scroll.setFrameShape(QFrame.NoFrame)
        mode_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        mode_scroll.setFixedHeight(202)
        mode_host = QWidget()
        mode_host.setObjectName("TransparentContainer")
        grid = QGridLayout(mode_host)
        grid.setContentsMargins(0, 0, 4, 0)
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(7)
        for i, (key, label) in enumerate(effects):
            grid.addWidget(self._mode_button(key, label), i // 3, i % 3)
        mode_scroll.setWidget(mode_host)
        lay.addWidget(mode_scroll)

        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        lay.addWidget(divider)

        src_grid = QGridLayout()
        src_grid.setContentsMargins(0, 0, 0, 0)
        src_grid.setHorizontalSpacing(7)
        for j, (key, label) in enumerate(sources):
            src_grid.addWidget(self._mode_button(key, label), 0, j)
        lay.addLayout(src_grid)

        note = QLabel("Streamed from this PC · 8–10 FPS maximum")
        note.setObjectName("Faint")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        return box

    def _mode_button(self, key: str, label: str) -> QPushButton:
        btn = QPushButton(label)
        btn.setCheckable(True)
        btn.setProperty("role", "mode")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(34)
        btn.clicked.connect(lambda _checked=False, k=key: self.select_effect(k))
        self.mode_group.addButton(btn)
        self.mode_buttons[key] = btn
        return btn

    def _build_parameters(self) -> QWidget:
        box = QFrame()
        box.setObjectName("Card")
        box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(6)

        title = QLabel("Parameters")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        self.bright_value = QLabel("100%")
        self.bright_value.setObjectName("Value")
        self.bright_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addLayout(self._slider_row("Brightness", self.bright_value))
        self.bright = QSlider(Qt.Horizontal)
        self.bright.setRange(0, 100)
        self.bright.valueChanged.connect(self._on_brightness)
        lay.addWidget(self.bright)

        self.speed_value = QLabel("50%")
        self.speed_value.setObjectName("Value")
        self.speed_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addLayout(self._slider_row("Speed", self.speed_value))
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(0, 100)
        self.speed.valueChanged.connect(self._on_speed)
        lay.addWidget(self.speed)

        colour_row = QHBoxLayout()
        colour_row.setContentsMargins(0, 12, 0, 0)
        colour_row.addWidget(QLabel("Colour"))
        colour_row.addStretch(1)
        self.colour_toggle = ToggleSwitch()
        self.colour_toggle.toggled.connect(self._on_colour_toggled)
        colour_row.addWidget(self.colour_toggle)
        lay.addLayout(colour_row)

        self.colour_hint = QLabel("Fixed colour")
        self.colour_hint.setObjectName("Faint")
        self.colour_hint.setWordWrap(True)
        lay.addWidget(self.colour_hint)

        lay.addSpacing(10)
        sleep = QLabel("Idle timeout: firmware default — not adjustable")
        sleep.setObjectName("Faint")
        sleep.setWordWrap(True)
        sleep.setToolTip(SLEEP_HINT)
        lay.addWidget(sleep)
        lay.addStretch(1)
        return box

    def _slider_row(self, text: str, value_label: QLabel) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 10, 0, 0)
        row.addWidget(QLabel(text))
        row.addStretch(1)
        row.addWidget(value_label)
        return row

    def _build_colour(self) -> QWidget:
        box = QFrame()
        box.setObjectName("Card")
        box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        title = QLabel("Custom colour")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        self.colour_editor = QFrame()
        self.colour_editor.setObjectName("TransparentContainer")
        self.colour_editor.setMaximumWidth(440)
        self.colour_editor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        body = QGridLayout(self.colour_editor)
        body.setContentsMargins(0, 0, 0, 0)
        body.setHorizontalSpacing(24)
        body.setVerticalSpacing(14)

        self.wheel = ColorWheel()
        self.wheel.colorChanged.connect(self._on_wheel)
        body.addWidget(self.wheel, 0, 0, Qt.AlignTop | Qt.AlignLeft)

        right_cell = QFrame()
        right_cell.setObjectName("TransparentContainer")
        right_lay = QVBoxLayout(right_cell)
        right_lay.setContentsMargins(0, 4, 0, 0)
        right_lay.setSpacing(12)

        self.preview = QFrame()
        self.preview.setObjectName("Preview")
        self.preview.setFixedHeight(36)
        self.preview.setMinimumWidth(84)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        right_lay.addWidget(self.preview)

        swatch_wrap = QHBoxLayout()
        swatch_wrap.setContentsMargins(0, 0, 0, 0)
        swatch_wrap.setSpacing(0)
        swatch_grid = QGridLayout()
        swatch_grid.setContentsMargins(0, 0, 0, 0)
        swatch_grid.setHorizontalSpacing(10)
        swatch_grid.setVerticalSpacing(10)
        self.swatch_buttons: list[QPushButton] = []
        self._swatch_values: list[str] = []
        for i, (name, value) in enumerate(PRESETS):
            btn = QPushButton()
            btn.setFixedSize(22, 22)
            btn.setToolTip(name)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, v=value: self.set_colour(QColor(v), "preset"))
            swatch_grid.addWidget(btn, i // 2, i % 2)
            self.swatch_buttons.append(btn)
            self._swatch_values.append(value)
        swatch_wrap.addLayout(swatch_grid)
        swatch_wrap.addStretch(1)
        right_lay.addLayout(swatch_wrap)
        right_lay.addStretch(1)

        body.addWidget(right_cell, 0, 1, Qt.AlignTop)
        body.setColumnStretch(0, 0)
        body.setColumnStretch(1, 1)

        inputs_grid = QGridLayout()
        inputs_grid.setContentsMargins(0, 0, 0, 0)
        inputs_grid.setHorizontalSpacing(8)
        inputs_grid.setVerticalSpacing(4)
        self.rgb_spins: list[QSpinBox] = []
        for col_idx, label in enumerate(("R", "G", "B")):
            cap = QLabel(label)
            cap.setObjectName("Faint")
            inputs_grid.addWidget(cap, 0, col_idx)
            spin = QSpinBox()
            spin.setRange(0, 255)
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setProperty("compact", True)
            spin.setFixedHeight(32)
            spin.setMinimumWidth(52)
            spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            spin.valueChanged.connect(self._on_rgb)
            self.rgb_spins.append(spin)
            inputs_grid.addWidget(spin, 1, col_idx)
            inputs_grid.setColumnStretch(col_idx, 1)

        cap = QLabel("HEX")
        cap.setObjectName("Faint")
        inputs_grid.addWidget(cap, 0, 3)
        self.hex_edit = QLineEdit()
        self.hex_edit.setMaxLength(7)
        self.hex_edit.setPlaceholderText("#22D3EE")
        self.hex_edit.setFixedHeight(32)
        self.hex_edit.setMinimumWidth(68)
        self.hex_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.hex_edit.setValidator(
            QRegularExpressionValidator(QRegularExpression(r"^#[0-9A-Fa-f]{0,6}$"), self)
        )
        self.hex_edit.editingFinished.connect(self._on_hex)
        inputs_grid.addWidget(self.hex_edit, 1, 3)
        inputs_grid.setColumnStretch(3, 1)

        body.addLayout(inputs_grid, 1, 0, 1, 2)

        editor_wrap = QHBoxLayout()
        editor_wrap.setContentsMargins(0, 0, 0, 0)
        editor_wrap.setSpacing(0)
        editor_wrap.addStretch(1)
        editor_wrap.addWidget(self.colour_editor, 100)
        editor_wrap.addStretch(1)
        lay.addLayout(editor_wrap)
        lay.addStretch(1)
        return box

    def _build_context(self) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        self.context_title = QLabel("Per-Key paint")
        self.context_title.setObjectName("SectionTitle")
        head.addWidget(self.context_title)
        head.addStretch(1)
        self.extra_hint = QLabel("")
        self.extra_hint.setObjectName("Faint")
        head.addWidget(self.extra_hint)
        lay.addLayout(head)

        self.extra_stack = QStackedWidget()
        self.extra_stack.addWidget(self._build_per_key())
        self.extra_stack.addWidget(self._build_screen())
        self.extra_stack.addWidget(self._build_music())
        lay.addWidget(self.extra_stack)
        return card

    def _build_per_key(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        text = QLabel(
            "Click a key on the board to paint it. Ctrl-click builds a selection, "
            "then Paint selection applies the current colour."
        )
        text.setObjectName("Muted")
        text.setWordWrap(True)
        lay.addWidget(text, 1)

        self.paint_count = QLabel("0 keys")
        self.paint_count.setObjectName("Mono")
        lay.addWidget(self.paint_count)

        self.paint_hint_swatch = QPushButton()
        self.paint_hint_swatch.setFixedSize(24, 22)
        self.paint_hint_swatch.setEnabled(False)
        lay.addWidget(self.paint_hint_swatch)

        for label, slot, role in (
            ("Paint selection", self._paint_selection, "primary"),
            ("Paint all", self._paint_all, "ghost"),
            ("Undo", self._undo_paint, "ghost"),
            ("Clear", self._clear_paint, "ghost"),
        ):
            btn = QPushButton(label)
            btn.setProperty("role", role)
            btn.clicked.connect(slot)
            lay.addWidget(btn)
        return box

    def _build_screen(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        text = QLabel(
            "Samples your primary display into 68 key colours on this PC. "
            "It reads the screen locally, never stores or uploads it, and is "
            "limited to roughly 8–10 FPS over the 2.4 GHz receiver."
        )
        text.setObjectName("Muted")
        text.setWordWrap(True)
        lay.addWidget(text, 1)

        self.screen_status = QLabel("")
        self.screen_status.setObjectName("Mono")
        lay.addWidget(self.screen_status)

        self.screen_btn = QPushButton("Use Screen Sync")
        self.screen_btn.setProperty("role", "ghost")
        self.screen_btn.clicked.connect(lambda: self.select_effect("screen"))
        lay.addWidget(self.screen_btn)
        return box

    def _build_music(self) -> QWidget:
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(2)
        text = QLabel(
            "Captures system audio (loopback) on this PC and maps bass / mid / "
            "treble to colour. Audio is analysed locally and never stored."
        )
        text.setObjectName("Muted")
        text.setWordWrap(True)
        left.addWidget(text)
        self.audio_device = QLabel("Audio not enabled")
        self.audio_device.setObjectName("Faint")
        left.addWidget(self.audio_device)
        lay.addLayout(left, 1)

        meters = QGridLayout()
        meters.setHorizontalSpacing(6)
        meters.setVerticalSpacing(2)
        self.meter_bars: dict[str, QProgressBar] = {}
        for row, key in enumerate(("level", "bass", "mid", "treble")):
            lbl = QLabel(key.capitalize())
            lbl.setObjectName("Faint")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setFixedWidth(92)
            self.meter_bars[key] = bar
            meters.addWidget(lbl, row, 0)
            meters.addWidget(bar, row, 1)
        lay.addLayout(meters)

        self.music_btn = QPushButton("Enable audio")
        self.music_btn.setProperty("role", "ghost")
        self.music_btn.clicked.connect(self._toggle_music)
        lay.addWidget(self.music_btn)
        return box

    def _build_footer(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("Footer")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 8, 18, 8)
        lay.setSpacing(8)

        self.start_btn = QPushButton("Start software control")
        self.start_btn.setProperty("role", "primary")
        self.start_btn.setMinimumHeight(40)
        self.start_btn.clicked.connect(self.startRequested)
        lay.addWidget(self.start_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setProperty("role", "danger")
        self.stop_btn.setMinimumHeight(40)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stopRequested)
        lay.addWidget(self.stop_btn)

        self.stock_btn = QPushButton("Return to stock lighting")
        self.stock_btn.setMinimumHeight(40)
        self.stock_btn.clicked.connect(self.stockRequested)
        lay.addWidget(self.stock_btn)

        lay.addStretch(1)
        self.status_chip = QLabel("Preview")
        self.status_chip.setObjectName("Chip")
        self.status_chip.setToolTip("Preview only · nothing is sent until you start")
        lay.addWidget(self.status_chip)
        return bar

    # ------------------------------------------------------------------
    # Colour / sliders
    # ------------------------------------------------------------------
    def _on_brightness(self, value: int):
        self.state.brightness = value
        self.bright_value.setText(f"{value}%")

    def _on_speed(self, value: int):
        self.state.speed = value
        self.speed_value.setText(f"{value}%")

    def _pick_colour(self):
        colour = QColorDialog.getColor(QColor(self.state.color), self, "Base colour")
        if colour.isValid():
            self.set_colour(colour, "picker")

    def _on_wheel(self, colour: QColor):
        self.set_colour(colour, "wheel")

    def _on_rgb(self, _value=None):
        if self._syncing:
            return
        r, g, b = (s.value() for s in self.rgb_spins)
        self.set_colour(QColor(r, g, b), "rgb")

    def set_colour(self, colour: QColor, source: str = ""):
        if not colour.isValid():
            return
        value = colour.name()
        self.state.color = value
        self._syncing = True
        if source != "wheel":
            self.wheel.set_color(colour)
        for spin, part in zip(self.rgb_spins, (colour.red(), colour.green(), colour.blue())):
            spin.setValue(part)
        self._syncing = False
        self._paint_colour_widgets()

    def _paint_colour_widgets(self):
        value = self.state.color
        self.preview.setStyleSheet(
            f"#Preview {{ background:{value}; border:1px solid {self._border()};"
            f" border-radius:8px; }}"
        )
        self.paint_hint_swatch.setStyleSheet(
            f"background:{value}; border:1px solid {self._border()}; border-radius:5px;"
        )
        hover_border = self._palette_tokens.get("text", self._border())
        for btn, swatch_val in zip(self.swatch_buttons, self._swatch_values):
            edge = "#66666F" if swatch_val != "#ffffff" else "#C9C9D2"
            btn.setStyleSheet(
                f"QPushButton {{ background:{swatch_val}; border:1px solid {edge};"
                f" border-radius:11px; padding:0px; }}"
                f"QPushButton:hover {{ border:2px solid {hover_border}; }}"
            )
        if self.hex_edit.text().upper() != value.upper():
            self._syncing = True
            self.hex_edit.setText(value.upper())
            self._syncing = False

    def _on_hex(self):
        if self._syncing:
            return
        text = self.hex_edit.text().strip()
        colour = QColor(text)
        if colour.isValid() and len(text) == 7:
            self.set_colour(colour, "hex")
        else:
            self.hex_edit.setText(self.state.color.upper())

    def _border(self) -> str:
        return self._palette_tokens.get("border", "#34343A")

    # ------------------------------------------------------------------
    # Modes / extras
    # ------------------------------------------------------------------
    def _set_subtab(self, index: int):
        self.extra_stack.setCurrentIndex(index)
        titles = ("Per-Key paint", "Screen Sync", "Music Sync")
        hints = (
            "Ctrl-click keys · paint one at a time",
            "Host-side sampling · local only",
            "Host-side loopback · local only",
        )
        self.context_title.setText(titles[index])
        self.extra_hint.setText(hints[index])

    def _update_context_visibility(self):
        index = {"per_key": 0, "screen": 1, "music": 2}.get(self.state.effect)
        self.context.setVisible(index is not None)
        if index is not None:
            self._set_subtab(index)

    def _sync_colour_toggle(self):
        effect = self.state.effect
        self._syncing = True
        if effect in SINGLE_COLOUR:
            self.colour_toggle.setEnabled(True)
            self.colour_toggle.setChecked(True)
            self.colour_hint.setText("Fixed colour — switch off for the effect palette")
            self.colour_editor.setEnabled(True)
        elif effect in PALETTE_EFFECTS:
            self.colour_toggle.setEnabled(True)
            self.colour_toggle.setChecked(False)
            self.colour_hint.setText("Effect palette — switch on to use a fixed colour")
            self.colour_editor.setEnabled(False)
        else:
            self.colour_toggle.setEnabled(False)
            self.colour_toggle.setChecked(False)
            self.colour_hint.setText("This mode does not use a single colour")
            self.colour_editor.setEnabled(False)
        self._syncing = False

    def _on_colour_toggled(self, checked: bool):
        if self._syncing:
            return
        if checked:
            if self.state.effect not in SINGLE_COLOUR:
                self.select_effect("solid")
        elif self.state.effect in SINGLE_COLOUR:
            self.select_effect("rainbow")
        self._sync_colour_toggle()

    def select_effect(self, key: str) -> bool:
        if key == "screen":
            if not ScreenSampler.available():
                QMessageBox.warning(
                    self, "Screen sync unavailable",
                    "Pillow is not installed.\n\npip install Pillow",
                )
                self._check_mode(self.state.effect)
                return False
        if key == "music":
            if not self.enable_audio():
                self._check_mode(self.state.effect)
                return False
        elif self.audio is not None:
            self.stop_audio()
        if key == "per_key":
            self._seed_per_key()

        self.state.effect = key
        self._check_mode(key)
        self._update_extras_status()
        self._update_context_visibility()
        self._sync_colour_toggle()
        self.keyboard.refresh_now()
        return True

    def _check_mode(self, key: str):
        btn = self.mode_buttons.get(key)
        if btn is not None:
            btn.setChecked(True)

    def _seed_per_key(self):
        if self.state.per_key:
            return
        for key in core.KEYS:
            rgb = self.keyboard._colors[key.led]
            self.state.per_key[key.led] = core.rgb_to_hex(rgb)

    def enable_audio(self) -> bool:
        if self.audio and self.audio.running:
            return True
        if not AudioReactive.available():
            QMessageBox.warning(
                self, "Music-reactive unavailable",
                "Install numpy and soundcard:\n\npip install numpy soundcard",
            )
            return False
        if not music_permission(self):
            return False
        try:
            audio = AudioReactive(self.state)
            audio.start()
            self.audio = audio
            self.audio_device.setText(f"Loopback: {audio.device_name}")
            self.music_btn.setText("Audio enabled")
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Audio unavailable", str(exc))
            return False

    def stop_audio(self):
        if self.audio is not None:
            self.audio.stop()
            self.audio = None
            self.music_btn.setText("Enable audio")
            self.audio_device.setText("Audio not enabled")

    def _toggle_music(self):
        if self.audio and self.audio.running:
            self.stop_audio()
            if self.state.effect == "music":
                self.select_effect("solid")
        else:
            if self.enable_audio():
                self.select_effect("music")

    def _update_meters(self):
        if not hasattr(self, "meter_bars"):
            return
        for key, bar in self.meter_bars.items():
            bar.setValue(int(max(0.0, min(1.0, getattr(self.state, key))) * 100))

    def _update_extras_status(self):
        if not hasattr(self, "screen_status"):
            return
        self.screen_status.setText("Available" if ScreenSampler.available() else "Pillow missing")
        self.screen_btn.setEnabled(ScreenSampler.available())
        if self.audio and self.audio.running:
            self.music_btn.setText("Audio enabled")
        else:
            self.music_btn.setText("Enable audio")
        self.paint_count.setText(f"{len(self.state.per_key)} keys")
        self.paint_hint_swatch.setStyleSheet(
            f"background:{self.state.color}; border:1px solid {self._border()}; border-radius:5px;"
        )

    # ------------------------------------------------------------------
    # Per-key
    # ------------------------------------------------------------------
    def _on_key_clicked(self, led: int):
        self.state.trigger_key(led)
        if self.state.effect in {"ripple", "ray", "laser", "point", "diffusion"}:
            self.keyboard.refresh_now()
        on_per_key = self.extra_stack.currentIndex() == 0 or self.state.effect == "per_key"
        if not on_per_key or led not in core.KEY_LED_SET:
            return
        current = self.state.per_key.get(led, self.state.color)
        colour = QColorDialog.getColor(QColor(current), self, f"Colour for LED 0x{led:02X}")
        if not colour.isValid():
            return
        self._push_undo()
        if self.state.effect != "per_key":
            self.select_effect("per_key")
        self.state.per_key[led] = colour.name()
        self._update_extras_status()
        self.keyboard.refresh_now()

    def _push_undo(self):
        self._undo.append(dict(self.state.per_key))
        if len(self._undo) > 20:
            self._undo.pop(0)

    def _paint_all(self):
        self._push_undo()
        if self.state.effect != "per_key":
            self.select_effect("per_key")
        for key in core.KEYS:
            self.state.per_key[key.led] = self.state.color
        self._update_extras_status()
        self.keyboard.refresh_now()

    def _paint_selection(self):
        leds = set(self.keyboard.selection) & core.KEY_LED_SET
        if not leds:
            self.extra_hint.setText("Select at least one key on the board first")
            return
        self._push_undo()
        if self.state.effect != "per_key":
            self.select_effect("per_key")
        for led in leds:
            self.state.per_key[led] = self.state.color
        self._update_extras_status()
        self.keyboard.refresh_now()

    def _undo_paint(self):
        if not self._undo:
            return
        self.state.per_key = self._undo.pop()
        self._update_extras_status()
        self.keyboard.refresh_now()

    def _clear_paint(self):
        self._push_undo()
        self.state.per_key = {}
        self._update_extras_status()
        self.keyboard.refresh_now()

    # ------------------------------------------------------------------
    # State / theme / lifecycle
    # ------------------------------------------------------------------
    def apply_state_to_ui(self):
        self._syncing = True
        self.bright.setValue(self.state.brightness)
        self.speed.setValue(self.state.speed)
        self.bright_value.setText(f"{self.state.brightness}%")
        self.speed_value.setText(f"{self.state.speed}%")
        colour = QColor(self.state.color)
        self.wheel.set_color(colour)
        for spin, part in zip(self.rgb_spins, (colour.red(), colour.green(), colour.blue())):
            spin.setValue(part)
        self._syncing = False
        self._paint_colour_widgets()
        self._check_mode(self.state.effect)
        self._update_context_visibility()
        self._sync_colour_toggle()
        self._update_extras_status()
        self.keyboard.refresh_now()

    def apply_palette(self, tokens: dict[str, str]):
        self._palette_tokens = tokens
        self.keyboard.set_palette(tokens)
        self.colour_toggle.set_palette(tokens)
        self._paint_colour_widgets()

    def set_streaming(self, streaming: bool):
        self._streaming = streaming
        self.start_btn.setEnabled(not streaming)
        self.stop_btn.setEnabled(streaming)
        self.status_chip.setText("Streaming" if streaming else "Preview")
        self.status_chip.setProperty("state", "live" if streaming else "")
        self.status_chip.style().unpolish(self.status_chip)
        self.status_chip.style().polish(self.status_chip)
        self.status_chip.setToolTip(
            "Streaming command 0x88" if streaming
            else "Preview only · nothing is sent until you start"
        )

    def set_page_status(self, text: str):
        self.status_chip.setToolTip(text)

    def shutdown(self):
        self.stop_audio()
