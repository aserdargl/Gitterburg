"""Native modifier dimensions, material semantics and STEP regressions."""

from unittest.mock import patch

import numpy as np
import pytest
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox

from services.cad_boundary_geometry import cad_boundary
from services.cad_boundary_layers import cad_boundary_layer
from services.cad_geometry_operations import solid_volume
from services.cad_production_policy import validate_cad_production
from services.model_generation_result import generate_model_result
from services.step_mesh_exporter import export_step_geometry
from tests.test_cad_production import values


@pytest.mark.parametrize("axis", ("x", "y", "z"))
def test_panels_extend_selected_axis_and_survive_exchange(axis, tmp_path):
    """All axis controls must produce exterior solid panels without a mesh fallback."""
    request = values("Cubic", sandwich_enabled=True, sandwich_thickness=.25, sandwich_axis=axis)
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("mesh fallback")):
        result = generate_model_result("Normal", request, None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    expected = [2., 2., 2.]
    expected["xyz".index(axis)] += .5
    assert np.allclose(model.vertices.min(axis=0), 0., atol=1e-6)
    assert np.allclose(model.vertices.max(axis=0), expected, atol=1e-6)
    report = export_step_geometry(tmp_path / f"panel-{axis}.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["solids"] == 1 and report["representation"] == "native"


@pytest.mark.parametrize("boundary, expected", (("Cuboid", 8.), ("Cylindrical", 2 * np.pi), ("Spherical", 4 * np.pi / 3)))
def test_analytic_boundaries_have_exact_volumes(boundary, expected):
    """Curved boundaries must stay analytic, independent of display triangulation."""
    assert solid_volume(cad_boundary({**values(), "boundary": boundary})) == pytest.approx(expected)


@pytest.mark.parametrize("direction, expected", (("Outward", 1.), ("Inward", 1.)))
def test_selected_boundary_side_adds_only_requested_slab(direction, expected):
    """Side and direction must not turn into an all-sides shell."""
    request = values(boundary_layers_enabled=True, boundary_layer_thickness=.25,
                     boundary_layer_direction=direction, boundary_layer_sides={"xmin": True})
    assert solid_volume(cad_boundary_layer(request)) == pytest.approx(expected)


@pytest.mark.parametrize("override", ({"cell": float("nan")}, {"sandwich_enabled": True, "sandwich_thickness": float("inf")},
                                    {"boundary_layers_enabled": True, "boundary_layer_thickness": -.1}))
def test_invalid_parameters_fail_before_kernel(override):
    """Non-finite or invalid parameters must not allocate a CAD model."""
    assert not validate_cad_production("Normal", {**values(), **override}).is_success


def test_partial_cell_clips_at_requested_dimension():
    """Partial cells must be cut at the sample boundary rather than rounded to complete cells."""
    result = generate_model_result("Normal", {**values("Cubic"), "length": 2.5}, None, None, None, False)
    assert result.is_success, result.error
    assert result.value.vertices[:, 0].max() == pytest.approx(2.5)


def test_inward_shell_can_fill_small_sample():
    """A shell thicker than the available interior must become a solid boundary."""
    request = values(boundary_layers_enabled=True, boundary_layer_thickness=3., boundary_layer_direction="Inward",
                     boundary_layer_sides=dict.fromkeys(("xmin", "xmax", "ymin", "ymax", "zmin", "zmax"), True))
    assert solid_volume(cad_boundary_layer(request)) == pytest.approx(solid_volume(BRepPrimAPI_MakeBox(2., 2., 2.).Shape()))


@pytest.mark.parametrize("boundary", ("Cylindrical", "Spherical"))
def test_curved_boundary_generation_and_step(boundary, tmp_path):
    """Curved clipping must yield a valid native result through STEP readback."""
    result = generate_model_result("Normal", {**values(), "boundary": boundary}, None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    report = export_step_geometry(tmp_path / f"{boundary}.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["representation"] == "native" and report["solids"] == 1


def test_negative_volume_complements_original_core():
    """Negative must use the same analytic domain, preserving volume conservation."""
    positive = generate_model_result("Normal", values("Cubic"), None, None, None, False)
    negative = generate_model_result("Normal", values("Cubic", negative_geometry=True), None, None, None, False)
    assert positive.is_success and negative.is_success
    assert positive.value.stats.solid_volume + negative.value.stats.solid_volume == pytest.approx(8.)


def test_boundary_layer_generation_preserves_padded_coordinates(tmp_path):
    """A selected outward wall must change the native model bounds and volume."""
    request = values("Cubic", boundary_layers_enabled=True, boundary_layer_thickness=.25,
                     boundary_layer_direction="Outward", boundary_layer_sides={"xmin": True})
    result = generate_model_result("Normal", request, None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    assert np.allclose(model.vertices.min(axis=0), 0., atol=1e-6)
    assert np.allclose(model.vertices.max(axis=0), (2.25, 2., 2.), atol=1e-6)
    report = export_step_geometry(tmp_path / "boundary-layer.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["solids"] == 1


def test_centered_sandwich_uses_full_height():
    """Z centering must include both panels in the authoritative snapshot."""
    request = values("Cubic", sandwich_enabled=True, sandwich_thickness=.25, z_origin_mode="centered")
    result = generate_model_result("Normal", request, None, None, None, False)
    assert result.is_success, result.error
    assert np.allclose(result.value.vertices[:, 2].min(), -1.25, atol=1e-6)
    assert np.allclose(result.value.vertices[:, 2].max(), 1.25, atol=1e-6)

