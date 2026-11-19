
"""Exercise the approved two-panel shell and real Qt command connections."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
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
        try:
            yield instance
        finally:
            dispose_window(instance)


def dispose_window(instance):
    """Destroy the Qt tree before the next host enters processEvents()."""
    from shiboken6 import isValid

    instance.close()
    app = QApplication.instance()
    for name in ("_combo_scroll_filter", "_readable_tooltip_filter"):
        event_filter = getattr(instance, name, None)
        if event_filter is not None:
            app.removeEventFilter(event_filter)
            if event_filter.parent() is None:
                event_filter.deleteLater()
    instance.deleteLater()
    # processEvents() alone does not deliver DeferredDelete without exec().
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()
    assert not isValid(instance), "The offscreen application host leaked its Qt tree"


def settle():
    """Allow queued layout and language updates to complete."""
    QTest.qWait(100)
    QApplication.processEvents()


def test_auto_mesh_quality_updates_display_and_generation_and_restores(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    window.sticky_mesh_auto_btn.setChecked(True)
    combo = window.sticky_mesh_quality_combo
    combo.setCurrentIndex(combo.findData("moderate"))
    moderate = window.get_val("Normal_mesh")
    try:
        combo.setCurrentIndex(combo.findData("fine"))
        fine = window.get_val("Normal_mesh")
        assert fine == pytest.approx(moderate * 0.75)
        assert window.sticky_mesh_input.value() == pytest.approx(fine, abs=0.0005)
        values = {"cell": window.get_val("Normal_cell")}
        generated = window._apply_auto_mesh_resolution("Normal", values)
        assert generated["mesh"] == pytest.approx(fine)
        assert generated["auto_mesh_quality"] == "fine"
        saved = window._collect_left_panel_state()
        assert saved["inputs"]["auto_mesh_quality"] == "Fine"
        combo.setCurrentIndex(combo.findData("coarse"))
        assert window.get_val("Normal_mesh") == pytest.approx(moderate * 1.5)
        window._apply_left_panel_input_values(saved["inputs"], saved["version"], {"auto_mesh_quality"})
        assert combo.currentData() == "fine"
        assert window.get_val("Normal_mesh") == pytest.approx(fine)
        window.sticky_mesh_auto_btn.setChecked(False)
        assert not combo.isEnabled()
        manual = window.get_val("Normal_mesh")
        combo.setCurrentIndex(combo.findData("coarse"))
        assert window.get_val("Normal_mesh") == manual
        assert window._apply_auto_mesh_resolution("Normal", {"mesh": manual}) == {"mesh": manual}
    finally:
        combo.setCurrentIndex(combo.findData("moderate"))
        window.sticky_mesh_auto_btn.setChecked(True)


@pytest.mark.parametrize("size", [(1360, 880), (1120, 700)])
def test_surface_workspaces_share_fixed_generation_slots(window, monkeypatch, size):
    """Real shared buttons keep their x positions and dispatch to each workspace."""
    window.resize(*size)
    calls = []
    for method in ("run_parametric_generator", "run_generator", "preview_texture_operation", "apply_texture_operation", "preview_advanced_brick_pattern", "apply_advanced_brick_pattern"):
        monkeypatch.setattr(window, method, lambda *args, name=method: calls.append(name))
    controls = (window.sticky_preview_btn, window.sticky_generate_btn,
                window.sticky_output_btn, window.production_model_btn, window.sticky_mesh_auto_btn,
                window.feature_workbench.history_button, window.feature_workbench.add_button)
    baseline = None
    for family, mode, expected in (
        ("lattice", "Normal", ("run_parametric_generator", "run_generator")),
        ("tpms", "Normal", ("run_parametric_generator", "run_generator")),
        ("texture", "Texture Studio", ("preview_texture_operation", "apply_texture_operation")),
        ("texture", "Pattern", ("preview_advanced_brick_pattern", "apply_advanced_brick_pattern")),
        ("lattice", "Normal", ("run_parametric_generator", "run_generator")),
    ):
        window.switch_main_tab(family)
        window.switch_sub_tab(mode)
        settle()
        positions = [(button.mapTo(window, QPoint()).x(), button.width()) for button in controls]
        if baseline is None:
            baseline = positions
        assert positions[:2] == baseline[:2], (family, mode, positions, baseline)
        assert all(button.isVisible() for button in (window.sticky_preview_btn, window.sticky_generate_btn, window.sticky_output_btn))
        assert window.sticky_actions_group.isVisible() == (family != "texture")
        assert window.production_model_btn.isVisible() == (family != "texture")
        calls.clear()
        window.sticky_preview_btn.click()
        window.sticky_generate_btn.click()
        assert calls == list(expected)
        if family == "texture":
            assert window.inputs[f"{mode}_apply_btn"] is window.sticky_generate_btn
            assert window.inputs[f"{mode}_preview_btn"] is window.sticky_preview_btn


def test_assembly_features_start_hidden_until_added(window):
    """Fresh Assembly pages expose features only after an explicit addition."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    settle()
    stack = window.assembly_feature_stack
    assert stack.order() == []
    for name, group in stack.groups.items():
        assert not stack.toggles[name].isChecked()
        assert group.isHidden(), name
    actions = {action.text(): action for action in stack.add_button.menu().actions()}
    for name in ("Hybrid", "Gradient"):
        actions[name].trigger()
        settle()
        assert stack.groups[name].isVisible()
        assert stack.toggles[name].isChecked()
        window.switch_sub_tab("Normal")
        window.switch_sub_tab("Advanced")
        settle()
        assert stack.groups[name].isVisible()
        stack.groups[name].findChild(QPushButton).click()
        assert stack.groups[name].isHidden()
        assert not stack.toggles[name].isChecked()
    assert stack.order() == []


def test_assembly_startup_preferences_do_not_activate_features(window, monkeypatch):
    """Saved startup preferences keep parameters without adding optional features."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    stack = window.assembly_feature_stack
    stack.set_order(["Hybrid", "Gradient"])
    saved = window._collect_left_panel_state()
    monkeypatch.setattr(window, "_load_left_panel_state", lambda: saved)
    window._restore_left_panel_state()
    settle()
    assert stack.order() == []
    for name in ("Hybrid", "Gradient"):
        assert stack.groups[name].isHidden()
        assert not stack.toggles[name].isChecked()
    values = window._collect_advanced_assembly_values("Advanced")
    assert not values["assembly_hybrid_enabled"]
    assert not values["assembly_gradient_enabled"]
    assert saved["inputs"]["Advanced_feature_order"] == "Hybrid,Gradient"
    window._apply_left_panel_state(saved)
    assert stack.order() == ["Hybrid", "Gradient"]
    stack.set_order([])


def test_assembly_adds_independent_face_attached_parts(window):
    """Part controls persist and place child parts against selected parent faces."""
    import json

    from services.advanced_assembly_constants import ASSEMBLY_PARTS_KEY, generation_mode
    from services.model_service import generate_model

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    settle()
    window.assembly_feature_stack.set_order([])
    controls = window.assembly_part_controls
    controls.set_parts([])
    for key, size in (("lx", 8), ("ly", 6), ("lz", 4)):
        window.inputs[f"Advanced_{key}"].setText(str(size))
    assert controls.add_button.isVisible()
    assert controls.add_button.parent() is window.assembly_feature_stack.add_button.parent()
    controls.add_button.click()
    first = controls.parts[0]
    first["direction"].setCurrentText("Left")
    first["length_x"].setText("2")
    first["width_y"].setText("3")
    first["height"].setText("4")
    first["density"].setText("42")
    first["cell"].setValue(1.5)
    controls.add_button.click()
    second = controls.parts[1]
    second["attach_to"].setCurrentIndex(1)
    second["direction"].setCurrentText("Above")
    second["length_x"].setText("2")
    second["width_y"].setText("3")
    second["height"].setText("2")
    saved = json.loads(window.inputs["Advanced_parts_state"].text())
    assert len(saved) == 2
    values = window._collect_advanced_assembly_values("Advanced")
    assert generation_mode("Advanced", values) == "Hybrid"
    assert len(values[ASSEMBLY_PARTS_KEY]) == 2
    assert len(values["structures"]) == 3
    assert values["structures"][1]["center_x"] == -1.0
    assert values["structures"][2]["center_z"] == 5.0
    assert values["structures"][1]["density"] == 42.0
    assert values["structures"][1]["cell"] == 1.5
    assert generate_model("Hybrid", values, mesh_pts_override=9).faces.size > 0
    controls.set_parts([])
    window.inputs["Advanced_parts_state"].setText(json.dumps(saved))
    assert len(controls.parts) == 2
    assert controls.parts[1]["attach_to"].currentData() == 1
    window.assembly_feature_stack.set_order(["Gradient", "Hybrid"])
    combined = window._collect_advanced_assembly_values("Advanced")
    assert len(combined["structures"]) == len(window.sequential_pages["Advanced"].structures) + 2
    assert generate_model("Hybrid", combined, mesh_pts_override=9).faces.size > 0
    window.assembly_feature_stack.set_order([])
    controls.set_parts([])


def test_architecture_regions_waits_for_generated_sample(window):
    """Region cards stay closed and sample dimensions are inherited."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Architecture Regions")
    settle()
    group = window.page_meta["Architecture Regions"]["section_titles"]["regions"]
    assert not group.isVisible()
    assert "Architecture Regions_lx" not in window.inputs
    assert "Architecture Regions_mesh" not in window.inputs
    window.architecture_regions_sources = {"lattice": {
        "length": 8.0, "width": 6.0, "height": 4.0, "boundary": "Cuboid",
        "cell": 2.0, "density": 30.0, "tpms": "BCC", "mesh": 0.5,
        "lattice_family": "lattice",
    }}
    button = next(item for item in window.findChildren(QPushButton)
                  if item.text() == "Divide Generated Sample" and item.isVisible())
    button.click()
    settle()
    assert group.isVisible()
    assert window.architecture_regions_active["lattice"]
    values = window._collect_architecture_regions_values("Architecture Regions")
    assert (values["length"], values["width"], values["height"]) == (8.0, 6.0, 4.0)
    assert len(values["structures"]) == 2
    from services.model_service import generate_model
    model = generate_model("Hybrid", values, mesh_pts_override=9)
    assert model.faces.size > 0


def test_assembly_keeps_one_envelope_across_normal_gradient_and_hybrid(window):
    """Optional stages use the dimensions defined once on the Assembly page."""
    from services.advanced_assembly_constants import generation_mode
    from services.model_service import generate_model
    from ui_components.numeric_stepper import NumericStepper

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    settle()
    window.assembly_feature_stack.set_order([])
    regions = window.page_meta["Advanced"]["section_titles"]["regions"]
    assert not regions.isVisible()
    assert window.inputs["Advanced_hybrid_enabled"].parentWidget() is regions
    assert not window.advanced_hybrid_body.isVisible()
    for key, size in (("lx", 8), ("ly", 6), ("lz", 4)):
        window.inputs[f"Advanced_{key}"].setText(str(size))
    assert window.assembly_gradient_controls.profile.profile_points()[-1]["position"] == 4.0
    normal = window._collect_advanced_assembly_values("Advanced")
    assert generation_mode("Advanced", normal) == "Normal"
    assert (normal["length"], normal["width"], normal["height"]) == (8, 6, 4)
    assert generate_model("Normal", normal, mesh_pts_override=9).faces.size > 0

    window.inputs["Advanced_gradient_enabled"].setChecked(True)
    assert window.assembly_feature_stack.order() == ["Gradient"]
    gradient = window._collect_advanced_assembly_values("Advanced")
    assert generation_mode("Advanced", gradient) == "Gradient"
    assert gradient["z_start"] != normal["density"]
    assert generate_model("Gradient", gradient, mesh_pts_override=9).faces.size > 0

    window.inputs["Advanced_hybrid_enabled"].setChecked(True)
    assert window.assembly_feature_stack.order() == ["Gradient", "Hybrid"]
    assert regions.isVisible()
    assert window.advanced_hybrid_body.isVisible()
    assert isinstance(window.sequential_pages["Advanced"].count_input, NumericStepper)
    assert isinstance(window.sequential_pages["Advanced"].merges[0]["boundary_position"], NumericStepper)
    hybrid = window._collect_advanced_assembly_values("Advanced")
    assert generation_mode("Advanced", hybrid) == "Hybrid"
    assert len(hybrid["structures"]) == 2
    assert "advanced_assembly_physical" not in hybrid
    model = generate_model("Hybrid", hybrid, mesh_pts_override=9)
    assert model.faces.size > 0
    assert max(model.vertices[:, 0]) <= 8.1
    assert max(model.vertices[:, 1]) <= 6.1
    assert max(model.vertices[:, 2]) <= 4.1
    window.inputs["Advanced_gradient_enabled"].setChecked(False)
    hybrid_first = window._collect_advanced_assembly_values("Advanced")
    assert generation_mode("Advanced", hybrid_first) == "Hybrid"
    window.inputs["Advanced_gradient_enabled"].setChecked(True)
    combined = window._collect_advanced_assembly_values("Advanced")
    assert combined["assembly_gradient_enabled"]
    assert combined["assembly_feature_order"] == ["Hybrid", "Gradient"]
    assert combined["length"] == hybrid_first["length"]
    saved = window._collect_left_panel_state()
    assert saved["inputs"]["Advanced_gradient_enabled"]
    assert saved["inputs"]["Advanced_hybrid_enabled"]
    assert saved["inputs"]["Advanced_feature_order"] == "Hybrid,Gradient"


def test_assembly_unit_cell_size_belongs_to_sample_group(window):
    """Moving the control keeps its input key and generation value."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    sample = window.page_meta["Advanced"]["section_titles"]["sample"]
    parameters = window.page_meta["Advanced"]["section_titles"]["parameters"]
    row = window.input_meta["Advanced_cell"]["row"]
    assert sample.layout().indexOf(row) >= 0
    assert parameters.layout().indexOf(row) < 0
    field = window.inputs["Advanced_cell"]
    original = field.text()
    field.setText("1.25")
    assert window._collect_advanced_assembly_values("Advanced")["cell"] == 1.25
    field.setText(original)


def test_assembly_add_feature_menu_controls_order_and_gradient_scope(window):
    """The chosen order determines which Hybrid structures receive Gradient."""
    import numpy as np
    from ui_components.button_styles import menu_popup_style

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    stack = window.assembly_feature_stack
    stack.set_order([])
    actions = {action.text(): action for action in stack.add_button.menu().actions()}
    assert set(actions) == {"Gradient", "Hybrid", "Twist"}
    assert stack.add_button.menu().styleSheet() == menu_popup_style()
    actions["Gradient"].trigger()
    actions["Hybrid"].trigger()
    assert stack.order() == ["Gradient", "Hybrid"]
    assert window.assembly_gradient_controls.body.isVisible()
    values = window._collect_advanced_assembly_values("Advanced")
    assert "advanced_gradient_config" in values["structures"][0]
    assert "advanced_gradient_config" not in values["structures"][1]
    assert window.sequential_pages["Advanced"].structures[1]["density"].isEnabled()
    gradient_first = values
    stack.remove("Gradient")
    actions["Gradient"].trigger()
    assert stack.order() == ["Hybrid", "Gradient"]
    values = window._collect_advanced_assembly_values("Advanced")
    assert all("advanced_gradient_config" in item for item in values["structures"])
    assert not window.sequential_pages["Advanced"].structures[1]["density"].isEnabled()
    from services.model_service import generate_model
    gradient_then_hybrid = generate_model("Hybrid", gradient_first, mesh_pts_override=17)
    hybrid_then_gradient = generate_model("Hybrid", values, mesh_pts_override=17)
    assert gradient_then_hybrid.faces.size > 0 and hybrid_then_gradient.faces.size > 0
    assert not np.array_equal(gradient_then_hybrid.vertices, hybrid_then_gradient.vertices)
    group = window.advanced_hybrid_group
    gradient_group = stack.groups["Gradient"]
    assert stack.layout.indexOf(group) < stack.layout.indexOf(gradient_group)
    window._apply_widget_value(window.inputs["Advanced_feature_order"], "Gradient,Hybrid")
    assert stack.order() == ["Gradient", "Hybrid"]
    assert window.assembly_gradient_controls.body.isVisible()


def test_assembly_twist_feature_uses_its_position(window):
    """Twist runs in field space before later features and on the mesh when last."""
    import numpy as np
    from services.model_service import generate_model

    window.switch_main_tab("lattice")
    window.switch_sub_tab("Advanced")
    stack = window.assembly_feature_stack
    stack.set_order(["Twist", "Gradient", "Hybrid"])
    assert stack.order() == ["Twist", "Gradient", "Hybrid"]
    assert stack.groups["Twist"].isVisible()
    assert stack.groups["Twist"].isChecked()
    window.inputs["Advanced_twist_2"].setText("45")
    before = window._collect_advanced_assembly_values("Advanced")
    assert before["twist_enabled"] and not before["twist_after_generated"]
    assert before["assembly_feature_order"] == ["Twist", "Gradient", "Hybrid"]
    before_model = generate_model("Hybrid", before, mesh_pts_override=11)
    assert before_model.faces.size > 0

    stack.set_order(["Gradient", "Hybrid", "Twist"])
    after = window._collect_advanced_assembly_values("Advanced")
    assert not after["twist_enabled"] and after["twist_after_generated"]
    after_model = generate_model("Hybrid", after, mesh_pts_override=11)
    assert after_model.faces.size > 0
    stack.set_order(["Hybrid", "Twist", "Gradient"])
    middle = window._collect_advanced_assembly_values("Advanced")
    assert middle["twist_enabled"] and not middle["twist_after_generated"]
    middle_model = generate_model("Hybrid", middle, mesh_pts_override=11)
    assert middle_model.faces.size > 0
    assert not np.array_equal(before_model.vertices, after_model.vertices)
    assert not np.array_equal(middle_model.vertices, after_model.vertices)
    saved = window._collect_left_panel_state()
    assert saved["inputs"]["Advanced_feature_order"] == "Hybrid,Twist,Gradient"
    window._apply_widget_value(window.inputs["Advanced_feature_order"], "Gradient,Hybrid,Twist")
    assert stack.order() == ["Gradient", "Hybrid", "Twist"]
    assert window._collect_advanced_assembly_values("Advanced")["twist_after_generated"]


def test_production_selector_is_next_to_generate_and_changes_request(window, monkeypatch):
    """The real shared control must feed CAD into the generation request."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    settle()
    button = window.production_model_btn
    original_width = button.width()
    assert button.text() == "Format: STL"
    layout = window.generation_actions_group.layout()
    assert layout.indexOf(button) == layout.indexOf(window.sticky_generate_btn) + 1
    button.menu().actions()[1].trigger()
    settle()
    assert button.text() == "Format: STEP"
    assert button.width() == original_width
    assert window._collect_mode_values("Normal")["production_model"] == "cad"
    monkeypatch.setattr(window, "_apply_auto_mesh_resolution", lambda *args: pytest.fail("mesh sizing restored"))
    request = window._prepare_generation_request("Normal", False)
    assert request.values["production_model"] == "cad"
    button.menu().actions()[0].trigger()
    settle()
    assert button.text() == "Format: STL"
    assert button.width() == original_width
    assert window._collect_mode_values("Normal")["production_model"] == "mesh"


def test_generation_format_survives_real_window_restart(window):
    """A new application window must read the selection saved by the first one."""
    from main_ui import GitterburgApp
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState

    window.production_model_btn.menu().actions()[1].trigger()
    window.cad_surface_tolerance_input.setText("0.001")
    window._save_left_panel_state()
    dependencies = build_default_main_window_dependencies(generate_region_model, generate_region_project, replace_region_in_project_model)
    reopened = GitterburgApp(dependencies, MainWindowInitialState())
    try:
        assert reopened.production_model_btn.text() == "Format: STEP"
        assert reopened.production_model_btn.menu().actions()[1].isChecked()
        assert reopened.cad_surface_tolerance_input.text() == "0.001"
        request = reopened._collect_mode_values("Normal")
        assert request["generation_format"] == "STEP"
        assert request["production_model"] == "cad"
    finally:
        dispose_window(reopened)
        window.production_model_btn.menu().actions()[0].trigger()


@pytest.mark.parametrize("settings", [{}, {"generation_settings": {"generation_format": "unknown"}}, {"generation_settings": []}])
def test_invalid_or_missing_saved_format_defaults_to_stl(window, settings):
    from ui_components.production_model_button import restore_generation_settings

    restore_generation_settings(window, settings)
    assert window.production_model_btn.text() == "Format: STL"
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


@pytest.mark.parametrize("size", [(1360, 880), (1120, 700)])
def test_right_groups_retain_controls_and_export_choices(window, size):
    """Camera views and render actions keep their own groups at the right edge."""
    from PySide6.QtWidgets import QScrollArea
    from ui_components.right_toolbar_controls import RIGHT_TOOLBAR_SCROLL_OBJECT_NAME
    window.resize(*size)
    settle()
    rack = window.right_panel.findChild(QScrollArea, RIGHT_TOOLBAR_SCROLL_OBJECT_NAME)
    groups = (
        (window.view_group, (window.view_buttons["Iso"], window.view_buttons["Ortho"])),
        (window.axes_group, (window.axis_view_buttons["Z"],)),
        (window.display_group, (window.material_color_button, window.display_mesh_edges_button)),
        (window.render_group, (window.render_button, window.export_btn)),
    )
    for index, (group, children) in enumerate(groups):
        assert rack.isAncestorOf(group)
        assert rack.widget().layout().indexOf(group) == index
        assert all(group.isAncestorOf(child) for child in children)
        assert group.isVisible()
        for button in group.findChildren(QPushButton):
            assert button.height() == 25, button.accessibleName() or button.text()
    rack.ensureWidgetVisible(window.export_btn, 0, 0)
    export_bottom = window.export_btn.mapTo(rack.viewport(), window.export_btn.rect().bottomLeft()).y()
    assert export_bottom <= rack.viewport().rect().bottom()
    rack.verticalScrollBar().setValue(0)
    iso = window.view_buttons["Iso"]
    ortho = window.view_buttons["Ortho"]
    assert iso.parentWidget() is ortho.parentWidget()
    assert window.view_group.layout().itemAt(1).layout().itemAt(3).widget() is iso.parentWidget()
    assert not hasattr(window, "viewport_toolbar")
    assert [a.text() for a in window.sticky_output_btn.menu().actions() if not a.isSeparator()] == ["Save selected format...", "Surface", "STL", "3MF", "FEM Mesh", "STEP", "Send to RustMech", "Objects", "DoE"]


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


def test_normal_advanced_contains_support_and_keeps_equations_collapsible(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    meta = window.page_meta["Normal"]
    assert "advanced_group" not in meta
    inspector = window._grouped_inspectors["Normal"]
    assert inspector.panels[-1].parentWidget().isAncestorOf(window.conical_supports.section)
    assert window.conical_supports.options() is None
    assert meta["unit_cell_geometry"]["layout"] is not None
    assert meta["section_titles"]["twist"] is not None
    group = meta["equation_group"]
    assert not group.isChecked()
    group.setChecked(True)
    settle()
    assert group.isChecked()
    assert group.height() > 40
    group.setChecked(False)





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
    """A remaining collapsible section must be usable without a mouse."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    group = window.page_meta["Normal"]["equation_group"]
    group.setChecked(False)
    window.activateWindow()
    group.setFocus()
    settle()
    assert group.hasFocus()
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


def test_gradient_mode_buttons_and_cell_pitch_density_share_one_row(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Gradient")
    window._gradient_parameter_host.setChecked(True)
    window._set_gradient_mode("density")
    settle()

    density_button = window._gradient_btn_density
    cell_button = window._gradient_btn_cell
    density_field = window.inputs["g_cp_dens"]
    assert density_button.y() == cell_button.y() == window._gradient_cp_widget.y()
    assert density_button.x() < cell_button.x() < window._gradient_cp_widget.x()
    assert density_field.isVisible() and not density_field.isEnabled()

    cell_button.click()
    settle()
    assert density_field.isVisible() and density_field.isEnabled()
    density_button.click()
    settle()
    assert density_field.isVisible() and not density_field.isEnabled()


def test_language_refresh_retains_toolbar_and_inspector_geometry(window):
    """Both supported languages must keep the shared controls in place."""
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    window.current_language = "TR"
    window.apply_language()
    settle()
    assert window.axes_group.isVisible()
    assert window.display_group.isVisible()
    assert "advanced_group" not in window.page_meta["Normal"]
    window.current_language = "EN"
    window.apply_language()


@pytest.mark.parametrize("dialog_present", [False, True])
def test_language_refresh_calls_update_styles_only_with_theme_dialog(window, monkeypatch, dialog_present):
    """Language refresh preserves the lazy dialog condition for update styling."""
    from unittest.mock import Mock

    dialog = Mock() if dialog_present else None
    refresh = Mock()
    monkeypatch.setattr(window, "theme_dialog", dialog)
    monkeypatch.setattr(window, "_apply_update_alert_styles", refresh)

    window.apply_language()

    assert refresh.call_count == int(dialog_present)
    if dialog_present:
        dialog.setWindowTitle.assert_called_once()


def test_theme_refresh_calls_tooltip_style(window, monkeypatch):
    """The real application refreshes tooltip styling with its theme."""
    from unittest.mock import Mock

    refresh = Mock()
    monkeypatch.setattr(window, "_apply_tooltip_style", refresh)

    window._apply_theme()

    refresh.assert_called_once_with()


@pytest.mark.parametrize("name, provider_module, provider_class", [
    ("_apply_update_alert_styles", "ui_components.update_mixin", "UpdateMixin"),
    ("_apply_tooltip_style", "ui_components.main_window_form_mixin", "MainWindowFormMixin"),
])
def test_removed_method_probe_contract(name, provider_module, provider_class):
    """Removed presence guards refer to methods supplied by the real MRO."""
    import importlib
    import inspect

    from main_ui import GitterburgApp

    provider = getattr(importlib.import_module(provider_module), provider_class)
    assert provider in GitterburgApp.__mro__
    method = inspect.getattr_static(GitterburgApp, name)
    assert inspect.isfunction(method)
    assert method is provider.__dict__[name]


def test_removed_command_column_has_no_construction_source(window):
    from PySide6.QtWidgets import QTabBar
    assert not window.feature_workbench.command_bar.findChildren(QTabBar)
    assert not any(type(widget).__name__ in {"FeatureTreePanel", "VerticalCommandButton"} for widget in window.feature_workbench.command_bar.findChildren(QPushButton))
