"""Re-Entrant morphology on the Rust extension and the real Morph page."""

from dataclasses import replace

import numpy as np
import pytest

from source_behavior_fixtures import behavior_window  # noqa: F401
from services.tpms_morph_field import MORPH_MODE, MorphParameters, sample_morph_grid
from services.tpms_morph_mesh import generate_morph

BASE = MorphParameters(material_1="Re-Entrant", material_2="Gyroid", dimensions=(10., 10., 12.),
                       fixed_blend=True, match_density=False, spacing=.3, periods=(8., 9., 10.))


@pytest.fixture
def native(monkeypatch):
    from core import acceleration_settings as settings
    monkeypatch.setattr(settings, "_settings", settings.AccelerationSettings(rust_enabled=True))
    module = pytest.importorskip("gitterburg_accel")
    if "periods" not in getattr(getattr(module, "sample_tpms_morph_grid", None), "__text_signature__", ""):
        pytest.skip("Build the current Rust extension")


def signed(p, xyz):
    return sample_morph_grid([[v] for v in xyz], p)[0].item() - p.thickness/2


def test_strut_geometry_and_periodicity(native):
    p = replace(BASE, blend_ratio=0., diameter=1.4, thickness=.6)
    angle = np.radians(p.angle)
    span, drop = p.inclined*np.cos(angle), p.inclined*np.sin(angle)
    for point in ((0, 0, 0), (span/2, 0, (p.vertical-drop)/2), (0, span, p.vertical/2-drop)):
        assert signed(p, point) == pytest.approx(-.7)
    assert signed(p, (.7, 0, 0)) == pytest.approx(0.)
    point = np.array([.3, 1., 2.])
    for shift in np.diag([2*span, 2*span, 2*(p.vertical-drop)]):
        assert signed(p, point-shift) == pytest.approx(signed(p, point))


def test_normalized_gyroid_and_blend(native):
    p = replace(BASE, blend_ratio=1., phase_shift=(.13, -.21, .37))
    point = np.array([1.2, 2.7, 4.1])
    k = 2*np.pi/np.array(p.periods)
    angles = k*point + 2*np.pi*np.array(p.phase_shift)
    s, c = np.sin(angles), np.cos(angles)
    g = s @ np.roll(c, -1)
    grad = k*(c*np.roll(c, -1) - s*np.roll(s, 1))
    expected = abs(g)/np.linalg.norm(grad)-.5
    assert signed(p, point) == pytest.approx(expected)
    for shift in np.diag(p.periods):
        assert signed(p, point+shift) == pytest.approx(expected)
    r = signed(replace(p, blend_ratio=0.), point)
    assert signed(replace(p, blend_ratio=.4), point) == pytest.approx(.6*r+.4*expected)


def test_hybrid_validation():
    for invalid in (dict(vertical=1.), dict(angle=90.), dict(diameter=0.), dict(periods=(1., 0., 2.))):
        with pytest.raises(ValueError):
            replace(BASE, **invalid)


def test_pure_truss_has_one_connected_body(native):
    model = generate_morph(replace(BASE, blend_ratio=0.), chunked_enabled=False)
    assert model.profile["morph_quality"]["connected_components"] == 1
    assert model.profile["morph_quality"]["watertight"]


def test_mesh_and_chunked_density(native):
    p = replace(BASE, match_density=True, fixed_blend=False, start=1., end=11.)
    for chunked in (False, True):
        model = generate_morph(p, chunked_enabled=chunked, block_target_points=12000 if chunked else None)
        assert model.profile["morph_quality"]["valid"]
        assert abs(model.profile["morph_actual_density"]-p.target) <= .001
        assert model.profile["morph_removed_components"] == 0


def test_morph_inspector(window):
    window.switch_main_tab("tpms")
    window.switch_sub_tab(MORPH_MODE)
    inputs = window.inputs
    inputs["morph_material_1"].setCurrentText("Re-Entrant")
    inputs["morph_material_2"].setCurrentText("Gyroid")
    inputs["morph_independent_periods"].setChecked(True)
    for axis, value in zip("xyz", (8, 9, 10)):
        inputs["morph_period_"+axis].setText(str(value))
    assert not window.input_meta["morph_angle"]["row"].isHidden()
    assert not inputs["morph_phase_target"].isEnabled()
    p = MorphParameters.from_values(window._collect_mode_values(MORPH_MODE))
    assert p.hybrid and p.phase_target == 2 and p.periods == BASE.periods
    inputs["morph_material_1"].setCurrentText("Gyroid")
    assert window.input_meta["morph_angle"]["row"].isHidden()
