"""Negative controls belong beside the title and drive real requests."""

from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtWidgets import QCheckBox, QPushButton, QVBoxLayout, QWidget
from source_behavior_fixtures import behavior_window, clean_widgets as _clean_widgets  # noqa: F401

clean_widgets = _clean_widgets
from constants import STICKY_ACTIONS_WIDTH
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.mode_pages import ModePageBuilder


def test_negative_button_is_not_in_sticky_action_bar(window):
    assert not hasattr(window, "sticky_negative_btn")
    assert STICKY_ACTIONS_WIDTH > 0
    assert not any(button.text() == "Negative" for button in window.sticky_actions_group.findChildren(QCheckBox))


def test_negative_button_is_placed_below_page_title(clean_widgets):
    builder = ModePageBuilder(SimpleNamespace(current_language="EN", inputs={}, mode_titles={}, _global_dropdown_style=lambda: "", tpms_morphology="Sheet", tpms_solid_phase="positive", _set_tpms_morphology=Mock(), tpms_morphology_selectors={}, current_main_tab="tpms"))
    for mode in ("Normal", "Gradient", "Hybrid", "Custom Field"):
        page = QWidget()
        layout = QVBoxLayout(page)
        title, subtitle = builder._add_mode_page_header(layout, mode, "description", coordinate_selector=True)
        toggle = builder.app.negative_generation_buttons[mode]
        assert isinstance(toggle, QPushButton)
        assert toggle.isCheckable()
        assert toggle.icon().isNull()
        row = toggle.parentWidget()
        assert row.layout().itemAt(0).widget() is toggle
        assert layout.itemAt(0).layout().indexOf(title) >= 0
        assert layout.indexOf(row) == 1
        assert toggle.text() == "Negative"
        assert toggle.accessibleName() == "Negative"


def test_generate_reads_negative_checkbox_state(clean_widgets):
    host = MainWindowGenerationMixin()
    checkbox = QCheckBox()
    host.negative_generation_buttons = {"Normal": checkbox}
    host.placeholder_modes = set()
    host._try_run_region_generation = Mock(return_value=False)
    host._prepare_generation_request = Mock(return_value=None)
    for checked in (True, False):
        checkbox.setChecked(checked)
        for preview in (False, True):
            host.run_generator("Normal", preview=preview)
            host._prepare_generation_request.assert_called_with("Normal", preview, checked)
