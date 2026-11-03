"""Direct STEP generation and exchange must never fall back to mesh conversion."""

from unittest.mock import patch
from types import SimpleNamespace

import numpy as np
import pytest

from services.model_generation_result import generate_model_result
from services.step_mesh_exporter import export_step_geometry
from services.step_export_worker import _export_native


@pytest.mark.parametrize("override", [
    {"tpms": "Gyroid"}, {"tpms_morphology": "Sheet"}, {"density": 40.0},
    {"cad_surface_tolerance_mm": None}, {"cad_surface_tolerance_mm": 1e-9},
])
@pytest.mark.parametrize("preview", [False, True])
def test_unsupported_step_never_calls_mesh_generation(override, preview):
    values = dict(length=2., width=2., height=2., cell=2., boundary="Cuboid",
                  lattice_family="tpms", tpms="S. Primitive", density=50.,
                  tpms_morphology="Solid", production_model="mesh",
                  generation_format="STEP", cad_surface_tolerance_mm=.001)
    values.update(override)
    with patch("services.model_generation_result.generate_model") as mesh:
        result = generate_model_result("Normal", values, None, None, None, preview)
    assert not result.is_success
    assert "Direct STEP generation failed" in result.error
    mesh.assert_not_called()


@pytest.mark.parametrize("source", [
    None,
    SimpleNamespace(export_metadata={"representation": "faceted"}, matches=lambda *args: True),
    SimpleNamespace(export_metadata={"representation": "spline"}, matches=lambda *args: True),
    SimpleNamespace(export_metadata=None, matches=lambda *args: False),
])
def test_direct_export_rejects_missing_derived_or_stale_cad(tmp_path, source):
    output = tmp_path / "existing.step"
    output.write_bytes(b"original")
    with patch("services.step_mesh_exporter._run_worker") as worker:
        with pytest.raises(ValueError, match="unchanged native CAD"):
            export_step_geometry(output, np.eye(3), np.array([[0, 1, 2]]),
                                 native_source=source, require_native=True)
    worker.assert_not_called()
    assert output.read_bytes() == b"original"


def test_native_exchange_failure_never_invokes_triangle_export(tmp_path):
    options = {"native_kind": "brep", "native_payload": "test", "require_native": True}
    with patch("services.step_native_kernel.native_step_shape", return_value=object()), \
         patch("services.step_solid_kernel.export_native_step", side_effect=ValueError("CAD exchange failed")), \
         patch("services.step_solid_kernel.export_independent_step") as triangles:
        with pytest.raises(ValueError, match="CAD exchange failed"):
            _export_native(tmp_path, tmp_path / "failed.step", options)
    triangles.assert_not_called()


def test_step_selection_overrides_mesh_backend_and_exports_native(tmp_path):
    values = dict(length=2., width=2., height=2., cell=2., boundary="Cuboid",
                  lattice_family="tpms", tpms="S. Primitive", density=50.,
                  tpms_morphology="Solid", production_model="mesh",
                  generation_format="STEP", cad_surface_tolerance_mm=.001)
    with patch("services.model_generation_result.generate_model") as mesh:
        result = generate_model_result("Normal", values, None, None, None, False)
    mesh.assert_not_called()
    assert result.is_success, result.error
    model = result.value
    report = export_step_geometry(tmp_path / "direct.step", model.vertices, model.faces,
                                  native_source=model.step_native_source, require_native=True)
    assert report["representation"] == "native"
    assert report["solids"] == 1 and report["faces"] == 54
