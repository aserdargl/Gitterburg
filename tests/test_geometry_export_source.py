"""Prevent stale generated models and temporary previews from being exported."""

from types import SimpleNamespace

import pytest

from services.geometry_export_source import export_geometry_sources
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin


@pytest.mark.parametrize("mode", ["Texture Studio", "Pattern"])
def test_committed_texture_overrides_original_model(mode):
    """An applied mesh edit must replace the generator's original mesh."""
    original, edited = object(), object()
    assert export_geometry_sources(original, edited, mode) == (None, edited)


def test_unapplied_texture_preview_exports_committed_source():
    """A visual preview must not escape through the mesh/STEP export path."""
    original, preview, committed = object(), object(), object()
    assert export_geometry_sources(original, preview, "Texture Studio", committed) == (None, committed)


def test_streamed_generator_preserves_full_model_source():
    """Chunked geometry must continue to materialize its complete model."""
    model, display_mesh = object(), object()
    assert export_geometry_sources(model, display_mesh, "Normal") == (model, display_mesh)


@pytest.mark.parametrize("preview,expected", [(False, True), (True, False)])
def test_imported_surface_gate_does_not_regenerate_or_export_preview(preview, expected):
    """Only a committed standalone mesh may bypass lattice generation."""
    host = SimpleNamespace(current_model=None, current_mesh=object(), current_model_is_visual_preview=preview)
    assert MainWindowGeometryProjectMixin._has_independent_step_product(host) is expected

