"""Exercise the approved two-panel shell and real Qt command connections."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QSplitter

from ui_components.command_bar_constants import INSPECTOR_DEFAULT_WIDTH


@pytest.fixture(scope="module")
def window(tmp_path_factory):
    """Create the real application with isolated settings and no VTK render window."""
    from main_ui import GitterburgApp
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState
    from branding import active_brand
    app = QApplication.instance() or QApplication([])
    if not QFontDatabase.families() and os.name == "nt":
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(active_brand().app_data_environment_variable, str(tmp_path_factory.mktemp("workbench")))
        patch.setattr("services.app_data_paths._legacy_file_candidates", lambda name: ())
        patch.setattr(GitterburgApp, "check_for_updates_silent", lambda self: None)
        patch.setattr(GitterburgApp, "_initialize_preview_viewport", lambda self: None)
        patch.setattr(GitterburgApp, "_schedule_left_panel_state_save", lambda self: None)
        dependencies = build_default_main_window_dependencies(generate_region_model, generate_region_project, replace_region_in_project_model)
        instance = GitterburgApp(dependencies, MainWindowInitialState())
        instance.show()
        app.processEvents()
        yield instance
        instance.close()
        instance.deleteLater()
        app.processEvents()


def settle():
    """Allow queued layout and language updates to complete."""
    QTest.qWait(100)
    QApplication.processEvents()


def test_production_selector_is_next_to_output_and_changes_request(window, monkeypatch):
    """The real shared control must feed CAD into the generation request."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    settle()
    button = window.production_model_btn
    original_width = button.width()
    assert button.text() == "Model: Mesh"
    assert button.x() >= window.sticky_output_btn.x() + window.sticky_output_btn.width()
    button.menu().actions()[1].trigger()
    settle()
    assert button.text() == "Model: CAD"
    assert button.width() == original_width
    assert window._collect_mode_values("Normal")["production_model"] == "cad"
    monkeypatch.setattr(window, "_apply_auto_mesh_resolution", lambda *args: pytest.fail("mesh sizing restored"))
    request = window._prepare_generation_request("Normal", False)
    assert request.values["production_model"] == "cad"
    button.menu().actions()[0].trigger()
    settle()
    assert button.text() == "Model: Mesh"
    assert button.width() == original_width
    assert window._collect_mode_values("Normal")["production_model"] == "mesh"


@pytest.mark.parametrize("size", [(1360, 880), (1120, 700)])
@pytest.mark.parametrize("family,mode", [("lattice", "Normal"), ("lattice", "Hybrid"), ("tpms", "Custom Field"), ("multiple", "Multiple"), ("texture", "Texture Studio"), ("printing", "FDM")])
def test_commands_fit_on_one_bottom_row(window, size, family, mode):
    """Every visible command must stay below the two panes, without overlap or clipping."""
    window.resize(*size)
    window.switch_main_tab(family)
    window.switch_sub_tab(mode)
    settle()
    bar = window.feature_workbench.command_bar
    assert window.width() == size[0]
    assert window.content_splitter.count() == 2
    assert window.content_splitter.widget(0) is window.left_panel
    assert not window.left_panel.findChildren(QSplitter)
    assert bar.mapTo(window, QPoint()).y() >= window.content_splitter.mapTo(window, QPoint()).y() + window.content_splitter.height()
    buttons = [b for b in bar.findChildren(QPushButton) if b.isVisibleTo(bar)]
    selector = window.production_model_btn
    if selector.isVisibleTo(bar):
        assert selector.parentWidget().rect().contains(selector.geometry())
    rectangles = [b.geometry().translated(b.parentWidget().mapTo(bar, QPoint())) for b in buttons]
    assert all(bar.rect().contains(rect) for rect in rectangles)
    assert max(rect.center().y() for rect in rectangles) - min(rect.center().y() for rect in rectangles) <= 2
    assert all(not first.intersects(second) for index, first in enumerate(rectangles) for second in rectangles[index + 1:]), [(b.text(), r.getRect(), b.minimumWidth(), b.maximumWidth(), b.property("commandWidth"), b.font().toString()) for b, r in zip(buttons, rectangles)]


def test_width_survives_modes_and_ignores_old_rail_settings(window):
    """Legacy per-mode widths cannot restore the removed rail or make the inspector jump."""
    window._restore_input_panel_widths({"input_panel_widths_by_mode": {"Normal": 600, "Hybrid": 690}})
    assert window.inspector_width == INSPECTOR_DEFAULT_WIDTH
    window._set_input_panel_width(400, remember_manual=True)
    for family, mode in (("lattice", "Normal"), ("tpms", "Custom Field"), ("lattice", "Hybrid")):
        window.switch_main_tab(family)
        window.switch_sub_tab(mode)
        settle()
        assert window.content_splitter.sizes()[0] == 400
    state = window._collect_left_panel_state()
    assert state["inspector_width"] == 400
    assert "input_panel_widths_by_mode" not in state


@pytest.mark.parametrize("width", [1360, 1120])
def test_bottom_groups_keep_requested_left_aligned_order(window, width):
    """Generation, mesh, and feature actions must not return to spread-out groups."""
    window.resize(width, 880)
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    settle()
    bar = window.feature_workbench.command_bar
    controls = [window.sticky_preview_btn, window.sticky_generate_btn, window.sticky_output_btn, window.sticky_actions_group, window.feature_workbench.history_button]
    positions = [control.mapTo(bar, QPoint()).x() for control in controls]
    assert positions == sorted(positions)
    assert positions[0] == bar.contentsRect().left() + bar.layout().contentsMargins().left()
    assert positions[-1] - (positions[-2] + window.sticky_actions_group.width()) == bar.layout().spacing()


def test_generation_and_preview_keep_distinct_connections(window, monkeypatch):
    """Clicking the relocated primary buttons must call their original generation paths."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    calls = []
    monkeypatch.setattr(window, "run_generator", lambda mode: calls.append(("generate", mode)))
    monkeypatch.setattr(window, "run_parametric_generator", lambda mode: calls.append(("parametric", mode)))
    QTest.mouseClick(window.sticky_generate_btn, Qt.MouseButton.LeftButton)
    QTest.mouseClick(window.sticky_preview_btn, Qt.MouseButton.LeftButton)
    assert calls == [("generate", "Normal"), ("parametric", "Normal")]


def test_right_camera_and_axes_use_same_camera(window, monkeypatch):
    """Right-side views and all six axes must call the central camera handler."""
    calls = []
    monkeypatch.setattr(window, "set_camera_view", calls.append)
    for name in ("Iso", "Front", "Top"):
        window.view_buttons[name].click()
    for name, button in window.axis_view_buttons.items():
        button.click()
    assert calls == ["Iso", "Front", "Top", "X", "X'", "Y", "Y'", "Z", "Z'"]


def test_right_groups_retain_controls_and_export_choices(window):
    """All three groups stay directly accessible at the right edge."""
    from PySide6.QtWidgets import QScrollArea
    from ui_components.right_toolbar_controls import RIGHT_TOOLBAR_SCROLL_OBJECT_NAME
    rack = window.right_panel.findChild(QScrollArea, RIGHT_TOOLBAR_SCROLL_OBJECT_NAME)
    for group, child in ((window.view_group, window.render_button), (window.display_group, window.display_mesh_edges_button), (window.axes_group, window.axis_view_buttons["Z"])):
        assert rack.isAncestorOf(group)
        assert group.isAncestorOf(child)
        assert group.isVisible()
    assert not hasattr(window, "viewport_toolbar")
    assert [a.text() for a in window.sticky_output_btn.menu().actions()] == ["Surface", "STL", "3MF", "FEM Mesh", "STEP"]


def test_output_stl_action_selects_format_and_uses_shared_export(window, tmp_path, monkeypatch):
    """The direct STL action must use the same exact-product export lifecycle."""
    requests = []
    monkeypatch.setattr("ui_components.mesh_export_dialog.get_save_file_name", lambda *args: str(tmp_path / "tpms.stl"))
    monkeypatch.setattr(window, "ensure_product_for_action", lambda action: action())
    monkeypatch.setattr(window, "_start_surface_mesh_export", lambda path, mesh_format: requests.append((path, mesh_format)))
    next(action for action in window.sticky_output_btn.menu().actions() if action.text() == "STL").trigger()
    assert requests == [(str(tmp_path / "tpms.stl"), "STL")]


def test_output_3mf_action_selects_format_and_uses_shared_export(window, tmp_path, monkeypatch):
    """Triggering the actual menu action must retain the shared product/export lifecycle."""
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    requests = []
    monkeypatch.setattr("ui_components.mesh_export_dialog.get_save_file_name", lambda *args: str(tmp_path / "tpms.3mf"))
    monkeypatch.setattr(window, "ensure_product_for_action", lambda action: action())
    monkeypatch.setattr(window, "_start_surface_mesh_export", lambda path, mesh_format: requests.append((path, mesh_format)))
    next(action for action in window.sticky_output_btn.menu().actions() if action.text() == "3MF").trigger()
    assert requests == [(str(tmp_path / "tpms.3mf"), "3MF")]


def test_feature_history_and_mesh_options_open(window):
    """Feature history and tetrahedral options remain accessible from the bottom bar."""
    window.feature_workbench.history_button.click()
    settle()
    assert window.feature_workbench.history_dialog.isVisible()
    window.feature_workbench.history_dialog.close()
    window.mesh_representation_combo.setCurrentIndex(1)
    settle()
    assert not window.mesh_options_button.isHidden()
    window.mesh_representation_combo.setCurrentIndex(0)
    assert window.mesh_options_button.isHidden()


def test_advanced_and_equations_start_collapsed_but_expand(window):
    """Optional parameter sections must be usable, without restoring the old dense default."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    meta = window.page_meta["Normal"]
    for group in (meta["advanced_group"], meta["equation_group"]):
        assert not group.isChecked()
        group.setChecked(True)
        settle()
        assert group.isChecked()
        assert group.height() > 40
        group.setChecked(False)


def test_removed_command_column_has_no_construction_source():
    """The removed column and its old geometry helper must not survive as fallback paths."""
    root = Path(__file__).resolve().parents[1] / "ui_components"
    assert not (root / "vertical_command_button.py").exists()
    assert not (root / "vertical_command_button_constants.py").exists()
    source = (root / "feature_workbench.py").read_text(encoding="utf-8")
    assert "FeatureTreePanel" not in source
    assert "BottomToTop" not in source



def test_collapsing_sample_preserves_conditional_fields(window):
    """Expanding Sample must not resurrect the radius input for a Cuboid."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    sample = window.page_meta["Normal"]["section_titles"]["sample"]
    radius = window.input_meta["Normal_radius"]["row"]
    assert radius.isHidden()
    sample.setChecked(False)
    sample.setChecked(True)
    assert radius.isHidden()


def test_section_header_supports_keyboard_toggle(window):
    """The Advanced section must be usable without a mouse."""
    group = window.page_meta["Normal"]["advanced_group"]
    group.setChecked(False)
    QTest.keyClick(group, Qt.Key.Key_Space)
    assert group.isChecked()
    QTest.keyClick(group, Qt.Key.Key_Return)
    assert not group.isChecked()


@pytest.mark.parametrize("family,mode", [("lattice", "Normal"), ("lattice", "Hybrid"), ("tpms", "Custom Field"), ("tpms", "Wall Layers"), ("porous", "Stochastic Foam"), ("porous", "Spinodal / Cahn-Hilliard"), ("fusion", "Fusion"), ("fusion", "Nested"), ("advanced", "Equation"), ("texture", "Texture Studio"), ("regions", "Region Studio"), ("regions", "Contacts"), ("printing", "FDM")])
def test_inspector_has_no_clipped_horizontal_content(window, family, mode):
    """Long mode forms must fit the shared inspector without a hidden horizontal overflow."""
    from PySide6.QtWidgets import QScrollArea, QWidget
    window.resize(1120, 700)
    window.inspector_width = INSPECTOR_DEFAULT_WIDTH
    window.switch_main_tab(family)
    window.switch_sub_tab(mode)
    settle()
    for scroll in window.left_panel.findChildren(QScrollArea):
        if scroll.isVisible() and scroll.widget() is not None:
            assert scroll.widget().width() <= scroll.viewport().width(), [(w.metaObject().className(), getattr(w, "title", lambda: "")(), w.minimumSizeHint().width()) for w in scroll.widget().findChildren(QWidget) if w.minimumSizeHint().width() > 330]


def test_language_refresh_retains_toolbar_and_inspector_geometry(window):
    """Both supported languages must keep the shared controls in place."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    window.current_language = "TR"
    window.apply_language()
    settle()
    assert window.axes_group.isVisible()
    assert window.display_group.isVisible()
    assert window.page_meta["Normal"]["advanced_group"].title().startswith(">")
    window.current_language = "EN"
    window.apply_language()
