"""Key Bindings page: host-side remapping, not onboard macro storage."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from backend import rgb_controller as core
from hydra_ui import remap
from hydra_ui.widgets.keyboard import KeyboardWidget

SINGLE_ACTIONS = [
    ("Remap to key", "key"),
    ("Send text", "text"),
    ("Send shortcut", "shortcut"),
    ("Open app / file", "launch"),
    ("Media key", "media"),
]

ACTIONS = [
    *SINGLE_ACTIONS,
    ("Two-step combo (2 functions)", "combo"),
    ("Disable key", "disable"),
]


class _ActionValueWidget(QWidget):
    """Compact value editor for one single action (key/text/shortcut/launch/media)."""

    def __init__(self, allow_disable: bool = True, parent=None):
        super().__init__(parent)
        self.setObjectName("TransparentContainer")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.stack = QStackedWidget()

        self.key_combo = QComboBox()
        self.key_combo.addItems(remap.TARGET_NAMES)
        self.key_combo.setCurrentText("B")
        self.stack.addWidget(self.key_combo)

        self.text_edit = QLineEdit()
        self.text_edit.setPlaceholderText("Text to type, e.g. your email address")
        self.stack.addWidget(self.text_edit)

        self.shortcut_edit = QLineEdit()
        self.shortcut_edit.setPlaceholderText("Shortcut, e.g. Ctrl+Shift+Esc")
        self.stack.addWidget(self.shortcut_edit)

        launch_box = QWidget()
        launch_box.setObjectName("TransparentContainer")
        launch_lay = QHBoxLayout(launch_box)
        launch_lay.setContentsMargins(0, 0, 0, 0)
        launch_lay.setSpacing(6)
        self.launch_edit = QLineEdit()
        self.launch_edit.setPlaceholderText(r"C:\Windows\notepad.exe")
        launch_lay.addWidget(self.launch_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        launch_lay.addWidget(browse)
        self.stack.addWidget(launch_box)

        self.media_combo = QComboBox()
        for value, label in remap.MEDIA_LABELS.items():
            self.media_combo.addItem(label, value)
        self.stack.addWidget(self.media_combo)

        if allow_disable:
            disable_note = QLabel("The key will be swallowed (useful for a broken key).")
            disable_note.setObjectName("Muted")
            disable_note.setWordWrap(True)
            self.stack.addWidget(disable_note)

        lay.addWidget(self.stack)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose an app or file", "", "Programs (*.exe *.bat *.cmd);;All files (*)"
        )
        if path:
            self.launch_edit.setText(path)

    def set_kind_index(self, index: int):
        self.stack.setCurrentIndex(max(0, min(index, self.stack.count() - 1)))

    def load_action(self, action: dict) -> int:
        kind = action.get("type", "key")
        idx = 0
        for i, (_lbl, k) in enumerate(SINGLE_ACTIONS):
            if k == kind:
                idx = i
                break
        self.set_kind_index(idx)
        value = str(action.get("value", ""))
        if kind == "key":
            self.key_combo.setCurrentText(value)
        elif kind == "text":
            self.text_edit.setText(value)
        elif kind == "shortcut":
            self.shortcut_edit.setText(value)
        elif kind == "launch":
            self.launch_edit.setText(value)
        elif kind == "media":
            m_idx = self.media_combo.findData(value)
            if m_idx >= 0:
                self.media_combo.setCurrentIndex(m_idx)
        return idx

    def read_action(self, kind: str, parent_widget: QWidget) -> dict | None:
        if kind == "key":
            return {"type": "key", "value": self.key_combo.currentText()}
        if kind == "text":
            text = self.text_edit.text()
            return {"type": "text", "value": text} if text else None
        if kind == "shortcut":
            text = self.shortcut_edit.text().strip()
            if not text:
                return None
            if remap.parse_shortcut(text) is None:
                QMessageBox.warning(
                    parent_widget,
                    "Shortcut not recognised",
                    "Use names like Ctrl, Shift, Alt, Win and one key, "
                    "for example Ctrl+Shift+Esc or Win+R.",
                )
                return None
            return {"type": "shortcut", "value": text}
        if kind == "launch":
            path = self.launch_edit.text().strip()
            return {"type": "launch", "value": path} if path else None
        if kind == "media":
            return {"type": "media", "value": self.media_combo.currentData()}
        if kind == "disable":
            return {"type": "disable"}
        return None


class KeyBindingsPage(QWidget):
    def __init__(self, state: core.LightingState, engine: core.EffectEngine, parent=None):
        super().__init__(parent)
        self.state = state
        self.engine = engine
        self.remap = remap.RemapEngine()
        self.bindings: dict[str, dict] = remap.load_bindings()
        self.selected_led: int | None = None
        self._palette_tokens: dict[str, str] = {}
        self._build_ui()
        self.refresh_list()
        self.remap.set_bindings(self.bindings)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(9)

        banner = QLabel(
            "⚠  Host-side remapping only. Windows intercepts these keys — on any "
            "keyboard connected to this PC — while Hydra 10 RGB is open; nothing "
            "is stored on the keyboard. It will not work in BIOS, on another PC, "
            "or in elevated apps and some anti-cheat games."
        )
        banner.setObjectName("Banner")
        banner.setWordWrap(True)
        banner.setContentsMargins(12, 8, 12, 8)
        root.addWidget(banner)

        self.board = KeyboardWidget(self.state, self.engine)
        self.board.setMinimumHeight(210)
        self.board.setMaximumHeight(420)
        self.board.keyClicked.connect(self.select_key)
        root.addWidget(self.board, 2)

        master = QHBoxLayout()
        master.setContentsMargins(2, 0, 2, 0)
        self.enable_box = QCheckBox("Enable host-side remapping")
        self.enable_box.toggled.connect(self._toggle)
        master.addWidget(self.enable_box)
        self.status = QLabel("Inactive")
        self.status.setObjectName("Faint")
        master.addSpacing(8)
        master.addWidget(self.status)
        master.addStretch(1)
        note = QLabel("Master switch off = normal typing")
        note.setObjectName("Faint")
        master.addWidget(note)
        root.addLayout(master)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_editor(), 11)
        body.addWidget(self._build_list(), 9)
        root.addLayout(body, 2)

    def resizeEvent(self, event):
        # Keep the keyboard proportional on large screens without squeezing the editor at 720p.
        cap = max(230, min(420, int(self.height() * 0.44)))
        if self.board.maximumHeight() != cap:
            self.board.setMaximumHeight(cap)
        super().resizeEvent(event)

    def _build_editor(self) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(7)

        head = QHBoxLayout()
        title = QLabel("Selected key")
        title.setObjectName("SectionTitle")
        head.addWidget(title)
        head.addSpacing(10)
        self.selected_label = QLabel("Click a key on the board above.")
        self.selected_label.setObjectName("DeviceName")
        head.addWidget(self.selected_label, 1)
        lay.addLayout(head)

        self.fn_note = QLabel(
            "Fn is handled inside the keyboard firmware and never reaches "
            "Windows, so it cannot be remapped host-side."
        )
        self.fn_note.setObjectName("Faint")
        self.fn_note.setWordWrap(True)
        self.fn_note.setVisible(False)
        lay.addWidget(self.fn_note)

        # Trigger + Action row
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.trigger_combo = QComboBox()
        for mod_val, label in remap.MODIFIER_CHOICES:
            self.trigger_combo.addItem(label, mod_val)
        self.trigger_combo.setToolTip(
            "Use Single press for Function 1, or Ctrl/Shift/Alt/Win + Key for a second function"
        )
        self.trigger_combo.currentIndexChanged.connect(self._on_trigger_changed)
        top_row.addWidget(self.trigger_combo, 2)

        self.action_combo = QComboBox()
        for label, kind in ACTIONS:
            self.action_combo.addItem(label, kind)
        self.action_combo.currentIndexChanged.connect(self._show_editor)
        top_row.addWidget(self.action_combo, 3)
        lay.addLayout(top_row)

        self.outer_stack = QStackedWidget()

        # Page 0: single action editor
        self.single_editor = _ActionValueWidget(allow_disable=True)
        self.outer_stack.addWidget(self.single_editor)

        # Page 1: 2-step combo editor (Function 1 + Function 2)
        combo_box = QWidget()
        combo_box.setObjectName("TransparentContainer")
        combo_lay = QVBoxLayout(combo_box)
        combo_lay.setContentsMargins(0, 0, 0, 0)
        combo_lay.setSpacing(6)

        self._step_combos: list[QComboBox] = []
        self._step_editors: list[_ActionValueWidget] = []
        for step_num in (1, 2):
            row = QHBoxLayout()
            row.setSpacing(6)
            lbl = QLabel(f"Step {step_num}")
            lbl.setObjectName("Faint")
            lbl.setFixedWidth(40)
            row.addWidget(lbl)

            kind_cb = QComboBox()
            for label, kind in SINGLE_ACTIONS:
                kind_cb.addItem(label, kind)
            val_ed = _ActionValueWidget(allow_disable=False)
            kind_cb.currentIndexChanged.connect(val_ed.set_kind_index)
            row.addWidget(kind_cb, 2)
            row.addWidget(val_ed, 3)
            combo_lay.addLayout(row)
            self._step_combos.append(kind_cb)
            self._step_editors.append(val_ed)

        delay_row = QHBoxLayout()
        delay_row.setSpacing(6)
        dlbl = QLabel("Delay between steps")
        dlbl.setObjectName("Faint")
        delay_row.addWidget(dlbl)
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 2000)
        self.delay_spin.setSingleStep(25)
        self.delay_spin.setValue(50)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.setFixedWidth(92)
        delay_row.addWidget(self.delay_spin)
        delay_row.addStretch(1)
        combo_lay.addLayout(delay_row)

        self.outer_stack.addWidget(combo_box)
        lay.addWidget(self.outer_stack)

        buttons = QHBoxLayout()
        self.apply_btn = QPushButton("Apply binding")
        self.apply_btn.setProperty("role", "primary")
        self.apply_btn.clicked.connect(self.apply_binding)
        buttons.addWidget(self.apply_btn)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.clicked.connect(self.remove_binding)
        buttons.addWidget(self.remove_btn)
        buttons.addStretch(1)
        lay.addLayout(buttons)

        self.editor_hint = QLabel("")
        self.editor_hint.setObjectName("Faint")
        self.editor_hint.setWordWrap(True)
        lay.addWidget(self.editor_hint)
        lay.addStretch(1)
        return card

    def _build_list(self) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)

        title = QLabel("Active bindings")
        title.setObjectName("SectionTitle")
        lay.addWidget(title)

        self.list = QListWidget()
        self.list.setMinimumHeight(140)
        self.list.itemDoubleClicked.connect(self._list_activated)
        lay.addWidget(self.list, 1)

        row = QHBoxLayout()
        clear = QPushButton("Clear all")
        clear.clicked.connect(self._clear)
        row.addWidget(clear)
        row.addStretch(1)
        lay.addLayout(row)

        self.test_edit = QLineEdit()
        self.test_edit.setPlaceholderText("Test area: click here and press a bound key…")
        lay.addWidget(self.test_edit)

        hint = QLabel(
            "Saved to bindings.json next to the app. Double-click an entry to "
            "edit it. The master switch is always off after a restart."
        )
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        return card

    # ------------------------------------------------------------------
    # Editing
    # ------------------------------------------------------------------
    def _current_binding_key(self) -> str | None:
        if self.selected_led is None:
            return None
        mod = str(self.trigger_combo.currentData() or "")
        return remap.format_binding_key(self.selected_led, mod)

    def select_key(self, led: int, mod: str = ""):
        key = remap.KEY_BY_LED.get(led)
        if key is None:
            return
        self.selected_led = led
        self.board.set_selected(led)
        self.selected_label.setText(f"{remap.key_display(key)}   ·   LED 0x{led:02X}")

        is_fn = remap.KEY_VK.get(led) is None
        self.fn_note.setVisible(is_fn)
        for widget in (
            self.trigger_combo,
            self.action_combo,
            self.outer_stack,
            self.apply_btn,
            self.remove_btn,
        ):
            widget.setEnabled(not is_fn)
        if is_fn:
            self.editor_hint.setText("Not remappable host-side.")
            return

        t_idx = self.trigger_combo.findData(mod)
        self.trigger_combo.blockSignals(True)
        self.trigger_combo.setCurrentIndex(max(0, t_idx))
        self.trigger_combo.blockSignals(False)
        self._load_current_trigger()

    def _on_trigger_changed(self, _index: int):
        if self.selected_led is not None:
            self._load_current_trigger()

    def _load_current_trigger(self):
        bkey = self._current_binding_key()
        action = self.bindings.get(bkey) if bkey else None
        if action:
            self._load_action(action)
            self.editor_hint.setText("This trigger already has a binding; Apply updates it.")
        else:
            self.action_combo.setCurrentIndex(0)
            self._show_editor(0)
            self.editor_hint.setText("Choose a trigger and action (or 2-step combo), then Apply.")
        self.remove_btn.setEnabled(bool(action))

    def _load_action(self, action: dict):
        kind = action.get("type", "key")
        for i, (_label, value) in enumerate(ACTIONS):
            if value == kind:
                self.action_combo.setCurrentIndex(i)
                self._show_editor(i)
                break
        if kind == "combo":
            steps = action.get("steps") or []
            for idx, (cb, ed) in enumerate(zip(self._step_combos, self._step_editors)):
                step = steps[idx] if idx < len(steps) and isinstance(steps[idx], dict) else {}
                s_idx = ed.load_action(step)
                cb.setCurrentIndex(s_idx)
            self.delay_spin.setValue(int(action.get("delay_ms", 50)))
        else:
            self.single_editor.load_action(action)

    def _show_editor(self, index: int):
        kind = self.action_combo.itemData(index)
        if kind == "combo":
            self.outer_stack.setCurrentIndex(1)
            return
        self.outer_stack.setCurrentIndex(0)
        # Map top-level ACTIONS index to single_editor stack index
        if kind == "disable":
            self.single_editor.set_kind_index(len(SINGLE_ACTIONS))
        else:
            for i, (_lbl, k) in enumerate(SINGLE_ACTIONS):
                if k == kind:
                    self.single_editor.set_kind_index(i)
                    break

    def _current_action(self) -> dict | None:
        kind = self.action_combo.currentData()
        if kind == "combo":
            steps: list[dict] = []
            for cb, ed in zip(self._step_combos, self._step_editors):
                s_kind = str(cb.currentData())
                step = ed.read_action(s_kind, self)
                if step is None:
                    return None
                steps.append(step)
            return {
                "type": "combo",
                "steps": steps,
                "delay_ms": self.delay_spin.value(),
            }
        return self.single_editor.read_action(str(kind), self)

    def apply_binding(self):
        bkey = self._current_binding_key()
        if bkey is None:
            self.editor_hint.setText("Click a key on the keyboard above first.")
            return
        if remap.KEY_VK.get(self.selected_led) is None:
            return
        action = self._current_action()
        if action is None:
            QMessageBox.warning(self, "Nothing to apply", "Enter a valid value for each step.")
            return
        self.bindings[bkey] = action
        self._persist()
        if self.remap.active:
            self.editor_hint.setText("Binding saved and active — test it in the box on the right.")
        else:
            self.editor_hint.setText(
                "Binding saved! Check 'Enable host-side remapping' above to activate & test it."
            )
        self.remove_btn.setEnabled(True)

    def remove_binding(self):
        bkey = self._current_binding_key()
        if bkey is None:
            return
        if self.bindings.pop(bkey, None) is not None:
            self._persist()
            self.editor_hint.setText("Binding removed.")
            self.remove_btn.setEnabled(False)

    def _clear(self):
        if not self.bindings:
            return
        if QMessageBox.question(
            self, "Clear bindings", f"Remove all {len(self.bindings)} binding(s)?"
        ) != QMessageBox.Yes:
            return
        self.bindings.clear()
        self._persist()

    def _persist(self):
        remap.save_bindings(self.bindings)
        self.remap.set_bindings(self.bindings)
        self.refresh_list()
        self._update_status()

    def refresh_list(self):
        self.list.clear()
        def _sort_key(item: tuple[str, dict]):
            parsed = remap.parse_binding_key(item[0])
            return parsed if parsed is not None else (999, item[0])

        for key, action in sorted(self.bindings.items(), key=_sort_key):
            name = remap.binding_key_display(key)
            item = QListWidgetItem(f"{name}   →   {remap.describe_action(action)}")
            item.setData(Qt.UserRole, key)
            self.list.addItem(item)

    def _list_activated(self, item: QListWidgetItem):
        bkey = item.data(Qt.UserRole)
        if bkey is not None:
            parsed = remap.parse_binding_key(str(bkey))
            if parsed is not None:
                self.select_key(parsed[0], parsed[1])

    # ------------------------------------------------------------------
    # Master switch
    # ------------------------------------------------------------------
    def _toggle(self, enabled: bool):
        if enabled:
            if not self.bindings:
                self.enable_box.setChecked(False)
                QMessageBox.information(
                    self, "No bindings", "Add at least one binding before enabling."
                )
                return
            self.remap.set_bindings(self.bindings)
            if not self.remap.start():
                self.enable_box.setChecked(False)
                QMessageBox.warning(
                    self, "Could not start",
                    self.remap.error or "Windows refused the keyboard hook.",
                )
                return
        else:
            self.remap.stop()
        self._update_status()

    def _update_status(self):
        if self.remap.active:
            self.status.setText(f"Active · {len(self.bindings)} binding(s)")
            self.status.setStyleSheet(f"color: {self._palette_tokens.get('ok', '#4ADE80')};")
        else:
            self.status.setText("Inactive")
            self.status.setStyleSheet(f"color: {self._palette_tokens.get('muted', '#9A9AA5')};")

    # ------------------------------------------------------------------
    def apply_palette(self, tokens: dict[str, str]):
        self._palette_tokens = tokens
        self.board.set_palette(tokens)
        self._update_status()

    def shutdown(self):
        self.remap.stop()
