"""Exercise the desktop cut-face path with native STL sections."""

import numpy as np
import pyvista as pv
import pytest

from services.surface_section_cap import _RUST
from ui_components.render_mixin import RenderMixin


@pytest.fixture
def rust_cap():
    if _RUST.section_cap_builder() is None:
        pytest.skip("Rust section cap extension is unavailable")


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_stl_section_caps_material_and_preserves_cavities(rust_cap, tmp_path, monkeypatch, axis):
    other = (axis + 1) % 3
    center = np.eye(3)[other] * 4
    shells = pv.merge([
        pv.Cube(x_length=4, y_length=4, z_length=4),
        pv.Cube(x_length=2, y_length=2, z_length=2),
        pv.Cube(),
        pv.Cube(center=center),
    ]).triangulate()
    path = tmp_path / "nested_shells.stl"
    shells.save(path)
    host = RenderMixin()
    host.current_mesh = pv.read(path)
    normal = np.eye(3)[axis]
    monkeypatch.setattr(host, "_cross_section_lines", lambda *a: pytest.fail("Used the VTK fallback"))

    cap, complete = host._cross_section_mesh_with_quality(normal, (0, 0, 0))

    assert complete
    assert cap.area == pytest.approx(14, abs=1e-5)
    assert np.all(cap.points[:, axis] == 0)
    for coordinate, has_material in ((0, True), (0.75, False), (1.5, True), (3, False), (4, True)):
        target = np.eye(3)[other] * coordinate
        hits, _ = cap.ray_trace(target - normal, target + normal)
        assert bool(len(hits)) == has_material


def test_section_joins_unwelded_triangles_across_chunks(rust_cap):
    mesh = pv.Cube().triangulate()
    facets = mesh.points[mesh.regular_faces]
    parts = [
        pv.PolyData.from_regular_faces(part.reshape(-1, 3), np.arange(part.size // 3).reshape(-1, 3))
        for part in np.array_split(facets, 3)
    ]
    host = RenderMixin()
    host.current_mesh_parts = parts
    host.current_mesh = parts[0]

    cap, complete = host._cross_section_mesh_with_quality((0, 0, 1), (0, 0, 0.12))

    assert complete
    assert cap.area == pytest.approx(1)


def test_section_keeps_closed_components_when_another_contour_is_open(rust_cap):
    cube = pv.Cube().triangulate()
    triangle = pv.Triangle([(2.0, 0, -1), (3, 0, 1), (2, 1, 1)])
    host = RenderMixin()
    host.current_mesh = cube.merge(triangle)

    cap, complete = host._cross_section_mesh_with_quality((0, 0, 1), (0, 0, 0))

    assert not complete
    assert cap.area == pytest.approx(1)


def test_section_closes_contours_that_touch_at_one_point(rust_cap):
    host = RenderMixin()
    host.current_mesh = pv.Cube().merge(pv.Cube(center=(1, 1, 0))).triangulate()

    cap, complete = host._cross_section_mesh_with_quality((0, 0, 1), (0, 0, 0))

    assert complete
    assert cap.area == pytest.approx(2)
