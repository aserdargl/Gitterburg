"""Native CAD routing, exact provenance and unsupported-request regressions."""

from unittest.mock import patch

import numpy as np
import pytest

from services.cad_production_policy import validate_cad_production
from services.model_generation_result import generate_model_result
from services.step_mesh_exporter import export_step_geometry
from services.step_native_kernel import native_step_shape
from services.production_model_constants import CAD_BACKEND_LABEL


def values(structure="BCC", **overrides):
    """Return a small physical-thickness model without mesh generation inputs."""
    return dict(length=2., width=2., height=2., cell=2., boundary="Cuboid",
                lattice_family="lattice", tpms=structure, lattice_variant="Strut",
                density=30., thickness_control_mode="thickness", field_thickness=.3,
                production_model="cad", **overrides)


@pytest.mark.parametrize("structure", ("BCC", "FCC", "Octet Truss", "Cubic"))
def test_native_cad_generates_and_exports_without_mesh_source(structure, tmp_path):
    """All supported cells must construct CAD first and survive native STEP exchange."""
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("mesh fallback")):
        result = generate_model_result("Normal", values(structure), None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    assert model.profile["geometry_backend"] == CAD_BACKEND_LABEL
    assert model.step_native_source.matches(model.vertices, model.faces)
    assert 0 < model.stats.solid_volume < 8
    assert np.allclose(model.vertices.min(axis=0), (0, 0, 0), atol=1e-6)
    assert np.allclose(model.vertices.max(axis=0), (2, 2, 2), atol=1e-6)
    report = export_step_geometry(tmp_path / f"{structure}.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["representation"] == "native"
    assert report["solids"] == 1


@pytest.mark.parametrize("override, reason", (({"lattice_family": "tpms", "tpms": "Gyroid"}, "TPMS"),
                                     ({"twist_enabled": True}, "Twist"), ({"unit_cell_system": "Tetragonal"}, "Tetragonal"),
                                     ({"sandwich_enabled": True}, "Sandwich")))
def test_native_cad_scope_remains_explicit(override, reason):
    """The analytic builder must report why the hybrid route needs its B-Rep fallback."""
    request = {**values(), **override}
    result = validate_cad_production("Normal", request)
    assert not result.is_success
    assert reason in result.error


def test_cad_cancellation_prevents_construction():
    """Cancellation before CAD work must produce no model."""
    result = generate_model_result("Normal", values(), None, None, lambda: True, False)
    assert not result.is_success
    from services.worker_messages import GENERATION_CANCELLED_MESSAGE

    assert result.error == GENERATION_CANCELLED_MESSAGE


def test_reported_sandwich_request_produces_native_rounded_panels(tmp_path):
    """The formerly rejected request must include actual rounded panels and export them."""
    request = {**values(), "length": 4., "width": 4., "height": 4., "density": 25.,
               "sandwich_enabled": True, "sandwich_thickness": .5, "sandwich_rounding_mm": .2}
    result = generate_model_result("Normal", request, None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    assert np.allclose(model.vertices.min(axis=0), (0, 0, 0), atol=1e-6)
    assert np.allclose(model.vertices.max(axis=0), (4, 4, 5), atol=1e-6)
    report = export_step_geometry(tmp_path / "rounded.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["representation"] == "native" and report["solids"] == 1
    assert request["sandwich_enabled"] is True


def test_centered_cad_preserves_native_coordinates():
    """Center the authoritative CAD before creating its matching display mesh."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    result = generate_model_result("Normal", values(z_origin_mode="centered"), None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    source = model.step_native_source
    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(native_step_shape(source.kind, source.payload), bounds, False, False)
    assert bounds.Get()[2] == pytest.approx(-1., abs=1e-6)
    assert bounds.Get()[5] == pytest.approx(1., abs=1e-6)
    assert source.matches(model.vertices, model.faces)
    assert model.grid_min[2] == -1.
