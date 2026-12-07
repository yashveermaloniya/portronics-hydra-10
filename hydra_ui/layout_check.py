"""Runtime layout verification helpers for Hydra 10 RGB."""

from __future__ import annotations

from PySide6.QtWidgets import QAbstractScrollArea, QScrollArea, QWidget

from hydra_ui.widgets.keyboard import KeyboardWidget


def _describe(widget: QWidget) -> str:
    name = widget.objectName() or type(widget).__name__
    return f"{type(widget).__name__}({name!r})"


def assert_no_overflow(root: QWidget) -> list[str]:
    """Walk all visible widgets under ``root`` and fail if any child exceeds its parent.

    Also verifies keyboard halo/case padding margins and Custom colour centering
    when those widgets are visible. Returns a list of checked invariant notes.
    """
    violations: list[str] = []
    notes: list[str] = []

    def walk(widget: QWidget):
        for child in widget.children():
            if not isinstance(child, QWidget):
                continue
            if child.isWindow() or not child.isVisible():
                continue

            parent = child.parentWidget()
            if parent is not None and parent.isVisible():
                g = child.geometry()
                pw, ph = parent.width(), parent.height()
                is_scroll_content = (
                    parent.objectName() == "qt_scrollarea_viewport"
                    and isinstance(parent.parentWidget(), QAbstractScrollArea)
                )
                if is_scroll_content:
                    if g.x() < 0 or g.x() + g.width() > pw:
                        violations.append(
                            f"Horizontal scroll overflow: {_describe(child)} {g.getRect()} "
                            f"exceeds viewport width {pw}"
                        )
                else:
                    if (
                        g.x() < 0
                        or g.y() < 0
                        or g.x() + g.width() > pw
                        or g.y() + g.height() > ph
                    ):
                        violations.append(
                            f"Overflow: {_describe(child)} {g.getRect()} "
                            f"exceeds parent {_describe(parent)} (0, 0, {pw}, {ph})"
                        )

            if isinstance(child, KeyboardWidget) and child._rects:
                case = child._case
                s = child._last_scale
                req_halo = 1.5 * child._last_blur_radius - 0.5
                margins = (
                    case.left(),
                    case.top(),
                    child.width() - case.right(),
                    child.height() - case.bottom(),
                )
                if min(margins) < req_halo:
                    violations.append(
                        f"Keyboard halo margin {tuple(round(m, 1) for m in margins)} "
                        f"< 1.5*blur ({req_halo:.1f} px)"
                    )
                req_pad = 0.4 * s - 0.5
                for led, r in child._rects.items():
                    pads = (
                        r.left() - case.left(),
                        r.top() - case.top(),
                        case.right() - r.right(),
                        case.bottom() - r.bottom(),
                    )
                    if min(pads) < req_pad:
                        violations.append(
                            f"Key LED {led} case padding {tuple(round(p, 1) for p in pads)} "
                            f"< 0.4u ({req_pad:.1f} px)"
                        )
                rects = list(child._rects.items())
                for i in range(len(rects)):
                    led_a, ra = rects[i]
                    for j in range(i + 1, len(rects)):
                        led_b, rb = rects[j]
                        if ra.intersects(rb):
                            violations.append(f"Overlapping keys: LED {led_a} and LED {led_b}")
                notes.append(
                    f"keyboard scale={s:.1f}px case_pads>=0.4u halo_margins>={min(margins):.1f}px"
                )

            walk(child)

    walk(root)

    # LightingPage specific checks if present on root
    lighting = getattr(root, "lighting_page", None)
    if lighting is not None and lighting.isVisible():
        cards = (lighting.modes_card, lighting.params_card, lighting.colour_card)
        heights = [c.height() for c in cards]
        if max(heights) - min(heights) > 1:
            violations.append(f"Equal card height failed: heights={heights}")

        card = lighting.colour_card
        editor = lighting.colour_editor
        editor_pos = editor.mapTo(card, editor.rect().topLeft())
        inner_cx = editor_pos.x() + editor.width() / 2.0
        card_cx = card.width() / 2.0
        dx = abs(inner_cx - card_cx)
        if dx > 2.0:
            violations.append(
                f"Custom colour inner frame off-centre by {dx:.2f} px "
                f"(inner_cx={inner_cx:.1f}, card_cx={card_cx:.1f})"
            )
        notes.append(f"cards_h={heights[0]}px colour_center_dx={dx:.2f}px")

        inputs = [*lighting.rgb_spins, lighting.hex_edit]
        widths = [w.width() for w in inputs]
        if max(widths) - min(widths) > 2:
            violations.append(f"R/G/B/HEX widths unequal: {widths}")

    if violations:
        raise AssertionError("\n".join(violations))
    return notes
