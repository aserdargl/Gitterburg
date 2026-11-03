"""Regression checks for the shared no-wheel slider policy."""

import ast
import pytest
from source_behavior_fixtures import clean_widgets as clean_widgets
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ui_components.custom_widgets import _NoScrollSlider


ROOT = Path(__file__).resolve().parents[1]


def test_all_application_sliders_use_the_shared_no_scroll_widget() -> None:
    """Direct slider creation must not bypass the centralized wheel policy."""
    offenders = []
    for path in (ROOT / "ui_components").rglob("*.py"):
        if path.name == "custom_widgets.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "QSlider" for node in ast.walk(tree)):
            offenders.append(path.name)
    assert offenders == []


@pytest.mark.usefixtures("clean_widgets")
def test_shared_slider_ignores_mouse_wheel_events() -> None:
    """Hovering a slider must not let the mouse wheel change its value."""
    QApplication.instance() or QApplication([])
    slider = _NoScrollSlider(Qt.Orientation.Horizontal)
    event = _IgnoredWheelEvent()
    slider.setValue(50)
    slider.wheelEvent(event)
    assert slider.value() == 50
    assert event.ignored


class _IgnoredWheelEvent:
    """Minimal wheel event used to observe the shared slider policy."""

    def __init__(self) -> None:
        self.ignored = False

    def ignore(self) -> None:
        """Record that the widget yielded the wheel event."""
        self.ignored = True
