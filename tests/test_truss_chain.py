"""Verify compatible fields and reject conflicting pitch definitions."""

import numpy as np
import pytest
from core.surface_extraction_context import use_surface_extractor
from services.model_service import generate_model
from services.progressive_generation import ProgressiveSurfaceExtractor
from services.truss_chain import compose, conflict


@pytest.mark.parametrize("features", [
    {"Graded", "Anisotropic"}, {"Gradient", "Wall Layers"},
    {"Graded", "Hierarchic"}, {"Anisotropic", "Hierarchic"},
])
def test_conflicting_features_fail_before_generation(features):
    reason = conflict(features)
    assert reason
    with pytest.raises(ValueError) as exc:
        compose("Normal", {}, {k: {} for k in features})
    assert str(exc.value) == reason


def test_reject_two_pitch_controls():
    with pytest.raises(ValueError, match="density gradient"):
        compose("Normal", {}, {"Gradient": {"gradient_mode": "cell_pitch"}, "Graded": {}})


def test_tiled_truss_gradient_and_shear_match_full_field():
    values = dict(length=4., width=4., height=4., mesh=.4, boundary="Cuboid", radius=0.,
                  cell=2., density=30., tpms="BCC", lattice_family="lattice")
    compose("Normal", values, {
        "Anisotropic": dict(cell_x=2., cell_y=1.5, cell_z=1.),
        "Shift": dict(shift_axis="X", shift_angle=22.),
        "Gradient": dict(grad_z=True, z_start=20., z_end=60., gradient_mode="density"),
    })
    baseline = generate_model("Gradient", dict(values))
    tiled = None
    try:
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            tiled = generate_model("Gradient", dict(values))
        assert tiled.profile["generation_peak_field_points"] <= 400
        np.testing.assert_allclose(tiled.solid_signed_field, baseline.solid_signed_field, atol=2e-6)
    finally:
        for model in (baseline, tiled):
            for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
                store = getattr(model, name, None)
                if hasattr(store, "close"):
                    store.close()
