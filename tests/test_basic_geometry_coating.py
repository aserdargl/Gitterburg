"""Verify primitive dimensions, exposed height, embed depth and spacing."""

import numpy as np
import pyvista as pv
import pytest
import trimesh

from services.texture.coating_placement import coating_frames
from services.texture.geometry_coating import _resize, _template, apply_geometry_coating


@pytest.mark.parametrize("shape", ["Cylinder", "Cone", "Rectangular Prism", "Sphere", "Cube", "Pyramid"])
def test_basic_shapes_union_with_requested_exposed_height(shape):
    mesh = pv.Box(bounds=(-4, 4, -4, 4, -2, 0)).triangulate()
    selected = set(np.flatnonzero(mesh.face_normals[:, 2] > 0.9).tolist())
    result = apply_geometry_coating(mesh, selected, shape=shape, size_mm=2,
                                    length_mm=3, protrusion_mm=1.6, embed_mm=0.4)
    assert result.is_success, result.error
    solid = trimesh.Trimesh(result.value.points, result.value.faces.reshape(-1, 4)[:, 1:])
    assert solid.is_volume
    assert len(solid.split()) == 1
    assert result.value.bounds[4] == pytest.approx(-2)
    assert result.value.bounds[5] == pytest.approx(1.6)


def test_rectangular_prism_has_independent_dimensions_and_grid_pitch():
    motif = _resize(_template("Rectangular Prism", ""), 2, 3, 0.4, length=4)
    assert np.ptp(motif.vertices, axis=0) == pytest.approx((2, 4, 3))
    assert motif.bounds[:, 2] == pytest.approx((-0.4, 2.6))
    patch = pv.Plane(i_size=12, j_size=12).triangulate()
    result = coating_frames(patch, (3, 5))
    assert result.is_success
    anchors = np.array([frame[0] for frame in result.value])
    assert np.diff(np.unique(np.round(anchors[:, 0], 8))) == pytest.approx(3)
    assert np.diff(np.unique(np.round(anchors[:, 1], 8))) == pytest.approx(5)


def test_new_sphere_dimensions_preserve_a_true_sphere():
    sphere = _resize(_template("Sphere", ""), 2, 2, 0.4)
    assert np.linalg.norm(sphere.vertices - (0, 0, 0.6), axis=1) == pytest.approx(1)


@pytest.mark.parametrize("options", [{"length_mm": 0}, {"protrusion_mm": 0},
                                     {"protrusion_mm": float("nan")},
                                     {"shape": "Sphere", "size_mm": 2, "protrusion_mm": 3}])
def test_invalid_primitive_dimensions_leave_source_unchanged(options):
    mesh = pv.Box().triangulate()
    original = mesh.points.copy()
    result = apply_geometry_coating(mesh, {0}, **options)
    assert not result.is_success
    assert np.array_equal(mesh.points, original)
