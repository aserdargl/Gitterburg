"""Coverage for solid textures, shared geometry paths, and compatible choices."""

from types import SimpleNamespace

import numpy as np
import pyvista as pv
import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QLabel

from services.texture.displacement import apply_displacement
from services.texture.procedural_height import NOISE_ENGINE
from services.texture.preview_task import build_texture_preview_task
from services.texture.surface_style_catalog import TEXTURE_ROUGHNESS_OPTIONS, TEXTURE_ROUGHNESS_TYPES, TEXTURE_RELIEF_OPTIONS, TEXTURE_RELIEF_TYPES
from services.texture.volume_height import VOLUME_TEXTURE_TYPES, sample_volume_height
from services.texture.geometric_height import GEOMETRIC_TYPES
from PIL import Image
from ui_components.texture_effect_gallery import TextureEffectGallery
from ui_components.texture_studio_mixin import TextureStudioPageMixin
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin


@pytest.mark.parametrize("kind", sorted(VOLUME_TEXTURE_TYPES - {"custom"}))
def test_volume_fields_are_deterministic_continuous_and_use_every_axis(kind):
    points = np.random.default_rng(17).uniform(-2, 2, (150, 3))
    heights = sample_volume_height(points, kind)
    assert np.isfinite(heights).all()
    assert np.all((heights >= 0) & (heights <= 1))
    np.testing.assert_array_equal(heights, sample_volume_height(points, kind))
    for axis in np.eye(3):
        assert not np.allclose(heights, sample_volume_height(points + axis * 0.17, kind))
        np.testing.assert_allclose(heights, sample_volume_height(points + axis * 1e-8, kind), atol=1e-6)
    if kind != "noise":
        assert not np.allclose(heights, sample_volume_height(points, "noise"))


def test_perlin_output_is_preserved_and_voronoi_has_no_cell_seams():
    points = np.random.default_rng(2).uniform(-3, 3, (100, 3))
    np.testing.assert_array_equal(sample_volume_height(points, "noise"), NOISE_ENGINE.noise(*points.T))
    for axis in range(3):
        boundary = points.copy()
        boundary[:, axis] = np.round(boundary[:, axis])
        delta = np.eye(3)[axis] * 1e-8
        np.testing.assert_allclose(sample_volume_height(boundary - delta, "voronoi"),
                                   sample_volume_height(boundary + delta, "voronoi"), atol=1e-6)


@pytest.mark.parametrize("kind", sorted(VOLUME_TEXTURE_TYPES - {"custom"}))
def test_volume_physical_and_legacy_paths_produce_the_same_geometry(kind):
    mesh = pv.Sphere(theta_resolution=16, phi_resolution=16).triangulate()
    original = mesh.points.copy()
    options = dict(texture_type=kind, proj_mode="3d_procedural", strength=0.05, direction="Raised")
    selected = set(range(mesh.n_cells))
    physical = apply_displacement(mesh, selected, feature_size_mm=0.8, gap_mm=0.8 * (1 / 0.7 - 1) if kind in GEOMETRIC_TYPES else 1.0, **options)
    period = 0.8 / 0.7 if kind in GEOMETRIC_TYPES else 0.8
    legacy = apply_displacement(mesh, selected, scale=2.0 / period, **options)
    np.testing.assert_allclose(physical.points, legacy.points, atol=1e-7)
    np.testing.assert_array_equal(mesh.points, original)
    assert np.isfinite(physical.points).all()
    assert not np.allclose(physical.points, original)
    np.testing.assert_array_equal(physical.faces, mesh.faces)


@pytest.mark.parametrize("size", [None, 1.0])
@pytest.mark.parametrize("kind", ["unknown"])
def test_volume_rejects_unsupported_effects_in_both_paths(size, kind):
    mesh = pv.Cube().triangulate()
    with pytest.raises(ValueError, match="Volume 3D does not support"):
        apply_displacement(mesh, set(range(mesh.n_cells)), texture_type=kind,
                           proj_mode="3d_procedural", feature_size_mm=size)


@pytest.mark.parametrize("kind", sorted(VOLUME_TEXTURE_TYPES - {"custom"}))
def test_volume_preview_and_apply_workers_match(kind):
    mesh = pv.Sphere(theta_resolution=20, phi_resolution=20).triangulate()
    payload = MainWindowGeometryProjectMixin._texture_mesh_payload(mesh)
    selected = set(range(mesh.n_cells))
    options = dict(texture_type=kind, proj_mode="3d_procedural", strength=0.05, feature_size_mm=2.0)
    preview = build_texture_preview_task(payload, selected, "roughness", options, 10000)
    applied = MainWindowGeometryProjectMixin._apply_texture_payload(
        payload, selected, "roughness", options, {"adaptive": True, "resolution": 0.5})
    assert preview.is_success
    np.testing.assert_allclose(preview.value.preview_payload[0], applied[0][0], atol=1e-7)
    np.testing.assert_array_equal(preview.value.preview_payload[1], applied[0][1])


@pytest.mark.parametrize("operation, labels, kinds", [
    ("roughness", TEXTURE_ROUGHNESS_OPTIONS, TEXTURE_ROUGHNESS_TYPES),
    ("relief", TEXTURE_RELIEF_OPTIONS, TEXTURE_RELIEF_TYPES),
])
def test_volume_ui_keeps_every_effect_and_projection_selectable(operation, labels, kinds):
    app = QApplication.instance() or QApplication([])
    gallery = TextureEffectGallery(labels, kinds)
    projection = QComboBox()
    projection.addItems(["Triplanar", "Volume 3D"])
    owner = SimpleNamespace(inputs={"Texture Studio_effect": gallery, "Texture Studio_projection": projection},
                            texture_operation=operation, texture_effect_name=QLabel())
    builder = SimpleNamespace(app=owner)
    dimensions = gallery.sizeHint()
    for index, kind in enumerate(kinds):
        gallery.setCurrentIndex(index)
        projection.setCurrentIndex(1)
        TextureStudioPageMixin._sync_texture_projection_effects(builder)
        assert projection.currentIndex() == 1
        assert projection.model().item(1).isEnabled()
        assert gallery.selected_type() == kind
        assert all(button.isEnabled() for button in gallery._buttons)
        gallery._buttons[index].click()
        assert gallery.selected_type() == kind
        projection.setCurrentIndex(0)
        TextureStudioPageMixin._sync_texture_projection_effects(builder)
        assert gallery.selected_type() == kind
    assert gallery.sizeHint() == dimensions
    gallery.close()
    app.processEvents()


def test_custom_image_volume_matches_physical_and_legacy_paths(tmp_path):
    path = tmp_path / "height.png"
    Image.fromarray(np.arange(256, dtype=np.uint8).reshape(16, 16)).save(path)
    mesh = pv.Sphere(theta_resolution=16, phi_resolution=16).triangulate()
    options = dict(texture_type="custom", proj_mode="3d_procedural", strength=0.05,
                   custom_img_path=str(path))
    selected = set(range(mesh.n_cells))
    physical = apply_displacement(mesh, selected, feature_size_mm=0.8, **options)
    legacy = apply_displacement(mesh, selected, scale=2.0 / 0.8, **options)
    np.testing.assert_allclose(physical.points, legacy.points, atol=1e-7)
    assert not np.allclose(physical.points, mesh.points)
