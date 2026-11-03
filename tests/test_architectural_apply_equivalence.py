"""Verify faster clipping and batch assembly against the previous Apply path."""

import numpy as np
import pyvista as pv
import pytest

from services.texture import advanced_brick_surface, architectural_surface
from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern
from services.texture.advanced_brick_stl_applier import apply_bricks_to_stl_mesh
from tools.benchmark_architectural_apply import geometry_signature


def _previous_clip(mesh, outline, axis_u, axis_v, origin):
    clipped = mesh
    for start, end in zip(outline, np.roll(outline, -1, axis=0)):
        edge = end - start
        outward = edge[1] * axis_u - edge[0] * axis_v
        clipped = clipped.clip(normal=outward, origin=origin + start[0] * axis_u + start[1] * axis_v)
        if not clipped.n_cells:
            break
    return clipped.extract_surface(algorithm="dataset_surface").triangulate()


def _previous_merge(surfaces):
    if not surfaces:
        return pv.PolyData()
    merged = surfaces[0]
    for surface in surfaces[1:]:
        merged = merged.merge(surface, merge_points=False)
    return merged


def _source(case):
    if case == "curved":
        sphere = pv.Sphere(radius=3, theta_resolution=16, phi_resolution=12).triangulate()
        return sphere, set(np.flatnonzero(sphere.cell_centers().points[:, 2] > 1.5).tolist())
    plane = pv.Plane(i_size=6, j_size=4, i_resolution=6, j_resolution=4).triangulate()
    centers = plane.cell_centers().points
    indices = np.flatnonzero((np.abs(centers[:, 0]) >= 1) | (np.abs(centers[:, 1]) >= 1))
    plane = plane.extract_cells(indices).extract_surface(algorithm="dataset_surface").triangulate()
    return plane, set(range(plane.n_cells))


@pytest.mark.parametrize("kind", ["brick", "roof_tiles", "stone_wall"])
@pytest.mark.parametrize("case", ["hole", "curved"])
def test_fast_apply_preserves_exact_triangle_geometry(monkeypatch, kind, case):
    mesh, selected = _source(case)
    pattern = AdvancedBrickPattern(2, 1.5, 0.15, 0.5, kind)
    alignment = AdvancedBrickAlignment(17)
    actual = apply_bricks_to_stl_mesh(mesh, selected, pattern, alignment)
    monkeypatch.setattr(architectural_surface, "_clip_footprint", _previous_clip)
    monkeypatch.setattr(architectural_surface, "_merge_surfaces", _previous_merge)
    monkeypatch.setattr(advanced_brick_surface, "_merge_surfaces", _previous_merge)
    expected = apply_bricks_to_stl_mesh(mesh, selected, pattern, alignment)
    assert actual.n_points == expected.n_points
    assert actual.n_cells == expected.n_cells
    assert actual.n_open_edges == expected.n_open_edges
    assert actual.area == pytest.approx(expected.area)
    assert geometry_signature(actual) == geometry_signature(expected)
    assert np.array_equal(np.sort(actual.cell_data["BrickRegion"]), np.sort(expected.cell_data["BrickRegion"]))
