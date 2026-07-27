"""Regression checks for removed image enhancement paths."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


def test_main_viewport_keeps_image_enhancement_paths_removed() -> None:
    """The main viewport must rely on generated mesh quality alone."""
    source = _source("ui_components/main_window_layout.py")
    source += _source("ui_components/render_camera_scene_mixin.py")
    source += _source("ui_components/render_mesh_factory.py")

    for removed_token in ("SetMultiSamples", "SetUseFXAA", "UseFXAAOn", "compute_normals"):
        assert removed_token not in source
    assert "SetInterpolationToFlat" in source


def test_render_settings_cannot_restore_smoothing_or_ambient_occlusion() -> None:
    """Removed Render controls and post-processing passes must stay absent."""
    source = _source("ui_components/main_render_settings_window.py")
    source += _source("ui_components/compare_render_controls_mixin.py")

    for removed_token in ('"Smooth"', '"AO"', "vtkSSAOPass", "_setup_render_passes"):
        assert removed_token not in source


def test_mesh_quality_controls_remain_available() -> None:
    """Removing image effects must not remove generated mesh quality controls."""
    source = _source("ui_components/main_window_mode_state_mixin.py")
    source += _source("services/model_generation_settings.py")

    assert "mesh_quality" in source
    assert "mesh_spacing" in source
