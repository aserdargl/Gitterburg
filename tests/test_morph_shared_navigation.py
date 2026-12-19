"""Exercise the real shared morph inspector from both parent tabs."""

import pytest

from source_behavior_fixtures import behavior_window  # noqa: F401

from services.tpms_morph_field import MORPH_MODE, MorphParameters
from services.model_service import generate_model
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel


def test_truss_morph_preserves_controls_across_tpms_switch(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab(MORPH_MODE)
    variant = window.inputs["morph_variant"]
    variant.setCurrentIndex(2)
    window.inputs["morph_amplitude"].setText("0.45")
    window.inputs["morph_start"].setText("2")
    window.inputs["morph_end"].setText("4")
    for suffix, value in (("lx", "6"), ("ly", "6"), ("lz", "6"), ("cell", "3"), ("mesh", "0.3")):
        window.inputs[f"{MORPH_MODE}_{suffix}"].setText(value)
    for family in ("lattice", "tpms", "lattice"):
        window.switch_main_tab(family)
        assert window.current_mode == MORPH_MODE
        assert window.inputs["morph_variant"] is variant
        values = window._collect_mode_values(MORPH_MODE)
        p = MorphParameters.from_values(values)
        assert p.variant == "TransitionPhase"
        assert p.amplitude == .45
        assert p.dimensions == (6., 6., 6.)
        assert window.sticky_generate_btn.isEnabled()
    model = generate_model(MORPH_MODE, values)
    assert model.profile["morph_quality"]["valid"]
    assert abs(model.stats.relative_density - p.target) <= .001


def test_transition_hints_and_full_specimen_update_live(window):
    window.switch_main_tab("lattice")
    window.switch_sub_tab(MORPH_MODE)
    extent = window.inputs["morph_extent"]
    extent.setCurrentIndex(0)
    axis = window.inputs["morph_axis"]
    axis.setCurrentText("Z")
    start, end = window.inputs["morph_start"], window.inputs["morph_end"]
    window.inputs[f"{MORPH_MODE}_lz"].setText("18")
    start.setText("-5")
    end.setText("40")
    p = MorphParameters.from_values(window._collect_mode_values(MORPH_MODE))
    assert (p.start, p.end) == (-5, 40)
    assert "40" in window.findChild(QLabel, "morph_start_limits").text()
    assert "-5" in window.findChild(QLabel, "morph_end_limits").text()
    extent.setCurrentIndex(1)
    assert (start.text(), end.text()) == ("0", "18")
    window.inputs[f"{MORPH_MODE}_lz"].setText("24")
    assert end.text() == "24"
    window.inputs[f"{MORPH_MODE}_lx"].setText("12")
    axis.setCurrentText("X")
    assert end.text() == "12"
    assert "X specimen: 0 to 12" in window.findChild(QLabel, "morph_transition_span").text()
    # Editing a full-span endpoint must switch to Custom without reverting it.
    start.setFocus()
    start.selectAll()
    QTest.keyClicks(start, "-3")
    QTest.keyClick(start, Qt.Key.Key_Tab)
    assert extent.currentIndex() == 0
    assert start.text() == "-3"
    assert MorphParameters.from_values(window._collect_mode_values(MORPH_MODE)).start == -3
    window.switch_main_tab("tpms")
    assert window.inputs["morph_start"].text() == "-3"


def test_morph_selected_materials_reach_generation(window):
    from constants import SCHWARZ_PRIMITIVE_NAME
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    window.inputs["morph_material_1"].setCurrentText(SCHWARZ_PRIMITIVE_NAME)
    window.inputs["morph_material_2"].setCurrentText("IWP")
    assert "morph_cell_2" not in window.inputs
    window.inputs["morph_start"].setText("2")
    window.inputs["morph_end"].setText("4")
    for suffix, value in (("lx", "6"), ("ly", "6"), ("lz", "6"), ("cell", "3"), ("mesh", "0.3")):
        window.inputs[f"{MORPH_MODE}_{suffix}"].setText(value)
    values = window._collect_mode_values(MORPH_MODE)
    p = MorphParameters.from_values(values)
    assert (p.material_1, p.material_2, p.cell, p.cell_2) == (SCHWARZ_PRIMITIVE_NAME, "IWP", 3., 3.)
    model = generate_model(MORPH_MODE, values)
    assert model.profile["morph_quality"]["valid"]
    assert abs(model.stats.relative_density - p.target) <= .001


def test_phase_targets_follow_names_and_density_controls(window):
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    target = window.inputs["morph_phase_target"]
    target.setCurrentIndex(0)
    window.inputs["morph_material_1"].setCurrentText("Neovius")
    window.inputs["morph_material_2"].setCurrentText("IWP")
    assert [target.itemText(i) for i in range(2)] == ["Neovius", "IWP"]
    assert target.currentIndex() == 0
    window.inputs["morph_phase_x"].setText("25")
    p = MorphParameters.from_values(window._collect_mode_values(MORPH_MODE))
    assert p.phase_target == 1 and p.phase_shift == (.25, 0., 0.)
    match = window.inputs["morph_match_density"]
    for checked in (True, False):
        match.setChecked(checked)
        assert window.inputs["morph_density"].isEnabled()
        assert window.inputs["morph_thickness"].isEnabled()


def test_morph_density_and_thickness_edits_drive_generation(window):
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    for suffix, value in (("lx", "6"), ("ly", "6"), ("lz", "6"), ("cell", "3"), ("mesh", "0.15")):
        window.inputs[f"{MORPH_MODE}_{suffix}"].setText(value)
    window.inputs["morph_start"].setText("2")
    window.inputs["morph_end"].setText("4")
    density = window.inputs["morph_density"]
    thickness = window.inputs["morph_thickness"]

    density.selectAll()
    QTest.keyClicks(density, "35")
    values = window._collect_mode_values(MORPH_MODE)
    assert values["morph_match_density"]
    model = generate_model(MORPH_MODE, values)
    assert model.stats.relative_density == pytest.approx(.35, abs=.001)
    assert float(thickness.text()) == pytest.approx(model.thickness_field, rel=.05)

    thickness.selectAll()
    QTest.keyClicks(thickness, "0.4")
    values = window._collect_mode_values(MORPH_MODE)
    assert not values["morph_match_density"]
    model = generate_model(MORPH_MODE, values)
    assert model.thickness_field == .4
    assert float(density.text()) / 100 == pytest.approx(model.stats.relative_density, abs=.02)
    previous_density = float(density.text())

    cell = window.inputs[f"{MORPH_MODE}_cell"]
    cell.setFocus()
    cell.selectAll()
    QTest.keyClicks(cell, "4")
    QTest.keyClick(cell, Qt.Key.Key_Return)
    assert float(thickness.text()) == .4
    assert float(density.text()) < previous_density


@pytest.mark.parametrize("mesh_auto,fixed", [(False, False), (True, True)])
def test_morph_all_inputs_survive_a_new_window(window, tmp_path, monkeypatch, mesh_auto, fixed):
    from main_ui import GitterburgApp
    from application_composition import build_default_main_window_dependencies
    from services.region_project import generate_region_model, generate_region_project, replace_region_in_project_model
    from ui_components.main_window_state import MainWindowInitialState
    from test_bottom_workbench_layout import dispose_window
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    for key, value in {"morph_material_1": "IWP", "morph_material_2": "IWP",
                       "morph_axis": "Y", "morph_extent": "Custom"}.items():
        window.inputs[key].setCurrentText(value)
    window.inputs["morph_phase_target"].setCurrentIndex(0)
    window.inputs["morph_variant"].setCurrentIndex(2)
    for key, value in {"morph_phase_x": "25", "morph_phase_y": "-15", "morph_phase_z": "10",
                       "morph_start": "-2", "morph_end": "28", "morph_amplitude": "0.7",
                       "morph_density": "37", "morph_thickness": "0.8",
                       f"{MORPH_MODE}_lx": "21", f"{MORPH_MODE}_ly": "24",
                       f"{MORPH_MODE}_lz": "27", f"{MORPH_MODE}_cell": "6",
                       f"{MORPH_MODE}_mesh": "0.35"}.items():
        window.inputs[key].setText(value)
    window.inputs["morph_match_density"].setChecked(False)
    window.inputs["morph_phase_enabled"].setChecked(False)
    window.inputs["morph_blend_mode"].setCurrentIndex(int(fixed))
    window.inputs["morph_blend_ratio"].setText("35")
    if fixed:
        window.inputs["morph_material_2"].setCurrentText("BCC")
        window.inputs["morph_material_3"].setCurrentText("Octet Truss")
        window.inputs["morph_third_ratio"].setText("15")
    window.inputs["morph_mesh_auto"].setChecked(mesh_auto)
    expected = window._collect_mode_values(MORPH_MODE)
    path = tmp_path / "preferences.json"
    monkeypatch.setattr(GitterburgApp, "_left_panel_state_path", lambda self: path)
    # Disk order must not affect restoration of dynamically named targets.
    state = window._collect_left_panel_state()
    state["inputs"] = dict(reversed(list(state["inputs"].items())))
    assert window.left_panel_state_repository.save(path, state).is_success
    dependencies = build_default_main_window_dependencies(generate_region_model, generate_region_project, replace_region_in_project_model)
    reopened = GitterburgApp(dependencies, MainWindowInitialState())
    try:
        reopened.switch_main_tab("tpms")
        reopened.switch_sub_tab(MORPH_MODE)
        assert reopened._collect_mode_values(MORPH_MODE) == expected
        assert reopened.inputs["morph_blend_mode"].currentIndex() == int(fixed)
        assert float(reopened.inputs["morph_blend_ratio"].text()) == 35
        assert reopened.input_meta["morph_start"]["row"].isHidden() == fixed
        assert reopened.inputs["morph_mesh_auto"].isChecked() == mesh_auto
        assert reopened.inputs["morph_phase_target"].currentIndex() == 0
        assert reopened.inputs["morph_thickness"].isEnabled()
        assert reopened.inputs["morph_density"].isEnabled()
        assert not reopened.inputs["morph_match_density"].isChecked()
        assert "batch" not in reopened.page_meta[MORPH_MODE]["section_titles"]
    finally:
        dispose_window(reopened)


def test_fixed_blend_hides_only_transition_controls_in_both_tabs(window):
    for family in ("tpms", "lattice"):
        window.switch_main_tab(family)
        window.switch_sub_tab(MORPH_MODE)
        for fixed in (True, False, True):
            window.inputs["morph_blend_mode"].setCurrentIndex(int(fixed))
            for key in ("morph_axis", "morph_extent", "morph_start", "morph_end"):
                assert window.input_meta[key]["row"].isHidden() == fixed
            assert window.findChild(QLabel, "morph_transition_span").isHidden() == fixed
            assert window.input_meta["morph_blend_ratio"]["row"].isHidden() != fixed
            for axis in "xyz":
                assert not window.input_meta[f"morph_phase_{axis}"]["row"].isHidden()
        window.inputs["morph_blend_ratio"].setText("30")
        window.inputs["morph_start"].setText("invalid")
        window.inputs["morph_end"].setText("invalid")
        p = MorphParameters.from_values(window._collect_mode_values(MORPH_MODE))
        assert p.fixed_blend and p.blend_ratio == .3
    window.inputs["morph_start"].setText("0")
    window.inputs["morph_end"].setText("10")
    window.inputs["morph_blend_mode"].setCurrentIndex(0)
