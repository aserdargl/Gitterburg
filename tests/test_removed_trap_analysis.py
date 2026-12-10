"""Regression checks for the removed Trap analysis feature."""

from pathlib import Path

from source_behavior_fixtures import behavior_window  # noqa: F401


ROOT = Path(__file__).resolve().parents[1]
TRAP_SOURCE_PATHS = (
    ROOT / "services" / "printability_constants.py",
    ROOT / "services" / "printability_trap_analysis.py",
)


def test_trap_sources_and_runtime_routes_are_removed(window) -> None:
    """Trap must not return through its source files or former UI routes."""
    assert all(not path.exists() for path in TRAP_SOURCE_PATHS)
    from PySide6.QtWidgets import QPushButton

    assert not hasattr(window, "current_trap_overlay")
    assert not hasattr(window, "trap_analysis")
    assert not any("trap" in button.text().lower() for button in window.findChildren(QPushButton))
    assert "trap_analysis" not in window.collect_project_state()
