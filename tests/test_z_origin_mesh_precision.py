"""Translation must not recreate triangles already removed during extraction."""

import numpy as np
import pytest
import trimesh
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.triangle_geometry import zero_area_triangle_mask
from services.model_service import generate_model
from services.step_mesh_validation import validated_step_mesh
from services.z_origin import apply_model_z_origin
from services.z_origin_constants import Z_ORIGIN_MODE_KEY, Z_ORIGIN_CENTERED
from services.mesh_chunk import MeshChunk
from services.model_mesh_parts import materialize_model_mesh
from core.rust_backend import _call_weld, _call_tolerance_weld


@pytest.mark.parametrize("structure,family", [("BCC", "lattice"), ("Gyroid", "tpms")])
def test_centering_does_not_restore_extraction_degeneracies(structure, family):
    """Reproduce the old float32 collapse through real normal generation."""
    with patch("core.analysis._requires_precise_contour", return_value=False):
        model = generate_model("Normal", _values(structure, family), is_preview=False)
    legacy = model.vertices.copy()
    legacy[:, 2] -= np.float32(2.)
    assert zero_area_triangle_mask(legacy, model.faces).any()
    centered = apply_model_z_origin(model, {Z_ORIGIN_MODE_KEY: Z_ORIGIN_CENTERED})
    assert not zero_area_triangle_mask(centered.vertices, centered.faces).any()
    assert validated_step_mesh(centered.vertices, centered.faces).is_success
    np.testing.assert_array_equal(centered.faces, model.faces)
    expected = model.vertices.astype(np.float64) - [0., 0., 2.]
    np.testing.assert_array_equal(centered.vertices, expected)
    before, after = (_mesh(item) for item in (model, centered))
    assert after.area == pytest.approx(before.area, rel=1e-12)
    assert after.volume == pytest.approx(before.volume, rel=1e-12)
    assert after.is_watertight == before.is_watertight


def _mesh(model):
    return trimesh.Trimesh(model.vertices, model.faces, process=False)


def test_streamed_materialization_preserves_double_coordinates():
    """The optional float32 Rust kernels must not undo precise centering."""
    vertices = np.array([[10000., 0, 0], [10000.0001, 0, 0], [10000., 1, 0]])
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    model = SimpleNamespace(mesh_chunks=(MeshChunk(vertices, faces),), profile={})
    actual, actual_faces = materialize_model_mesh(model)
    np.testing.assert_array_equal(actual[actual_faces], vertices[faces])
    assert actual.dtype == np.float64


@pytest.mark.parametrize("adapter,parameter", [(_call_weld, 6), (_call_tolerance_weld, 1e-6)])
def test_float32_native_weld_is_bypassed_for_double_input(adapter, parameter):
    """Both welding adapters must select the precision-preserving fallback."""
    native = Mock()
    assert adapter(native, np.eye(3), np.array([[0, 1, 2]]), parameter) is None
    native.assert_not_called()


def _values(structure, family):
    return dict(length=4., width=4., height=4., mesh=.4, boundary="Cuboid", radius=0.,
                cell=2., density=30., tpms=structure, lattice_family=family,
                tpms_morphology="Solid", tpms_solid_phase="Phase A")
