"""Regression coverage for the central Texture projection pipeline."""

import numpy as np
import pyvista as pv
from PIL import Image

from services.texture import apply_displacement
from services.texture.image_height_map import load_height_map
from services.texture.projection import TextureTransform, sample_projected_height, transform_coordinates


def test_closed_mesh_selection_displaces_without_a_mask_boundary() -> None:
    """A fully selected watertight object must not be mistaken for an empty mask."""
    mesh = pv.Cube().triangulate()
    displaced = apply_displacement(mesh, set(range(mesh.n_cells)), texture_type="stripes", strength=0.2, direction="Raised")
    assert not np.allclose(displaced.points, mesh.points)


def test_displacement_rebuilds_normals_and_never_shrinks_raised_surface() -> None:
    """Raised texture must follow current perpendiculars despite stale normal data."""
    mesh = pv.Sphere(theta_resolution=16, phi_resolution=16).triangulate()
    normal_source = mesh.copy()
    del normal_source.point_data["Normals"]
    expected_normals = np.asarray(normal_source.compute_normals(
        point_normals=True, cell_normals=False, consistent_normals=True, inplace=False,
    ).point_normals).copy()
    mesh.point_data["Normals"] = -expected_normals
    displaced = apply_displacement(
        mesh, set(range(mesh.n_cells)), texture_type="stone", strength=0.1, direction="Raised",
    )
    offsets = np.asarray(displaced.points) - np.asarray(mesh.points)
    assert np.all(np.einsum("ij,ij->i", offsets, expected_normals) >= -1.0e-7)
    np.testing.assert_allclose(np.cross(offsets, expected_normals), 0.0, atol=1.0e-6)


def test_selected_flat_surface_moves_only_perpendicular_to_its_own_faces() -> None:
    """A selected wall must not inherit diagonal normals from adjacent walls."""
    mesh = pv.Cube().triangulate()
    selected = set(np.where(np.asarray(mesh.cell_normals)[:, 0] > 0.9)[0])
    displaced = apply_displacement(
        mesh, selected, texture_type="stone", strength=0.1, direction="Raised",
    )
    vertex_ids = np.unique(np.asarray(mesh.faces).reshape(-1, 4)[sorted(selected), 1:])
    offsets = np.asarray(displaced.points)[vertex_ids] - np.asarray(mesh.points)[vertex_ids]
    np.testing.assert_allclose(offsets[:, 1:], 0.0, atol=1.0e-7)
    assert np.all(offsets[:, 0] >= -1.0e-7)


def test_supported_projection_modes_return_finite_geometry() -> None:
    """Every exposed projection must produce stable displaced vertices."""
    mesh = pv.Sphere(theta_resolution=12, phi_resolution=12).triangulate()
    selected = set(range(mesh.n_cells))
    modes = ("triplanar", "cubic", "cylindrical", "spherical", "x", "y", "z")
    for mode in modes:
        displaced = apply_displacement(mesh, selected, texture_type="stone", proj_mode=mode, strength=0.1)
        assert np.isfinite(displaced.points).all()


def test_triplanar_projection_keeps_physical_scale_equal_on_long_objects() -> None:
    """One millimeter must occupy the same texture distance on every axis."""
    points = np.array(((0, 0, 0), (0, 1, 0), (0, 0, 0), (1, 0, 0), (0, 0, 0), (1, 0, 0)), dtype=float)
    normals = np.repeat(np.eye(3), 2, axis=0)
    heights = sample_projected_height(
        points, normals, (0, 2, 0, 4, 0, 10), "triplanar",
        lambda u_values, _v_values: u_values, TextureTransform(), 0.0,
    )
    np.testing.assert_allclose(heights[1::2] - heights[::2], 0.5)


def test_uv_transform_changes_coordinates_predictably() -> None:
    """Scale, offset, and rotation must share one deterministic transform."""
    u_values = np.array([0.25])
    v_values = np.array([0.5])
    transform = TextureTransform(2.0, 1.0, 0.1, 0.2, 90.0)
    mapped_u, mapped_v = transform_coordinates(u_values, v_values, transform)
    np.testing.assert_allclose(mapped_u, [0.6], atol=1.0e-8)
    np.testing.assert_allclose(mapped_v, [0.2], atol=1.0e-8)


def test_image_smoothing_reduces_height_map_variation(tmp_path) -> None:
    """Map Blur must soften a high-frequency custom displacement image."""
    pixels = (np.indices((32, 32)).sum(axis=0) % 2 * 255).astype(np.uint8)
    path = tmp_path / "checker.png"
    Image.fromarray(pixels, mode="L").save(path)
    original = load_height_map(str(path), smoothing=0.0)
    smoothed = load_height_map(str(path), smoothing=2.0)
    assert np.std(smoothed) < np.std(original)


def test_mask_fade_keeps_patch_boundary_fixed() -> None:
    """Mask Fade must ramp displacement inward without moving open boundaries."""
    mesh = pv.Plane(i_resolution=8, j_resolution=8).triangulate()
    original = mesh.points.copy()
    displaced = apply_displacement(mesh, set(range(mesh.n_cells)), texture_type="stripes", strength=0.4, mask_smoothing=3)
    boundary = np.where((np.abs(original[:, 0]) == 0.5) | (np.abs(original[:, 1]) == 0.5))[0]
    np.testing.assert_allclose(displaced.points[boundary], original[boundary])
    assert not np.allclose(displaced.points, original)


def test_obsolete_direct_apply_path_does_not_return() -> None:
    """Apply must use the background pipeline instead of rebuilding legacy options."""
    source = open("ui_components/main_window_geometry_project_mixin.py", encoding="utf-8").read()
    assert "def apply_displacement(self)" not in source
    apply_body = source.split("def apply_texture_operation(self)", 1)[1].split("def _capture_texture_apply_source", 1)[0]
    assert "_start_texture_apply_task()" in apply_body
