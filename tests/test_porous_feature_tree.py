"""Porous creation menu, independent branches and numerical effects."""

import json

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from modules.porous.catalog import ADVANCED_POROUS_MODES, MODES, STANDARD_MODES
from services.model_service import generate_model
from source_behavior_fixtures import behavior_window  # noqa: F401
from tests.qt_runtime_isolation import drain_qt_runtime


def mesh(window, mode):
    values = window._collect_mode_values(mode)
    values.update(grid_size=24, _preview=True)
    result = generate_model(mode, values, mesh_pts_override=25)
    assert result.faces.size and np.isfinite(result.vertices).all()
    return result


def test_creation_menu(window):
    window.switch_main_tab("porous")
    panel = window.porous_features
    assert panel.isVisible() and panel.ribbon.isVisible()
    assert window.mode_navigation_frame.isHidden()
    assert not panel.features
    bar = window.main_tab_bar
    QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(bar.currentIndex()).center())
    assert panel.ribbon.menu.isVisible()
    panel.ribbon.menu.hide()
    actions = panel.ribbon.menu.actions()
    assert [a.data() for a in actions] == list(MODES)
    panel.ribbon.commands["Stochastic Foam"].trigger()
    assert "Stochastic Foam" in panel.items
    for action in actions:
        mode = action.data()
        action.trigger()
        drain_qt_runtime()
        assert window.current_mode == mode and mode in panel.items
        buttons = panel.ribbon.commands
        assert [k for k in MODES if buttons[k].isVisible()] == [mode]
        assert buttons["Gradient"].isVisible() == (mode in STANDARD_MODES)
        assert buttons["Shift"].isVisible() == ("Voronoi" in mode)
        for key in ("Sandwich", "Twist"):
            assert buttons[key].isVisible()
            buttons[key].trigger()
        window.inputs[mode + "_twist_2"].setText("35")
        values = window._collect_mode_values(mode)
        assert values["sandwich_enabled"]
        assert values["twist_enabled" if "Voronoi" in mode else "twist_after_generated"]
        panel.remove(mode, "Twist")
        panel.remove(mode, "Sandwich")
        assert not window._collect_mode_values(mode).get("twist_after_generated")


@pytest.mark.parametrize("mode", sorted(STANDARD_MODES))
def test_porous_fields(window, mode):
    window.switch_main_tab("porous")
    window.switch_sub_tab(mode)
    panel = window.porous_features
    panel.open_mode(mode)
    baseline = mesh(window, mode).vertices
    for key in (["Shift"] if "Voronoi" in mode else []) + ["Gradient", "Twist", "Sandwich"]:
        panel.ribbon.commands[key].trigger()
        if key == "Twist":
            window.inputs[mode + "_twist_2"].setText("42")
        result = mesh(window, mode).vertices
        assert not np.array_equal(baseline, result), key
        baseline = result
    assert panel.features[mode][-2:] == ["Sandwich", "Twist"]
    assert not panel.editors[mode, "Gradient"].gradient.mode.model().item(1).isEnabled()
    saved = json.loads(json.dumps(window.collect_project_state()))
    panel.restore({})
    window.switch_main_tab("tpms")
    assert panel.isHidden() and window.tpms_features.isVisible()
    window.apply_project_state(saved)
    assert window.current_main_tab == "porous"
    assert np.array_equal(mesh(window, mode).vertices, baseline)
    panel.items[mode].child(panel.features[mode].index("Gradient")).setCheckState(0, Qt.Unchecked)
    assert not window._collect_mode_values(mode).get("porous_gradient")
    assert not np.array_equal(mesh(window, mode).vertices, baseline)


def test_duplicate_keeps_foam_seed_and_gradient(window):
    mode = "Stochastic Foam"
    window.switch_main_tab("porous")
    window.switch_sub_tab(mode)
    panel = window.porous_features
    panel.restore({})
    panel.open_mode(mode)
    panel.add("Gradient")
    editor = panel.editors[mode, "Gradient"].gradient
    editor.fields["z_start"].setText("63")
    window.inputs["Stochastic_random_seed"].setText("66")
    panel.ribbon.commands[mode].trigger()
    editor.fields["z_start"].setText("34")
    window.inputs["Stochastic_random_seed"].setText("101")
    saved = json.loads(json.dumps(window.collect_project_state()))
    panel.restore({})
    window.apply_project_state(saved)
    for seed, density in ((66, 63), (101, 34)):
        panel.tree.setCurrentItem(panel.instances.parked(mode)[0][1])
        values = window._collect_mode_values(mode)
        assert (values["random_seed"], values["z_start"]) == (seed, density)


def test_bounded_twist(monkeypatch):
    from services import bounded_porous_generation as bounded
    from services.advanced_porous_registry import get_advanced_porous_generator
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
    from services.model_mesh_parts import materialize_model_mesh
    from services.model_service_shape_fields import _apply_twist_to_vertices

    monkeypatch.setattr(bounded, "current_generation_target_voxels", lambda: 2000)
    generator = get_advanced_porous_generator("Gaussian Random Field")
    params = dict(length=4., width=4., height=4., grid_size=18, random_seed=42,
                  correlation_length=0.5, threshold=0., boundary="Cuboid", _preview=True)
    params[STREAMED_GENERATION_REQUESTED_KEY] = True
    original = generator.generate(params)
    shifted = generator.generate(dict(params, twist_after_generated=True, twist_components={"z": 32.}))
    assert shifted.mesh_chunks and shifted.solid_point_transform["components"]["z"] == 32.
    materialize_model_mesh(original)
    materialize_model_mesh(shifted)
    expected = _apply_twist_to_vertices(original.vertices, (4., 4., 4.), "cartesian", {"z": 32.})
    # Materialization sorts vertices by the transformed coordinates.
    def ordered(points):
        return points[np.lexsort(points.T[::-1])]
    np.testing.assert_allclose(ordered(shifted.vertices), ordered(expected), atol=1e-5)


def test_generated_twist_on_binary_volume(window):
    mode = ADVANCED_POROUS_MODES[0]
    window.switch_main_tab("porous")
    window.switch_sub_tab(mode)
    panel = window.porous_features
    panel.open_mode(mode)
    baseline = mesh(window, mode)
    panel.add("Twist")
    window.inputs[mode + "_twist_2"].setText("45")
    result = mesh(window, mode)
    assert not np.array_equal(result.vertices, baseline.vertices)
    assert np.array_equal(result.faces, baseline.faces)
    assert result.solid_point_transform["components"]["z"] == 45
    assert result.stats.relative_density == pytest.approx(baseline.stats.relative_density)
