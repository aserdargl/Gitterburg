"""Degenerate fast contours must be regenerated before topology is damaged."""

from unittest.mock import patch

import numpy as np
import pytest
import trimesh
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk

from core.analysis import _flying_edges_mesh
from core.precise_surface_contour import precise_contour_mesh
from services.adaptive_tetra_mesher import tetrahedralize_surface
from services.model_service import generate_model
from services.mesh_topology_diagnostic import mesh_topology_diagnostic


@pytest.mark.parametrize("structure", ["BCC", "Cubic", "Octet Truss", "FCC", "Gyroid"])
def test_normal_contours_preserve_closed_manifold_topology(structure):
    """The production path must avoid holes and multi-face edges before export."""
    model = generate_model("Normal", _values(structure), is_preview=False)
    diagnostic = mesh_topology_diagnostic(model.vertices, model.faces)
    assert diagnostic["zero_area_faces"] == 0
    assert diagnostic["boundary_edges"] == 0
    assert diagnostic["nonmanifold_edges"] == 0
    assert trimesh.Trimesh(model.vertices, model.faces, process=False).is_winding_consistent


def test_generated_gyroid_fills_with_positive_volume_tetrahedra():
    """A regular generation must retain the working tetra path."""
    model = generate_model("Normal", _values("Gyroid"), is_preview=False)
    result = tetrahedralize_surface(model.vertices, model.faces, 1.2)
    assert result.is_success, result.error
    volumes = result.value.compute_cell_sizes().cell_data["Volume"]
    source = trimesh.Trimesh(model.vertices, model.faces, process=False)
    assert np.all(volumes > 0)
    assert volumes.sum() == pytest.approx(abs(source.volume), rel=1e-6)


def test_regular_contour_keeps_fast_path():
    """A nondegenerate contour must not allocate a structured point grid."""
    image = vtk.vtkImageData()
    image.SetDimensions(3, 3, 3)
    field = np.ones((3, 3, 3), dtype=np.float32)
    field[1, 1, 1] = -1
    image.GetPointData().SetScalars(numpy_to_vtk(field.ravel(order="F"), deep=True))
    with patch("core.analysis.precise_contour_mesh") as precise:
        vertices, faces = _flying_edges_mesh(image)
    precise.assert_not_called()
    assert trimesh.Trimesh(vertices, faces, process=False).is_watertight


def test_valid_cleaned_contour_keeps_existing_geometry():
    """Cleanup that preserves connectivity must not change a working STEP input."""
    with patch("core.analysis.precise_contour_mesh") as precise:
        model = generate_model("Normal", _values("Cubic"), is_preview=False)
    precise.assert_not_called()
    assert model.vertices.dtype == np.float32


def test_invalid_cleaned_contour_is_reextracted_from_scalar_field():
    """Non-manifold cleanup must trigger interpolation from the original field."""
    with patch("core.analysis.precise_contour_mesh", wraps=precise_contour_mesh) as precise:
        model = generate_model("Normal", _values("BCC"), is_preview=False)
    precise.assert_called_once()
    assert model.vertices.dtype == np.float64
    assert trimesh.Trimesh(model.vertices, model.faces, process=False).is_watertight


def _values(structure):
    return dict(length=4., width=4., height=4., mesh=.4, boundary="Cuboid", radius=0.,
                cell=2., density=30., tpms=structure,
                lattice_family="tpms" if structure == "Gyroid" else "lattice",
                tpms_morphology="Solid", tpms_solid_phase="Phase A")
