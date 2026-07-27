"""Regression checks for responsive viewport scalar controls."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GENERATION_PATH = ROOT / "ui_components" / "main_window_generation_mixin.py"
RENDER_PATH = ROOT / "ui_components" / "render_camera_scene_mixin.py"
SECTION_PATH = ROOT / "ui_components" / "render_section_mixin.py"
APPEARANCE_SECTION_PATH = ROOT / "ui_components" / "appearance_section_mixin.py"


def test_scalar_values_are_prepared_outside_the_ui_thread() -> None:
    """Gradient, CSA, and Field preparation must use the shared worker boundary."""
    source = GENERATION_PATH.read_text(encoding="utf-8")
    schedule = _method(source, "_schedule_scalar_overlay_render", "_selected_scalar_overlay_mode")
    prepare = _method(source, "_start_scalar_overlay_preparation", "_prepare_scalar_overlay")
    assert "_scalar_overlay_cache_ready" in schedule
    assert "_start_background_task" in prepare
    assert "_scalar_values_for_mode" not in prepare


def test_scalar_buttons_reuse_the_current_actor_when_safe() -> None:
    """Scalar toggles must avoid rebuilding an otherwise unchanged scene."""
    source = RENDER_PATH.read_text(encoding="utf-8")
    fast_path = _method(source, "_try_update_scalar_overlay", "_scalar_actor_update_available")
    assert "_apply_scalar_actor_values" in fast_path
    assert "apply_render_settings" not in fast_path


def test_chunked_scalar_preparation_never_materializes_the_model() -> None:
    """Chunk overlays must stay on mesh parts instead of restoring the giant joined mesh path."""
    source = GENERATION_PATH.read_text(encoding="utf-8")
    prepare = _method(source, "_prepare_scalar_overlay", "_commit_scalar_overlay_preparation")
    assert "_scalar_values_for_meshes" in prepare
    assert "materialize" not in prepare


def test_chunked_scalar_fallback_is_intercepted_before_materialization() -> None:
    """A missing actor must rebuild chunk actors instead of joining all chunks."""
    source = RENDER_PATH.read_text(encoding="utf-8")
    render = _method(source, "apply_render_settings", "_chunked_render_allowed")
    assert render.index("_chunked_scalar_render_required") < render.index("_materialize_chunks_for_advanced_render")
    assert "_render_mesh_chunks" in render


def test_chunked_section_render_does_not_require_materialization() -> None:
    """Section clipping must remain compatible with the chunk renderer."""
    source = RENDER_PATH.read_text(encoding="utf-8")
    allowed = _method(source, "_chunked_render_allowed", "_materialize_chunks_for_advanced_render")
    chunk_render = _method(source, "_render_mesh_chunks", "_mark_actor_geometry_static")
    assert "section_enabled" not in allowed
    assert "_apply_fast_section_plane(render=False)" in chunk_render


def test_section_clipping_is_visible_before_area_calculation_starts() -> None:
    """The viewport response must precede the expensive exact-area worker."""
    source = SECTION_PATH.read_text(encoding="utf-8")
    fast_path = _method(source, "_apply_fast_section_plane", "_cross_section_area")
    assert "_cross_section_mesh_with_quality" not in fast_path
    assert fast_path.index("self.plotter.render()") < fast_path.index("schedule_area(normal, origin)")


def test_section_area_uses_the_shared_background_worker() -> None:
    """Exact section area must not execute on the UI event thread."""
    source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
    schedule = _method(source, "_schedule_section_area_update", "_section_area_request")
    assert "_start_background_task" in schedule
    assert "_cross_section_mesh_with_quality" not in schedule


def test_csa_and_section_area_do_not_build_mask_meshes() -> None:
    """Area-only paths must count raster cells without allocating PyVista geometry."""
    source = SECTION_PATH.read_text(encoding="utf-8")
    csa = _method(source, "_csa_area_at_z", "_csa_origin")
    area = _method(source, "_cross_section_area_with_quality", "_cross_section_field_area")
    assert "_cross_section_area_with_quality" in csa
    assert "_cross_section_mesh_with_quality" not in csa
    assert "_cross_section_field_area" in area


def test_section_slider_defers_area_until_interaction_finishes() -> None:
    """Dragging must update clipping without queuing an exact-area task per tick."""
    source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
    pressed = _method(source, "_on_section_slider_pressed", "_on_section_slider_released")
    released = _method(source, "_on_section_slider_released", "_nudge_section_position")
    assert "_section_interaction_active = True" in pressed
    assert "_apply_section_plane_now" in released


def test_section_slider_keeps_live_full_mesh_clipping() -> None:
    """Dragging must never hide actors or replace the model with a blank proxy."""
    source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
    pressed = _method(source, "_on_section_slider_pressed", "_on_section_slider_released")
    timed_render = _method(source, "_render_section_from_timer", "_apply_section_plane_now")
    assert "VisibilityOff" not in pressed
    assert "_apply_section_plane_now" in timed_render
    assert "_section_interaction_proxy" not in source


def _method(source: str, name: str, next_name: str) -> str:
    return source.split(f"def {name}", 1)[1].split(f"def {next_name}", 1)[0]
