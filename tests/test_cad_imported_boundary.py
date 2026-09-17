"""Shared imported-boundary fitting and original CAD provenance checks."""

from types import SimpleNamespace

import numpy as np
import pyvista as pv
import pytest
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt

from services.brep_tessellation import tessellate_shape
from services.cad_import_validation import cad_import_problem
from services.cad_imported_boundary import imported_cad_boundary
from services.import_geometry import fit_mesh_to_box
from services.model_generation_result import generate_model_result
from services.step_mesh_exporter import export_step_geometry
from services.step_native_kernel import snapshot_brep
from services.step_native_source import StepNativeSource, mesh_fingerprint
from tests.test_cad_production import values


@pytest.fixture
def imported():
    """Provide an offset native box with an independently retained display mesh."""
    shape = BRepPrimAPI_MakeBox(gp_Pnt(10., 20., 30.), 2., 1., 1.).Shape()
    vertices, faces = tessellate_shape(shape)
    packed = np.column_stack((np.full(len(faces), 3), faces)).ravel()
    source = StepNativeSource("brep", snapshot_brep(shape), mesh_fingerprint(vertices, faces))
    return SimpleNamespace(mesh=pv.PolyData(vertices, packed), step_native_source=source)


def test_native_and_display_boundary_share_fit(imported):
    """Uniform scale and center must match the existing imported surface placement."""
    dimensions = (4., 4., 4.)
    display = fit_mesh_to_box(imported.mesh, np.asarray(dimensions))
    native = imported_cad_boundary(imported, dimensions)
    vertices, _faces = tessellate_shape(native)
    assert np.allclose(vertices.min(axis=0), display.points.min(axis=0))
    assert np.allclose(vertices.max(axis=0), display.points.max(axis=0))


def test_changed_imported_display_rejects_stale_native_source(imported):
    """A changed display must not cause export or clipping of the old solid."""
    imported.mesh.points[0, 0] += .1
    assert cad_import_problem(values(imported_geometry=imported))


def test_imported_boundary_generation_roundtrip(imported, tmp_path):
    """The original imported CAD must clip and export a new native lattice."""
    result = generate_model_result("Normal", values(imported_geometry=imported), None, None, None, False)
    assert result.is_success, result.error
    model = result.value
    assert np.all(model.vertices.min(axis=0) >= np.asarray((0., .5, .5)) - 1e-6)
    assert np.all(model.vertices.max(axis=0) <= np.asarray((2., 1.5, 1.5)) + 1e-6)
    report = export_step_geometry(tmp_path / "import-clipped.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["representation"] == "native" and report["solids"] == 1

