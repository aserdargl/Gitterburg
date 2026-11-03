"""Equation-driven TPMS CAD production and no-mesh-fallback regressions."""

from unittest.mock import patch

import pytest

from services.cad_production import generate_cad_model
from services.cad_production_policy import validate_cad_production
from services.model_generation_result import generate_model_result
from services.step_mesh_exporter import export_step_geometry


def tpms_values(**overrides):
    """Return the first explicitly supported native TPMS request."""
    values = dict(length=2.0, width=2.0, height=2.0, cell=2.0, boundary="Cuboid",
                  lattice_family="tpms", tpms="S. Primitive", density=50.0,
                  tpms_morphology="Solid", tpms_solid_phase="Phase A",
                  production_model="cad", cad_surface_tolerance_mm=0.001)
    values["generation_format"] = "STEP"
    return {**values, **overrides}


def test_primitive_cad_comes_from_equation_and_survives_step(tmp_path):
    """Build the native solid without mesh extraction and retain its B-spline STEP."""
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("mesh fallback")):
        result = generate_model_result("Normal", tpms_values(), None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    assert model.stats.solid_volume == pytest.approx(4.0, rel=1e-5)
    assert model.profile["cad_tpms_sampled_deviation_mm"] <= 0.001
    report = export_step_geometry(tmp_path / "primitive.step", model.vertices, model.faces,
                                  native_source=model.step_native_source, require_native=True)
    assert report["representation"] == "native"
    assert report["solids"] == 1 and report["faces"] == 54


def test_repeated_phase_b_is_clipped_as_native_cad():
    """Repeat cells and form the complementary phase without returning to triangles."""
    request = tpms_values(length=3.0, tpms_solid_phase="Phase B")
    result = generate_model_result("Normal", request, None, None, None, False)
    assert result.is_success, result.error
    assert result.value.stats.solid_volume == pytest.approx(6.0, rel=1e-5)
    assert result.value.profile["cad_tpms_cell_count"] == 2
    assert result.value.vertices[:, 0].max() == pytest.approx(3.0, abs=1e-6)


@pytest.mark.parametrize("override, expected", (
    ({"tpms_morphology": "Sheet"}, "Morphology"),
    ({"density": 40.0}, "Relative density"),
    ({"tpms": "Gyroid"}, "Structure"),
))
def test_native_tpms_scope_remains_explicit(override, expected):
    """Keep the analytic support boundary explicit inside the hybrid CAD route."""
    result = validate_cad_production("Normal", tpms_values(**override))
    assert not result.is_success and expected in result.error


def test_tighter_than_measured_deviation_fails_without_topology_build():
    """Do not label sampled spline accuracy as satisfying an unattained target."""
    result = generate_cad_model("Normal", tpms_values(cad_surface_tolerance_mm=1e-9))
    assert not result.is_success
    assert "Measured" in result.error and "target" in result.error
