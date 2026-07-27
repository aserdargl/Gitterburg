"""Regression coverage for the central Texture projection pipeline."""

import numpy as np
import pyvista as pv
from PIL import Image

from services.texture import apply_displacement
from services.texture.image_height_map import load_height_map
from services.texture.projection import TextureTransform, transform_coordinates


def test_closed_mesh_selection_displaces_without_a_mask_boundary() -> None:
    """A fully selected watertight object must not be mistaken for an empty mask."""
    mesh = pv.Cube().triangulate()
    displaced = apply_displacement(mesh, set(range(mesh.n_cells)), texture_type="stripes", strength=0.2, direction="Raised")
    assert not np.allclose(displaced.points, mesh.points)


def test_supported_projection_modes_return_finite_geometry() -> None:
    """Every exposed projection must produce stable displaced vertices."""
    mesh = pv.Sphere(theta_resolution=12, phi_resolution=12).triangulate()
    selected = set(range(mesh.n_cells))
    modes = ("triplanar", "cubic", "cylindrical", "spherical", "x", "y", "z")
    for mode in modes:
        displaced = apply_displacement(mesh, selected, texture_type="stone", proj_mode=mode, strength=0.1)
        assert np.isfinite(displaced.points).all()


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
