"""Regression coverage for removed viewport actions."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATHS = (
    "constants.py",
    "ui_components/main_window_layout.py",
    "ui_components/main_window_project_restore_mixin.py",
    "ui_components/main_window_project_state_mixin.py",
    "ui_components/main_window_state.py",
    "ui_components/navigation.py",
    "ui_components/render_camera_scene_mixin.py",
    "ui_components/render_export_mixin.py",
    "ui_components/render_mixin.py",
    "ui_components/render_section_mixin.py",
    "ui_components/render_style_constants.py",
    "ui_components/right_toolbar_controls.py",
)
REMOVED_IDENTIFIERS = (
    "subd_button",
    "subd_enabled",
    "visual_mesh_overlay",
    "VisualMeshOverlayButton",
    "VIEWPORT_VISUAL_REFINE",
)


def test_removed_actions_cannot_return_through_source_or_legacy_state() -> None:
    """Removed viewport actions must have no widget, fallback, or state path."""
    source = "\n".join((ROOT / path).read_text(encoding="utf-8") for path in SOURCE_PATHS)

    for identifier in REMOVED_IDENTIFIERS:
        assert identifier not in source


def test_removed_action_modules_and_assets_are_absent() -> None:
    """Deleted implementations and icons must not remain packageable."""
    removed_paths = (
        "assets/images/mesh_overlay.svg",
        "assets/images/visual_refine.svg",
        "services/render_subdivision_policy.py",
        "ui_components/render_visual_mesh_overlay_mixin.py",
    )

    assert all(not (ROOT / path).exists() for path in removed_paths)

