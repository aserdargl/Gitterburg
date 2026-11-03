"""Regression coverage for responsive and full-quality Texture processing."""

import numpy as np
import pyvista as pv
from PySide6.QtWidgets import QApplication

from services.texture.adaptive_preparation import prepare_adaptive_texture_mesh
from services.texture.effect_thumbnail import build_effect_thumbnail
from services.texture.mask_falloff import selected_vertex_weights
from services.texture.processing_constants import TEXTURE_PREVIEW_BACKGROUND_FACE_THRESHOLD, TEXTURE_PREVIEW_MAX_FACES
from services.texture.preview_proxy import build_texture_preview_source
from services.texture.preview_task import build_texture_preview_task
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.texture_effect_gallery import TextureEffectGallery


def test_effect_thumbnails_are_cached_and_visually_distinct() -> None:
    """Effect buttons must use stable previews derived from their real fields."""
    stripes = build_effect_thumbnail("stripes")
    bricks = build_effect_thumbnail("bricks")
    assert stripes is build_effect_thumbnail("stripes")
    assert stripes.shape == (48, 48, 3)
    assert not np.array_equal(stripes, bricks)


def test_effect_gallery_replaces_combo_selection_contract() -> None:
    """The thumbnail gallery must preserve current-index and current-text behavior."""
    QApplication.instance() or QApplication([])
    gallery = TextureEffectGallery(("Striped Wave", "Brick Relief"), ("stripes", "bricks"))
    gallery.setCurrentIndex(1)
    assert gallery.currentIndex() == 1
    assert gallery.currentText() == "Brick Relief"
    assert gallery.selected_type() == "bricks"
    assert all(button.text() == "" for button in gallery._buttons)
    assert [button.toolTip() for button in gallery._buttons] == ["Striped Wave", "Brick Relief"]
    gallery.set_effects(("Perlin Noise", "Stone", "Fur-like"), ("noise", "stone", "fur"))
    QApplication.processEvents()
    assert len(gallery.findChildren(type(gallery._buttons[0]))) == 3


def test_effect_gallery_uses_readable_text_for_stl_choice() -> None:
    """The custom STL tile must use the shared Texture control font size."""
    QApplication.instance() or QApplication([])
    gallery = TextureEffectGallery(("Custom STL",), ("custom",))
    button = gallery._buttons[0]
    assert button.text() == "STL"
    assert "font-size: 13px" in button.styleSheet()


def test_adaptive_preparation_preserves_partial_selection_identity() -> None:
    """Subdivision must inherit the selected-cell mask without opening a patch seam."""
    mesh = pv.Plane(i_resolution=2, j_resolution=2).triangulate()
    selected = set(range(mesh.n_cells // 2))
    result = prepare_adaptive_texture_mesh(mesh, selected, 0.2, 10_000)
    assert result.is_success
    assert result.value.mesh.n_cells > mesh.n_cells
    assert 0 < len(result.value.selected_faces) < result.value.mesh.n_cells


def test_preview_source_preserves_full_and_partial_meshes() -> None:
    """Texture previews must retain exact source geometry and selection ids."""
    mesh = pv.Sphere(theta_resolution=32, phi_resolution=32).triangulate()
    full = build_texture_preview_source(mesh, set(range(mesh.n_cells)), 300)
    partial_faces = set(range(mesh.n_cells // 3))
    partial = build_texture_preview_source(mesh, partial_faces, 300)
    assert full.is_success and not full.value.is_proxy
    assert full.value.mesh.n_cells == mesh.n_cells
    assert partial.is_success and not partial.value.is_proxy
    assert partial.value.mesh.n_cells == mesh.n_cells
    assert partial.value.selected_faces == partial_faces


def test_mask_falloff_uses_vectorized_ring_weights() -> None:
    """Mask smoothing must preserve boundary and interior ring semantics."""
    mesh = pv.Plane(i_resolution=8, j_resolution=8).triangulate()
    vertices, weights = selected_vertex_weights(mesh, set(range(mesh.n_cells)), 3)
    assert len(vertices) > 0
    assert np.min(weights) > 0.0
    assert np.max(weights) == 1.0
    assert np.any(weights < 1.0)


def test_medium_texture_previews_leave_the_ui_thread() -> None:
    """Meshes large enough to hitch must cross the background threshold."""
    assert TEXTURE_PREVIEW_BACKGROUND_FACE_THRESHOLD < TEXTURE_PREVIEW_MAX_FACES


def test_background_apply_pipeline_builds_full_quality_geometry() -> None:
    """Worker orchestration must refine and displace the untouched source mesh."""
    mesh = pv.Cube().triangulate()
    payload = MainWindowGeometryProjectMixin._texture_mesh_payload(mesh)
    options = {"texture_type": "stripes", "proj_mode": "triplanar", "strength": 0.1, "scale": 2.0, "direction": "Raised"}
    settings = {"adaptive": True, "resolution": 0.25}
    result = MainWindowGeometryProjectMixin._apply_texture_payload(payload, set(range(mesh.n_cells)), "relief", options, settings)
    applied = MainWindowGeometryProjectMixin._texture_mesh_from_payload(result[0])
    assert np.isfinite(applied.points).all()
    assert applied.n_cells > mesh.n_cells
    assert result[2]["refined"]


def test_large_preview_task_returns_exact_worker_owned_geometry() -> None:
    """The background preview path must preserve source faces and selection."""
    mesh = pv.Sphere(theta_resolution=48, phi_resolution=48).triangulate()
    payload = MainWindowGeometryProjectMixin._texture_mesh_payload(mesh)
    selected = set(range(mesh.n_cells // 3))
    options = {"texture_type": "stripes", "proj_mode": "triplanar", "strength": 0.1, "scale": 2.0}
    result = build_texture_preview_task(payload, selected, "relief", options, 500)
    assert result.is_success
    assert len(result.value.selected_faces) > 0
    assert len(result.value.proxy_payload[1]) // 4 == mesh.n_cells


def test_texture_page_uses_thumbnail_gallery_and_direct_effect_preview() -> None:
    """Effect choices preview directly while numeric changes remain Live-gated."""
    source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
    action_source = open("ui_components/texture_preview_async_mixin.py", encoding="utf-8").read()
    state_source = open("ui_components/main_window_state.py", encoding="utf-8").read()
    assert "effect_gallery = TextureEffectGallery" in source
    assert "pattern_combo = self._make_combo" not in source
    assert "schedule_texture_preview" in source
    assert "effect.currentIndexChanged.connect(self.app.preview_texture_operation)" in source
    assert "effect.currentIndexChanged.connect(self.app.schedule_texture_preview)" not in source
    assert "TEXTURE_PREVIEW_DEBOUNCE_MS" not in action_source
    assert "_texture_auto_preview_timer" not in action_source + state_source
    assert "control.setKeyboardTracking(True)" in source
    assert "self._preview_texture_displacement()" in action_source.split("def schedule_texture_preview", 1)[1].split("def _preview_texture_displacement", 1)[0]


def test_texture_page_uses_requested_action_and_history_layout() -> None:
    """History stays in the form while actions live in the fixed dock."""
    source = open("ui_components/texture_studio_mixin.py", encoding="utf-8").read()
    dock = open("ui_components/texture_actions_dock.py", encoding="utf-8").read()
    assert "operation_tree_group.layout().insertWidget(0, history_controls" in source
    assert "_make_texture_actions_group" not in source
    assert "for mode in TEXTURE_WORKSPACE_MODES" in dock
    assert "self.app.inputs[TEXTURE_LIVE_INPUT_KEY] = live_toggle" in source
    assert "Texture Studio_live_btn" not in source + dock
    assert "register_texture_action_buttons(self)" in open("ui_components/main_window_layout.py", encoding="utf-8").read()
    assert 'self._make_texture_history_button("texture_undo.svg", "Undo")' in source
    assert 'self._make_texture_history_button("texture_redo.svg", "Redo")' in source
