"""The Chunked Mode toggle is labelled in English and shows its state by color."""

from __future__ import annotations

import os

import pytest
from PySide6.QtWidgets import QApplication

from constants import C_BTN_GREEN, C_BTN_RED, PARCALI_BUTTON_LABEL, PARCALI_BUTTON_TOOLTIP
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


def test_button_is_red_when_off_and_green_when_on(window):
    button = window.chunked_generation.button
    assert button.text() == "Chunked Mode"
    previous = button.isChecked()
    try:
        button.setChecked(False)
        QApplication.processEvents()
        assert _background(button) == C_BTN_RED.upper()
        button.setChecked(True)
        QApplication.processEvents()
        assert _background(button) == C_BTN_GREEN.upper()
        if os.environ.get("GB_SAVE_CHUNKED_SHOT"):
            window.feature_workbench.command_bar.grab().save(os.environ["GB_SAVE_CHUNKED_SHOT"])
    finally:
        button.setChecked(previous)
        QApplication.processEvents()


@pytest.mark.parametrize("width", [1280, 1920])
def test_button_stays_at_the_right_end_inside_the_bar(window, width):
    window.resize(width, 900)
    for _ in range(4):
        QApplication.processEvents()
    bar = window.feature_workbench.command_bar
    button = window.chunked_generation.button
    assert button.isVisible()
    assert button.geometry().right() <= bar.width()
    others = [w for w in bar.findChildren(type(button)) if w is not button and w.isVisible() and w.parentWidget() is bar]
    assert all(w.geometry().x() < button.geometry().x() for w in others)
