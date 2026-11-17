from source_behavior_fixtures import behavior_window as behavior_window
"""Inspect the assembled command rows and their actual Qt actions."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QPushButton, QWidget
from constants import MESH_UNIT_COMBO_WIDTH, STICKY_MESH_INPUT_WIDTH
from source_behavior_fixtures import containing_layout, select_mode, clean_widgets as clean_widgets
from ui_components.main_window_layout import MainWindowLayoutMixin
from ui_components.collapsible_group_box import CollapsibleGroupBox


def test_status_action_row_has_no_generation_controls(window):
    status = window.status_frame
    for button in (window.sticky_preview_btn, window.sticky_generate_btn, window.sticky_output_btn):
        assert not status.isAncestorOf(button)
    assert status.isAncestorOf(window.status_stop_button)


def test_properties_height_excludes_the_separate_tools_row(window):
    window._sync_left_panel_stack_height()
    assert window.stacked_widget.height() == window._property_stack_available_height()
    assert not window.left_panel.isAncestorOf(window.sticky_actions_group)


def test_properties_owns_its_full_column_without_legacy_spacer(window):
    layout = window.left_panel.layout()
    index = layout.indexOf(window.stacked_widget)
    assert index >= 0 and layout.stretch(index) == 1
    assert not hasattr(window, "left_panel_content_spacer")


def test_header_does_not_restore_the_removed_solid_lattice_strip(window):
    assert not hasattr(window, "solid_primitive_toolbar")
    from pathlib import Path
    for name in ("solid_primitive_toolbar.py", "solid_primitive_toolbar_constants.py", "lattice_command_constants.py", "solid_lattice_icons.py"):
        assert not Path("ui_components", name).exists()


@pytest.mark.usefixtures("clean_widgets")
def test_collapsible_titles_do_not_force_horizontal_overflow():
    group = CollapsibleGroupBox("A very long title that must not expand the Properties panel" * 3)
    row = group.layout()
    content = QWidget()
    content.setFixedWidth(100)
    row.addWidget(content)
    group.setChecked(True)
    assert group.minimumSizeHint().width() == row.minimumSize().width()


def test_resize_refresh_does_not_force_synchronous_full_repaints():
    central = SimpleNamespace(update=Mock(), repaint=Mock())
    layout = Mock()
    host = SimpleNamespace(_sync_left_panel_stack_height=Mock(), left_panel=SimpleNamespace(layout=lambda: layout), centralWidget=lambda: central,
                           workbench_toolbar=SimpleNamespace(fit_navigation=Mock()), navigation_builder=SimpleNamespace(fit_sub_tabs=Mock()))
    MainWindowLayoutMixin._apply_layout_refresh(host)
    central.update.assert_called_once_with()
    central.repaint.assert_not_called()
    layout.activate.assert_called_once_with()


def test_p_preview_precedes_generate_and_uses_preview_path(window, monkeypatch):
    select_mode(window, "lattice", "Normal")
    calls = []
    monkeypatch.setattr(window, "run_parametric_generator", lambda mode: calls.append(mode))
    row = containing_layout(window.generation_actions_group.layout(), window.sticky_preview_btn)
    assert row.indexOf(window.sticky_preview_btn) < row.indexOf(window.sticky_generate_btn)
    assert window.sticky_preview_btn.text() == "P"
    from ui_components.sticky_actions_bar import _make_preview_button
    probe = _make_preview_button(window)
    probe.setParent(window)
    assert "mesh-free beam geometry" in probe.toolTip()
    window.sticky_preview_btn.click()
    assert calls == ["Normal"]


def test_export_actions_keep_surface_fem_and_step_paths_distinct(window, monkeypatch):
    calls = []
    # Each menu widget invokes a dedicated owner method; replace the export dependencies.
    monkeypatch.setattr(window, "_save_current_surface_mesh", lambda value: calls.append("surface"))
    monkeypatch.setattr(window.page_builder, "open_fem_mesh_dialog", lambda: calls.append("fem"))
    monkeypatch.setattr(window, "_select_step_solid_filename", lambda: calls.append("step") or "")
    monkeypatch.setattr(window, "current_mesh", object())
    menu = window.sticky_output_btn.menu()
    buttons = menu.actions()
    labels = [button.text() for button in buttons]
    assert labels.index("Surface") < labels.index("FEM Mesh") < labels.index("STEP")
    for label in ("Surface", "FEM Mesh", "STEP"):
        buttons[labels.index(label)].trigger()
    assert calls == ["surface", "fem", "step"]
    assert window.sticky_mesh_input.width() == STICKY_MESH_INPUT_WIDTH == 54


def test_solid_phase_right_click_path_stays_removed(window):
    assert window.sticky_generate_btn.actions() == []
    assert window.sticky_generate_btn.contextMenuPolicy() != Qt.ActionsContextMenu
    assert not hasattr(window, "_show_generate_context_menu")


def test_mesh_unit_dropdown_uses_compact_shared_width(window):
    assert window.sticky_mesh_unit_combo.width() == MESH_UNIT_COMBO_WIDTH <= 32
    from constants import MESH_UNIT_COMBO_COMPACT_PROPERTY
    combos = [combo for combo in window.findChildren(QComboBox) if combo.property(MESH_UNIT_COMBO_COMPACT_PROPERTY)]
    assert len(combos) >= 2
    assert all(combo.width() == MESH_UNIT_COMBO_WIDTH for combo in combos)


def test_active_generate_button_is_removed(window):
    select_mode(window, "lattice", "Multiple")
    assert not hasattr(window, "sticky_generate_active_btn")
    assert not any(button.text() == "A.Generate" for button in window.findChildren(QPushButton))


def test_auto_mesh_replaces_sticky_mesh_label(window):
    row = window.sticky_actions_group.layout()
    assert row.indexOf(window.sticky_mesh_auto_btn) < row.indexOf(window.sticky_mesh_input)
    assert not hasattr(window, "sticky_mesh_label")
    assert window.sticky_cad_mesh_btn.text() == "Mesh"


def test_display_group_owns_mesh_edges_toggle(window):
    assert window.display_group.isAncestorOf(window.display_mesh_edges_button)
    assert containing_layout(window.display_group.layout(), window.display_mesh_edges_button) is not None


def test_display_mesh_edges_toggle_is_blue_only_when_checked(window):
    from constants import C_BTN_BLUE
    button = window.display_mesh_edges_button
    original = button.isChecked()
    try:
        images = []
        for checked in (False, True):
            button.setChecked(checked)
            images.append(button.grab().toImage())
        def blue_pixels(image):
            return sum(image.pixelColor(x, y).name().lower() == C_BTN_BLUE.lower() for x in range(image.width()) for y in range(image.height()))
        assert blue_pixels(images[1]) > blue_pixels(images[0])
    finally:
        button.setChecked(original)


def test_status_bar_text_is_selectable(window):
    assert window.status.findChild(QLabel).textInteractionFlags() & Qt.TextSelectableByMouse
    assert window.status.findChild(QLabel).textInteractionFlags() & Qt.TextSelectableByKeyboard
    assert window.status.focusPolicy() == Qt.ClickFocus
    assert window.status.cursor().shape() == Qt.IBeamCursor


def test_status_stop_button_follows_sound_button(window):
    row = window.status_frame.layout()
    assert row.indexOf(window.status_message_button) < row.indexOf(window.sound_button) < row.indexOf(window.status_stop_button)


def test_status_stop_only_uses_the_shared_stop_owner(window, monkeypatch):
    model = object()
    monkeypatch.setattr(window, "current_model", model)
    cancel = Mock(return_value=False)
    monkeypatch.setattr(window, "cancel_active_background_tasks", cancel)
    monkeypatch.setattr(window, "cancel_active_generation", lambda: False)
    monkeypatch.setattr(window.page_builder, "cancel_region_generation", lambda: False)
    window.spinner.setRange(0, 0)
    window.spinner.show()
    assert window.status_stop_button.isHidden()
    assert window.sticky_generate_btn.text() == "Stop"
    window.sticky_generate_btn.click()
    cancel.assert_called_once_with()
    assert window.current_model is model
    window.spinner.setRange(0, 100)
    window.spinner.hide()


def test_contextual_model_and_camera_controls_remain_available(window):
    from ui_components.render_camera_constants import CAMERA_VIEW_BUTTON_NAMES
    assert window.generation_actions_group.isAncestorOf(window.sticky_preview_btn)
    assert window.generation_actions_group.isAncestorOf(window.sticky_output_btn)
    assert set(CAMERA_VIEW_BUTTON_NAMES) <= set(window.view_buttons)
    assert all(window.view_group.isAncestorOf(window.view_buttons[name]) for name in CAMERA_VIEW_BUTTON_NAMES)
