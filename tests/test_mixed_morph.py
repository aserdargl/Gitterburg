"""Exercise mixed structure selection, field weights and both generation paths."""

from dataclasses import replace

import numpy as np
import pytest

from source_behavior_fixtures import behavior_window  # noqa: F401
from core.libraries import LATTICE_FUNCTIONS
from services.tpms_morph_field import MORPH_MODE, MorphParameters, sample_morph_grid
from services.tpms_morph_mesh import generate_morph, _close_morph_storage
from services.morph_porous import POROUS_MORPH
from services.model_service import generate_model


def test_main_morph_tab(window):
    window.switch_main_tab("morph")
    assert window.current_mode == MORPH_MODE
    assert window.sticky_generate_btn.isEnabled()
    for i, name in enumerate(("BCC", "Gyroid", "Cubic"), 1):
        window.inputs[f"morph_material_{i}"].setCurrentText(name)
    window.inputs["morph_third_ratio"].setText("20")
    assert not window.input_meta["morph_third_ratio"]["row"].isHidden()
    assert not window.input_meta["morph_diameter"]["row"].isHidden()
    assert window.input_meta["morph_angle"]["row"].isHidden()
    for suffix, value in (("lx", "6"), ("ly", "6"), ("lz", "6"), ("cell", "3"), ("mesh", ".25")):
        window.inputs[f"{MORPH_MODE}_{suffix}"].setText(value)
    window.inputs["morph_start"].setText("1")
    window.inputs["morph_end"].setText("5")
    values = window._collect_mode_values(MORPH_MODE)
    p = MorphParameters.from_values(values)
    assert generate_model(MORPH_MODE, values).profile["morph_quality"]["valid"]
    assert p.materials == ("BCC", "Gyroid", "Cubic")
    assert p.third_ratio == .2
    window.inputs["morph_material_3"].setCurrentText("Voronoi Cell")
    window.inputs["morph_porous_seed"].setText("13")
    assert not window.input_meta["morph_porous_seed"]["row"].isHidden()
    values = window._collect_mode_values(MORPH_MODE)
    assert values["morph_porous_seed"] == 13
    assert generate_model(MORPH_MODE, values).profile["morph_quality"]["connected_components"] == 1
    window.inputs["morph_material_3"].setCurrentIndex(0)
    assert window.input_meta["morph_porous_seed"]["row"].isHidden()
    assert window.input_meta["morph_third_ratio"]["row"].isHidden()
    assert "morph_third_ratio" not in window._collect_mode_values(MORPH_MODE)


@pytest.mark.parametrize("name", LATTICE_FUNCTIONS)
def test_truss_endpoint_is_catalog_distance(name):
    axes = [np.linspace(0, 5, 7)] * 3
    p = MorphParameters(material_2=name, fixed_blend=True, blend_ratio=1., cell=5.,
                        diameter=1.4, thickness=.8, match_density=False)
    k = 2*np.pi/p.cell
    expected = LATTICE_FUNCTIONS[name](*np.meshgrid(*[k*a for a in axes], indexing="ij")) / k
    np.testing.assert_allclose(sample_morph_grid(axes, p)[0] - .4, expected - .7, atol=1e-12)


@pytest.mark.parametrize("names", [
    ("BCC", "FCC", ""), ("Gyroid", "BCC", "Cubic"), ("Gyroid", "BCC", ""),
    ("Gyroid", "BCC", "Voronoi Cell"), ("Stochastic Foam", "FCC", ""),
    ("Gaussian Random Field", "Gyroid", ""),
])
def test_mixed_morph_mesh(names):
    p = MorphParameters(material_1=names[0], material_2=names[1], material_3=names[2],
                        third_ratio=.25 if names[2] else 0., dimensions=(6.,)*3, cell=3.,
                        spacing=.25, start=1., end=5.)
    full = generate_morph(p, chunked_enabled=False)
    chunks = generate_morph(p, chunked_enabled=True, block_target_points=4000)
    try:
        for model in (full, chunks):
            assert model.profile["morph_quality"]["watertight"]
            assert model.profile["morph_quality"]["connected_components"] == 1
            assert abs(model.stats.relative_density - p.target) <= .001
            if names == ("Gyroid", "BCC", ""):
                assert model.profile["morph_bridge_voxels"] > 0
                assert model.profile["morph_removed_components"] == 0
        assert chunks.stats.relative_density == pytest.approx(full.stats.relative_density, abs=1e-5)
    finally:
        _close_morph_storage(chunks)


@pytest.mark.parametrize("name", POROUS_MORPH)
def test_porous_seed_and_block_seams(name):
    p = MorphParameters(material_1=name, fixed_blend=True, blend_ratio=0.)
    axes = [np.linspace(0, 16, 19)] * 3
    values = sample_morph_grid(axes, p)[0]
    part = sample_morph_grid([axes[0][5:], *axes[1:]], p)[0]
    np.testing.assert_allclose(part, values[5:])
    assert not np.allclose(values, sample_morph_grid(axes, replace(p, porous_seed=5))[0])


def test_fixed_third_weight_reserves_the_remaining_pair_ratio():
    p = MorphParameters(material_1="Cubic", material_2="BCC", material_3="FCC",
                        third_ratio=.2, fixed_blend=True, blend_ratio=.25)
    axes = [np.linspace(0, 6, 8)] * 3
    xyz = np.meshgrid(*axes, indexing="ij")
    k = 2*np.pi / p.cell
    expected = sum(w * LATTICE_FUNCTIONS[name](*(c*k for c in xyz)) / k
                   for name, w in zip(p.materials, (.6, .2, .2)))
    np.testing.assert_allclose(sample_morph_grid(axes, p)[0], expected, atol=1e-12)
    with pytest.raises(ValueError):
        replace(p, third_ratio=1.01)


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("chunked", [False, True])
def test_mixed_porous_export_is_one_closed_body(tmp_path, fixed, chunked):
    import trimesh
    from services.export_stl import export_model_stl

    p = MorphParameters(dimensions=(12.,)*3, cell=6., start=3., end=9., spacing=.3,
                        material_1="Gyroid", material_2="BCC", material_3="Voronoi Cell",
                        third_ratio=.25, fixed_blend=fixed)
    model = generate_morph(p, chunked_enabled=chunked, block_target_points=16000 if chunked else None)
    try:
        path = tmp_path / "mixed.stl"
        export_model_stl(str(path), model)
        mesh = trimesh.load_mesh(path)
        assert mesh.is_watertight
        assert len(mesh.split(only_watertight=False)) == 1
        assert abs(mesh.volume / 12**3 - p.target) <= .001
        assert model.profile["morph_removed_components"] == 0
    finally:
        if chunked:
            _close_morph_storage(model)
