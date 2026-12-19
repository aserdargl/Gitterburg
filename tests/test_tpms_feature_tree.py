"""TPMS tree, solver integration and independence from Truss Lattice."""

import json
import numpy as np
import pytest
from PySide6.QtCore import Qt
from source_behavior_fixtures import behavior_window  # noqa: F401
from tests.qt_runtime_isolation import drain_qt_runtime
from services.advanced_assembly_constants import generation_mode
from services.model_service import generate_model


def mesh(window, mode):
    values = window._collect_mode_values(mode)
    model = generate_model(generation_mode(mode, values), values, mesh_pts_override=25)
    assert model.faces.size
    return model.vertices


def test_tpms_chain_and_projects(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab("Normal")
    truss = window.truss_features
    truss.open_mode("Normal")
    truss.add("Twist")
    window.inputs["Normal_cell"].setText("3")
    window.switch_main_tab("tpms")
    tree = window.tpms_features
    assert tree.isVisible() and tree.ribbon.isVisible() and truss.isHidden()
    buttons = tree.ribbon.commands
    buttons["Normal"].trigger()
    assert not tree.features["Normal"]
    window.inputs["Normal_cell"].setText("2")
    window.inputs["Normal_type"].setCurrentIndex(1)
    choice = window.inputs["Normal_type"].currentText()
    window._set_tpms_morphology("Sheet", "Phase A")
    for key in ("Shift", "Anisotropic", "Gradient", "Twist"):
        buttons[key].trigger()
    assert not buttons["Graded"].isEnabled()
    assert not buttons["Wall Layers"].isEnabled()
    window.inputs["Normal_twist_2"].setText("45")
    assert tree.features["Normal"] == ["Shift", "Anisotropic", "Gradient", "Twist"]
    result = mesh(window, "Normal")
    for i in range(4):
        child = tree.items["Normal"].child(i)
        child.setCheckState(0, Qt.Unchecked)
        assert not np.array_equal(mesh(window, "Normal"), result), i
        child.setCheckState(0, Qt.Checked)
    window._set_tpms_morphology("Surface", "Phase A")
    with pytest.raises(ValueError, match="density"):
        window._collect_mode_values("Normal")
    window._set_tpms_morphology("Solid", "Phase B")
    assert not buttons["Wall Layers"].isEnabled()
    buttons["Normal"].trigger()
    window._set_tpms_morphology("Sheet", "Phase A")
    tree.tree.setCurrentItem(tree.root.child(0))
    assert window.tpms_solid_phase == "Phase B"
    window.switch_main_tab("lattice")
    assert truss.features["Normal"] == ["Twist"]
    assert window.get_val("Normal_cell") == 3
    project = json.loads(json.dumps(window.collect_project_state()))
    tree.restore({})
    window.apply_project_state(project)
    window.switch_main_tab("tpms")
    assert tree.root.childCount() == 2
    assert window.get_val("Normal_cell") == 2
    assert window.inputs["Normal_type"].currentText() == choice
    values = window._collect_mode_values("Normal")
    assert values["tpms_solid_phase"] == "Phase B"
    assert values["truss_chain"] == ["Anisotropic", "Shift", "Gradient"]
    assert values["twist_after_generated"] and not values["twist_enabled"]
    assert tree._enabled("Normal", "Twist")


def test_tpms_menu_and_custom_equation(window):
    window.switch_main_tab("tpms")
    window._set_tpms_morphology("Sheet", "Phase A")
    tree = window.tpms_features
    menu = tree.ribbon.menu.actions()
    assert [a.data() for a in menu] == list(window.sub_tabs_by_main["tpms"])
    for action in menu:
        action.trigger()
        drain_qt_runtime()
        assert window.current_mode == action.data()
        assert action.data() in tree.items
    window.switch_sub_tab("Custom Field")
    window.inputs["Custom Field_custom_eq"].setPlainText("sin(X)+cos(Y)+sin(Z)")
    original = mesh(window, "Custom Field")
    for key in ("Shift", "Graded", "Gradient"):
        tree.ribbon.commands[key].trigger()
        new = mesh(window, "Custom Field")
        assert not np.array_equal(original, new), key
        original = new
    assert not tree.ribbon.commands["Anisotropic"].isEnabled()
    if tree.ribbon.commands["Twist"].isVisible():
        tree.add("Twist")
        window.inputs["Custom Field_twist_2"].setText("25")
        window.switch_main_tab("lattice")
        saved = json.loads(json.dumps(window.collect_project_state()))
        window.twist_controls["Custom Field"]["group"].setChecked(False)
        window.apply_project_state(saved)
        window.switch_main_tab("tpms")
        window.switch_sub_tab("Custom Field")
        assert tree._enabled("Custom Field", "Twist")
        assert window._collect_mode_values("Custom Field")["twist_after_generated"]


def test_tpms_sheet_wall_and_hybrid(window):
    window.switch_main_tab("tpms")
    window.switch_sub_tab("Normal")
    tree = window.tpms_features
    tree.restore({})
    tree.open_mode("Normal")
    window._set_tpms_morphology("Solid", "Phase A")
    assert not tree.ribbon.commands["Wall Layers"].isEnabled()
    window._set_tpms_morphology("Sheet", "Phase A")
    tree.add("Shift")
    tree.add("Hierarchic")
    baseline = mesh(window, "Normal")
    tree.add("Wall Layers")
    tree.editors["Normal", "Wall Layers"].fields["center_gap_mm"].setText("0.02")
    assert not np.array_equal(mesh(window, "Normal"), baseline)
    tree.open_mode("Hybrid")
    drain_qt_runtime()
    baseline = mesh(window, "Hybrid")
    for key in ("Shift", "Gradient"):
        tree.add(key)
        current = mesh(window, "Hybrid")
        assert not np.array_equal(current, baseline), key
        baseline = current
    window.switch_main_tab("lattice")
    window.switch_main_tab("tpms")
    assert np.array_equal(mesh(window, "Hybrid"), baseline)
