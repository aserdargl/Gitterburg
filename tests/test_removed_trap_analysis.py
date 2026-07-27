"""Regression checks for the removed Trap analysis feature."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TRAP_SOURCE_PATHS = (
    ROOT / "services" / "printability_constants.py",
    ROOT / "services" / "printability_trap_analysis.py",
    ROOT / "browser" / "client" / "src" / "presentation" / "three" / "trapAnalysis.ts",
)
ACTIVE_SOURCE_PATHS = (
    ROOT / "services" / "responsiveness_constants.py",
    ROOT / "ui_components" / "main_window_generation_mixin.py",
    ROOT / "ui_components" / "main_window_language_audio_mixin.py",
    ROOT / "ui_components" / "main_window_layout.py",
    ROOT / "ui_components" / "main_window_state.py",
    ROOT / "ui_components" / "render_camera_scene_mixin.py",
    ROOT / "browser" / "client" / "src" / "presentation" / "components" / "PreviewViewport.tsx",
    ROOT / "browser" / "client" / "src" / "presentation" / "components" / "ViewportControls.tsx",
    ROOT / "browser" / "client" / "src" / "presentation" / "three" / "EngineeringViewport.ts",
    ROOT / "browser" / "client" / "src" / "presentation" / "three" / "PreviewScene.ts",
)


def test_trap_sources_and_runtime_routes_are_removed() -> None:
    """Trap must not return through its source files or former UI routes."""
    assert all(not path.exists() for path in TRAP_SOURCE_PATHS)
    source = "\n".join(path.read_text(encoding="utf-8") for path in ACTIVE_SOURCE_PATHS)
    for removed_name in (
        "trap_analysis",
        "current_trap_overlay",
        "TRAP_ANALYSIS",
        "analyzeTraps",
        "onTrap",
        "trapAnalysis",
    ):
        assert removed_name not in source
