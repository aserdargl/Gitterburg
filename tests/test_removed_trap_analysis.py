"""Regression checks for the removed Trap analysis feature."""

from pathlib import Path

from source_behavior_fixtures import behavior_window  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]
TRAP_SOURCE_PATHS = (
    ROOT / "services" / "printability_constants.py",
    ROOT / "services" / "printability_trap_analysis.py",
    ROOT / "browser" / "client" / "src" / "presentation" / "three" / "trapAnalysis.ts",
)
BROWSER_CONTRACT_PATHS = (
    ROOT / "browser" / "client" / "src" / "presentation" / "components" / "PreviewViewport.tsx",
    ROOT / "browser" / "client" / "src" / "presentation" / "components" / "ViewportControls.tsx",
    ROOT / "browser" / "client" / "src" / "presentation" / "three" / "EngineeringViewport.ts",
    ROOT / "browser" / "client" / "src" / "presentation" / "three" / "PreviewScene.ts",
)


def test_trap_sources_and_runtime_routes_are_removed(window) -> None:
    """Trap must not return through its source files or former UI routes."""
    assert all(not path.exists() for path in TRAP_SOURCE_PATHS)
    from PySide6.QtWidgets import QPushButton

    assert not hasattr(window, "current_trap_overlay")
    assert not hasattr(window, "trap_analysis")
    assert not any("trap" in button.text().lower() for button in window.findChildren(QPushButton))
    assert "trap_analysis" not in window.collect_project_state()
    # Cross-language source contract: deleted browser callback names are forbidden.
    # These TypeScript modules cannot be imported by this Python test process.
    source = "\n".join(path.read_text(encoding="utf-8") for path in BROWSER_CONTRACT_PATHS)
    for removed_name in (
        "trap_analysis",
        "current_trap_overlay",
        "TRAP_ANALYSIS",
        "analyzeTraps",
        "onTrap",
        "trapAnalysis",
    ):
        assert removed_name not in source
