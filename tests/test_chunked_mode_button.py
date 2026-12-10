"""The Chunked Mode toggle is labelled in English and shows its state by color."""

from __future__ import annotations

import os

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from constants import C_BTN_GREEN, PARCALI_BUTTON_LABEL, PARCALI_BUTTON_TOOLTIP
from test_bottom_workbench_layout import window as _window

window = _window


def _background(button) -> str:
    """Return the rendered fill color (pseudo-state rules do not reach the palette)."""
    button.repaint()
    QApplication.processEvents()
    image = button.grab().toImage()
    # Sample inside the border, left of the centered label.
    return image.pixelColor(4, image.height() // 2).name().upper()


def test_label_and_tooltip_are_english():
    assert PARCALI_BUTTON_LABEL == "Chunked Mode"
    assert PARCALI_BUTTON_TOOLTIP.isascii()
    assert "Generates" in PARCALI_BUTTON_TOOLTIP


def test_button_is_neutral_when_off_and_green_when_on(window):
    button = window.chunked_generation.button
    assert button.text() == "Chunked: Off"
    previous = button.isChecked()
    try:
        button.setChecked(False)
        QApplication.processEvents()
        assert QColor(_background(button)).saturation() < 50
        button.setChecked(True)
        QApplication.processEvents()
        active = QColor(_background(button))
        assert active.saturation() >= 100
        assert abs(active.hue() - QColor(C_BTN_GREEN).hue()) <= 2
        if os.environ.get("GB_SAVE_CHUNKED_SHOT"):
            window.feature_workbench.command_bar.grab().save(os.environ["GB_SAVE_CHUNKED_SHOT"])
    finally:
        button.setChecked(previous)
        QApplication.processEvents()


@pytest.mark.parametrize("width", [1280, 1920])
def test_button_stays_at_the_end_of_the_commands(window, width):
    window.resize(width, 900)
    for _ in range(4):
        QApplication.processEvents()
    bar = window.feature_workbench.command_bar
    button = window.chunked_generation.button
    assert button.isVisible()
    assert button.geometry().right() == bar.contentsRect().right() - bar.layout().contentsMargins().right()
    others = [w for w in bar.findChildren(type(button)) if w is not button and w.isVisible() and w.parentWidget() is bar]
    assert all(w.geometry().x() < button.geometry().x() for w in others)


def _settle_at(window, width):
    window.resize(width, 900)
    for _ in range(4):
        QApplication.processEvents()


def test_ram_readout_sits_next_to_chunked_toggle_at_its_height(window):
    from ui_components.command_bar_constants import CHUNKED_READOUT_HEIGHT, COMMAND_BUTTON_HEIGHT

    _settle_at(window, 1920)
    controller = window.chunked_generation
    readout, button = controller.panel, controller.button
    assert readout.isVisible()
    assert readout.parentWidget() is window.feature_workbench.command_bar
    assert readout.width() == readout.full_width
    assert readout.height() == CHUNKED_READOUT_HEIGHT
    assert button.height() == COMMAND_BUTTON_HEIGHT
    assert abs(readout.geometry().center().y() - button.geometry().center().y()) <= 1
    assert 0 < button.geometry().left() - readout.geometry().right() <= 12
    assert "Peak" in readout.displayed_text()
    if os.environ.get("GB_SAVE_CHUNKED_SHOT"):
        window.feature_workbench.command_bar.grab().save(os.environ["GB_SAVE_CHUNKED_SHOT"].replace(".png", "_1920.png"))


def test_three_viewport_follows_printing_tabs_without_a_toggle(window, monkeypatch):
    from unittest.mock import Mock
    from PySide6.QtWidgets import QPushButton

    viewport = Mock()
    monkeypatch.setattr(window, "_three_viewport", viewport)
    window.switch_main_tab("lattice")
    state = window._collect_left_panel_state()
    window._apply_left_panel_state_values({**state, "three_viewport": True})
    assert "three_viewport" not in window._collect_left_panel_state()
    assert window.findChild(QPushButton, "ThreeViewportButton") is None
    for tab in ("fdm", "sla", "lattice"):
        window.switch_main_tab(tab)
        window.right_preview_stack.setCurrentWidget(window.geometry_preview_panel)
        viewport.set_enabled.assert_called_with(tab in {"fdm", "sla"})


def test_widest_full_text_fits_inside_the_box(window):
    from ui_components.command_bar_constants import CHUNKED_READOUT_SAMPLE_LINES

    _settle_at(window, 1920)
    readout = window.chunked_generation.panel
    sample = "\n".join(CHUNKED_READOUT_SAMPLE_LINES)
    readout.set_measurements(sample, sample, sample)
    QApplication.processEvents()
    hint = readout.label.sizeHint()
    assert readout.displayed_text() == sample
    assert hint.width() <= readout.label.width()
    assert hint.height() <= readout.height()
    window.chunked_generation.update_measurements()


# Compact command labels retain the tiny resource readout even at 1120 px.
@pytest.mark.parametrize("width,shows_text", [(1120, True), (1360, True), (1600, True)])
def test_narrow_windows_shrink_the_readout_instead_of_overlapping(window, width, shows_text):
    _settle_at(window, width)
    controller = window.chunked_generation
    bar = window.feature_workbench.command_bar
    readout = controller.panel
    buttons = [b for b in bar.findChildren(type(controller.button)) if b.isVisibleTo(bar)]
    rectangles = [b.geometry().translated(b.parentWidget().mapTo(bar, QPoint())) for b in buttons]
    readout_rect = readout.geometry()
    assert all(not readout_rect.intersects(rect) for rect in rectangles)
    assert readout_rect.right() < controller.button.geometry().left()
    assert "RAM" in readout.toolTip()
    if shows_text:
        assert readout.displayed_text() in {readout._full_text, readout._compact_text, readout._tiny_text}
        assert readout.label.sizeHint().width() <= readout.label.width()
    else:
        assert readout.displayed_text() == ""
    if os.environ.get("GB_SAVE_CHUNKED_SHOT"):
        bar.grab().save(os.environ["GB_SAVE_CHUNKED_SHOT"].replace(".png", f"_{width}.png"))
