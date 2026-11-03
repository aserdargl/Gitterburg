"""Regression coverage for removed viewport actions."""

from pathlib import Path
from source_behavior_fixtures import behavior_window  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]
REMOVED_IDENTIFIERS = (
    "subd_button",
    "subd_enabled",
    "visual_mesh_overlay",
    "VisualMeshOverlayButton",
    "VIEWPORT_VISUAL_REFINE",
)


def test_removed_actions_cannot_return_through_source_or_legacy_state(window):
    """Assembled controls and saved projects ignore removed appearance options."""
    from PySide6.QtWidgets import QPushButton
    from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin

    for name in REMOVED_IDENTIFIERS:
        assert not hasattr(window, name), name
    labels = {button.text() for button in window.findChildren(QPushButton)}
    assert not labels.intersection({"SubD", "Visual Mesh", "Visual Refine"})
    before = window.collect_project_state()
    legacy = dict(before)
    legacy["appearance"] = dict(before.get("appearance", {}), subd_enabled=True, visual_mesh_overlay=True)
    window._restore_project_appearance(legacy, int(before["version"]))
    saved = window.collect_project_state()
    assert not {"subd_enabled", "visual_mesh_overlay"}.intersection(saved.get("appearance", {}))
    for name in REMOVED_IDENTIFIERS:
        assert not hasattr(window, name), f"Legacy appearance restore reactivated {name}"
    assert not hasattr(RenderCameraSceneMixin, "_apply_subdivision")


def test_removed_action_modules_and_assets_are_absent() -> None:
    """Deleted implementations and icons must not remain packageable."""
    removed_paths = (
        "assets/images/mesh_overlay.svg",
        "assets/images/visual_refine.svg",
        "services/render_subdivision_policy.py",
        "ui_components/render_visual_mesh_overlay_mixin.py",
    )

    assert all(not (ROOT / path).exists() for path in removed_paths)

