"""Truss tree selection, project navigation and panel height."""

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from source_behavior_fixtures import behavior_window  # noqa: F401
from tests.qt_runtime_isolation import drain_qt_runtime
from ui_components import truss_feature_tree


def test_truss_tree_routes_and_restores(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    panel = window.truss_features
    assert panel.isVisible() and window.mode_navigation_frame.isHidden()
    assert not panel.items
    buttons = panel.ribbon.commands
    assert panel.ribbon.isVisible() and not buttons["Twist"].isEnabled()
    buttons["Normal"].trigger()
    buttons["Twist"].trigger()
    window.inputs["Normal_twist_2"].setText("45")
    assert window._collect_mode_values("Normal")["twist_enabled"]
    buttons["Gradient"].trigger()
    assert panel.features["Normal"] == ["Twist", "Gradient"]
    assert panel.items["Normal"].childCount() == 2
    panel.gradient.fields["z_end"].setText("25")
    from services.model_service import generate_model
    from services.advanced_assembly_constants import generation_mode
    import numpy as np
    import json
    values = window._collect_mode_values("Normal")
    assert generation_mode("Normal", values) == "Gradient"
    assert values["z_end"] == 25
    model = generate_model("Gradient", values, mesh_pts_override=21)
    assert model.faces.size
    request = window._prepare_generation_request("Normal", True)
    assert request.mode == "Gradient" and request.values["z_end"] == 25
    saved = json.loads(json.dumps(panel.snapshot()))
    panel.items["Normal"].child(0).setCheckState(0, Qt.Unchecked)
    untwisted = window._collect_mode_values("Normal")
    assert not untwisted.get("twist_enabled")
    plain = generate_model("Gradient", untwisted, mesh_pts_override=21)
    assert not np.array_equal(model.vertices, plain.vertices)
    panel.remove("Normal", "Gradient")
    assert not window._collect_mode_values("Normal").get("truss_gradient")
    panel.restore({"truss_features": saved})
    assert window._collect_mode_values("Normal")["twist_enabled"]
    assert window._collect_mode_values("Normal")["z_end"] == 25
    panel.move_feature("Normal", "Twist", 1)
    moved = window._collect_mode_values("Normal")
    assert moved["twist_after_generated"] and not moved["twist_enabled"]
    after = generate_model("Gradient", moved, mesh_pts_override=21)
    assert not np.array_equal(model.vertices, after.vertices)
    panel.move_feature("Normal", "Twist", -1)
    next(a for a in panel.ribbon.menu.actions() if a.data() == "Advanced").trigger()
    drain_qt_runtime()
    assert window.current_mode == "Advanced"
    for name in ("Twist", "Hybrid", "Gradient"):
        buttons[name].trigger()
    assert window.assembly_feature_stack.order() == ["Twist", "Hybrid", "Gradient"]
    assert set(panel.features["Advanced"]) >= {"Twist", "Hybrid", "Gradient"}
    panel.move_feature("Advanced", "Twist", 1)
    assert window.assembly_feature_stack.order() == ["Hybrid", "Twist", "Gradient"]
    window.switch_main_tab("tpms")
    assert panel.isHidden() and panel.ribbon.isHidden() and window.mode_navigation_frame.isHidden()
    assert window.tpms_features.isVisible()
    window._restore_project_navigation({"main_tab_id": "lattice", "sub_tab_id": "Advanced"})
    assert panel.isVisible() and window.mode_navigation_frame.isHidden()
    assert panel.tree.currentItem().data(0, Qt.UserRole)[0] == "Advanced"
    window.feature_workbench.begin_solid("box")
    assert panel.isHidden()
    window.feature_workbench.cancel_solid_properties()
    assert panel.isVisible()
    project = json.loads(json.dumps(window.collect_project_state()))
    panel.restore({})
    assert not panel.items
    window.apply_project_state(project)
    assert panel.features["Normal"] == ["Twist", "Gradient"]
    panel.tree.setCurrentItem(panel.items["Normal"])
    values = window._collect_mode_values("Normal")
    assert values["twist_enabled"] and values["z_end"] == 25


def test_independent_lattice_instances(window):
    import json
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    panel = window.truss_features
    panel.restore({})
    panel.add("Normal")
    panel.add("Twist")
    window.inputs["Normal_twist_2"].setText("15")
    panel.add("Gradient")
    panel.gradient.fields["z_end"].setText("31")
    first = panel.items["Normal"]
    panel.ribbon.commands["Normal"].trigger()
    second = panel.items["Normal"]
    assert first is not second
    window.inputs["Normal_twist_2"].setText("65")
    panel.gradient.fields["z_end"].setText("43")
    panel.tree.setCurrentItem(first)
    assert window.get_val("Normal_twist_2") == 15
    assert window._collect_mode_values("Normal")["z_end"] == 31
    project = json.loads(json.dumps(window.collect_project_state()))
    window.apply_project_state(project)
    assert len(panel.instances.parked()) == 1
    panel.tree.setCurrentItem(panel.instances.parked()[0][1])
    assert window.get_val("Normal_twist_2") == 65
    assert window._collect_mode_values("Normal")["z_end"] == 43
    panel.remove("Normal", "")
    assert window.get_val("Normal_twist_2") == 15


def test_every_original_mode_is_reachable(window):
    panel = window.truss_features
    window.switch_main_tab("lattice")
    assert [a.data() for a in panel.ribbon.menu.actions()] == list(panel.modes)
    bar = window.main_tab_bar
    QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(bar.currentIndex()).center())
    assert panel.ribbon.menu.isVisible()
    panel.ribbon.menu.close()
    for action in panel.ribbon.menu.actions():
        mode = action.data()
        action.trigger()
        drain_qt_runtime()
        assert window.current_mode == mode
        assert window.stacked_widget.currentIndex() == window.page_index_by_mode[mode]
        assert panel.items[mode].isSelected()
    window.switch_sub_tab("Normal")


def test_truss_height_round_trip(window, tmp_path, monkeypatch):
    path = tmp_path / "truss.ini"
    monkeypatch.setattr(truss_feature_tree, "app_data_file", lambda *args, **kwargs: path)
    host = QWidget()
    host.resize(380, 680)
    first = truss_feature_tree.TrussFeatureTree(window, host)
    original = first.tree.height()
    QTest.keyClick(first.grip, Qt.Key_Up)
    assert first.tree.height() == original - 16
    restored = truss_feature_tree.TrussFeatureTree(window, host)
    assert restored.tree.height() == original - 16
    host.deleteLater()

def test_modifier_chain_mesh_and_restore(window):
    import json
    import numpy as np
    from services.model_service import generate_model
    from services.advanced_assembly_constants import generation_mode

    panel = window.truss_features
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    panel.restore({})
    panel.open_mode("Normal")
    window.inputs["Normal_cell"].setText("2")
    def mesh(mode):
        values = window._collect_mode_values(mode)
        result = generate_model(generation_mode(mode, values), values, mesh_pts_override=25)
        assert result.faces.size and np.isfinite(result.vertices).all()
        return result.vertices

    before = mesh("Normal")
    for key in ("Shift", "Anisotropic", "Gradient"):
        panel.add(key)
        current = mesh("Normal")
        assert not np.array_equal(current, before), key
        before = current
    assert not panel.ribbon.commands["Graded"].isEnabled()
    assert not panel.ribbon.commands["Hierarchic"].isEnabled()
    assert not panel.ribbon.commands["Wall Layers"].isEnabled()
    panel.editors["Normal", "Shift"].fields["shift_angle"].setText("17")
    saved = json.loads(json.dumps(window.collect_project_state()))
    panel.remove("Normal", "Shift")
    window.apply_project_state(saved)
    assert window._collect_mode_values("Normal")["shift_angle"] == 17
    panel.remove("Normal", "Anisotropic")
    panel.add("Graded")
    graded = mesh("Normal")
    assert not np.array_equal(graded, before)
    panel.remove("Normal", "Graded")
    panel.add("Hierarchic")
    hierarchy = mesh("Normal")
    panel.remove("Normal", "Hierarchic")
    assert not np.array_equal(hierarchy, mesh("Normal"))
    panel.remove("Normal", "Gradient")
    panel.add("Wall Layers")
    panel.editors["Normal", "Wall Layers"].fields["center_gap_mm"].setText("0.02")
    mesh("Normal")


def test_density_on_standalone_modes(window):
    from services.model_service import generate_model
    from services.advanced_assembly_constants import generation_mode
    panel = window.truss_features
    window.switch_main_tab("lattice")
    panel.restore({})
    for mode in ("Shift", "Anisotropic", "Graded", "Hierarchic", "Hybrid"):
        panel.open_mode(mode)
        drain_qt_runtime()
        baseline = generate_model(mode, window._collect_mode_values(mode), mesh_pts_override=21)
        panel.add("Gradient")
        assert "Gradient" in panel.features[mode]
        values = window._collect_mode_values(mode)
        assert values["grad_z"]
        result = generate_model(generation_mode(mode, values), values, mesh_pts_override=21)
        import numpy as np
        assert result.faces.size and not np.array_equal(baseline.vertices, result.vertices)
        if mode == "Hybrid":
            panel.add("Shift")
            shifted = generate_model("Hybrid", window._collect_mode_values(mode), mesh_pts_override=21)
            assert shifted.faces.size and not np.array_equal(result.vertices, shifted.vertices)
