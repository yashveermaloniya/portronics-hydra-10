"""Verify layout constraints and capture screenshots across sizes, themes and DPI."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SIZES = [(1920, 1080), (1366, 768), (1280, 720), (1100, 680)]
SCREENSHOT_SIZES = {(1920, 1080), (1366, 768), (1280, 720)}
THEMES = ["dark", "light"]
DPIS = ["1.0", "1.25", "1.5"]


def print_key_diff():
    from backend import rgb_controller as core
    from hydra_ui.widgets.keyboard import DISPLAY_KEYS

    print("=== Key Position Differences (core.KEYS -> reference geometry) ===")
    for phys, disp in zip(core.KEYS, DISPLAY_KEYS):
        if (phys.row, phys.x, phys.w) != (disp.row, disp.x, disp.w):
            print(
                f"  LED 0x{phys.led:02X} ({phys.label:9s}): "
                f"core=(row={phys.row}, x={phys.x:.2f}u, w={phys.w:.2f}u) -> "
                f"ref=(row={disp.row}, x={disp.x:.2f}u, w={disp.w:.2f}u)"
            )


def _pump(app, duration_s: float = 0.05):
    deadline = time.perf_counter() + duration_s
    while time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.01)


def run_single_dpi(out_dir: Path | None):
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication, QScrollArea

    from hydra_ui.layout_check import assert_no_overflow
    from hydra_ui.main_window import MainWindow
    from hydra_ui.theme import app_font

    dpi = os.environ.get("QT_SCALE_FACTOR", "1.0")
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setFont(app_font())

    win = MainWindow()
    win.show()
    _pump(app, 0.25)

    # Verify two-way sync across wheel, RGB, HEX, swatches, and paint swatch
    lp = win.lighting_page
    lp.select_effect("solid")
    lp.set_colour(QColor("#FF9500"), "test")
    assert [s.value() for s in lp.rgb_spins] == [255, 149, 0]
    assert lp.hex_edit.text().upper() == "#FF9500"
    assert lp.wheel.color().name().upper() == "#FF9500"
    lp.rgb_spins[0].setValue(34)
    lp.rgb_spins[1].setValue(211)
    lp.rgb_spins[2].setValue(238)
    assert lp.hex_edit.text().upper() == "#22D3EE"
    assert lp.wheel.color().name().upper() == "#22D3EE"

    scroll = lp.findChild(QScrollArea)

    for w, h in SIZES:
        for theme in THEMES:
            win.show_page(0)
            win.apply_theme(theme)
            win.resize(w, h)
            _pump(app, 0.08)
            lp.keyboard.repaint()
            app.processEvents()

            notes = assert_no_overflow(win)
            vbar_vis = scroll.verticalScrollBar().isVisible() if scroll else False
            print(
                f"PASS dpi={dpi} size={w}x{h} theme={theme:5s} "
                f"vscroll={str(vbar_vis):5s} | {'; '.join(notes)}"
            )

            if out_dir is not None and (w, h) in SCREENSHOT_SIZES:
                out_dir.mkdir(parents=True, exist_ok=True)
                if scroll:
                    scroll.verticalScrollBar().setValue(0)
                    app.processEvents()
                win.grab().save(str(out_dir / f"verify_{w}x{h}_{theme}.png"))

                if (w, h) == (1280, 720) and theme == "dark" and scroll and vbar_vis:
                    scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
                    app.processEvents()
                    win.grab().save(str(out_dir / f"verify_{w}x{h}_{theme}_scrolled.png"))
                    scroll.verticalScrollBar().setValue(0)

    # Also verify Key Bindings page KeyboardWidget fits without overflow
    win.show_page(2)
    win.resize(1280, 720)
    _pump(app, 0.08)
    win.keybindings_page.board.repaint()
    app.processEvents()
    kb_notes = assert_no_overflow(win)
    print(f"PASS dpi={dpi} size=1280x720 page=keybindings | {'; '.join(kb_notes)}")

    win.close()
    app.processEvents()


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if "--worker" in sys.argv:
        run_single_dpi(out_dir if os.environ.get("QT_SCALE_FACTOR", "1.0") == "1.0" else None)
        return

    print_key_diff()
    for dpi in DPIS:
        env = dict(os.environ)
        env["QT_SCALE_FACTOR"] = dpi
        cmd = [sys.executable, __file__, "--worker"]
        if out_dir is not None:
            cmd.insert(2, str(out_dir))
        res = subprocess.run(cmd, env=env, check=False)
        if res.returncode != 0:
            raise SystemExit(res.returncode)


if __name__ == "__main__":
    main()
