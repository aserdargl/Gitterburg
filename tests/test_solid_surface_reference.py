from __future__ import annotations

import numpy as np
import pyvista as pv

from services.solid_primitive_constants import SOLID_SURFACE_SELECTED, SOLID_SURFACE_XY, SOLID_SURFACE_XZ
from services.solid_surface_reference import (
    mesh_surface_reference,
    plane_surface_reference,
    surface_reference_toward_view,
)


def test_plane_reference_uses_the_central_xz_frame() -> None:
    """Construction-plane selection must not depend on a modal fallback."""
    reference = plane_surface_reference(SOLID_SURFACE_XZ)
    assert reference.surface == SOLID_SURFACE_XZ
    assert reference.origin == (0.0, 0.0, 0.0)
    assert reference.normal == (0.0, 1.0, 0.0)


def test_mesh_face_reference_keeps_pick_position_and_local_frame() -> None:
    """An existing object's face must provide a real local support frame."""
    mesh = pv.Plane(center=(4.0, 5.0, 6.0), direction=(1.0, 0.0, 0.0)).triangulate()
    result = mesh_surface_reference(mesh, 0, (4.0, 5.0, 6.0))
    assert result.is_success, result.error
    assert result.value.surface == SOLID_SURFACE_SELECTED
    assert result.value.origin == (4.0, 5.0, 6.0)
    assert abs(np.dot(result.value.normal, result.value.x_axis)) < 1.0e-9


def test_degenerate_face_is_rejected_without_a_fallback_plane() -> None:
    """Invalid picked geometry must not silently return XY."""
    mesh = pv.PolyData(np.zeros((3, 3)), np.asarray([3, 0, 1, 2]))
    result = mesh_surface_reference(mesh, 0, (0.0, 0.0, 0.0))
    assert not result.is_success


def test_selected_surface_normal_faces_the_visible_camera_side() -> None:
    """Inverted winding must not place the next object inside the clicked mesh."""
    reference = plane_surface_reference(SOLID_SURFACE_XY)
    unchanged = surface_reference_toward_view(reference, (0.0, 0.0, 10.0))
    flipped = surface_reference_toward_view(reference, (0.0, 0.0, -10.0))
    assert unchanged.normal == (0.0, 0.0, 1.0)
    assert flipped.normal == (0.0, 0.0, -1.0)
