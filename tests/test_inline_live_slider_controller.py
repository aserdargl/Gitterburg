from __future__ import annotations

import os
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit

from ui_components.inline_live_slider_controller import (
    InlineLiveSliderBinding,
    InlineLiveSliderController,
)
from ui_components.mode_page_core_mixin import ModePageCoreMixin
from constants import MESH_SPACING_MAX_MM, MESH_SPACING_MIN_MM


def _application() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _format_value(value: float, _integer: bool) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def test_enabled_label_opens_one_popup_and_updates_source() -> None:
    """An enabled parameter label must expose a synchronized Live slider."""
    _application()
    enabled = True
    previews = []
    label = QLabel("Density")
    source = QLineEdit("2")
    controller = InlineLiveSliderController()
    binding = InlineLiveSliderBinding(
        "Normal", source, "Density", 0.0, 10.0, 100.0, False, 12,
        _format_value, lambda: previews.append(True), lambda: enabled,
    )
    controller.bind(label, binding)

    QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    controller._active_row.slider.setValue(350)

    assert controller._popup is not None
    assert controller._popup.windowFlags() & Qt.WindowType.Popup
    assert source.text() == "3.5"
    assert previews == [True]
    controller.close()


def test_disabling_mode_closes_contextual_slider() -> None:
    """Turning Live off must close the active contextual slider."""
    _application()
    label = QLabel("Radius")
    source = QLineEdit("1")
    controller = InlineLiveSliderController()
    binding = InlineLiveSliderBinding(
        "Normal", source, "Radius", 0.1, 20.0, 100.0, False, 12,
        _format_value, lambda: None, lambda: True,
    )
    controller.bind(label, binding)
    QTest.mouseClick(label, Qt.MouseButton.LeftButton)

    controller.set_mode_enabled("Normal", False)

    assert controller._popup is None
    assert label.cursor().shape() == Qt.CursorShape.ArrowCursor


def test_mesh_slider_uses_physical_spacing_range() -> None:
    """Mesh spacing must not fall back to the removed grid-point slider range."""
    unit = SimpleNamespace(text=lambda: "mm")
    host = ModePageCoreMixin()
    host.app = SimpleNamespace(
        input_meta={"Normal_mesh": {"base_text": "Mesh Spacing", "unit": unit}}
    )

    spec = host._slider_spec_for_input("Normal_mesh")

    assert spec == (MESH_SPACING_MIN_MM, MESH_SPACING_MAX_MM, 1000, False)
