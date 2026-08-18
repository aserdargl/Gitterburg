"""Regression coverage for complete Gradient Advanced removal."""

from pathlib import Path


REMOVED_PATHS = (
    "services/gradient_control_point.py",
    "services/gradient_point_density_field.py",
    "services/gradient_spline_density_field.py",
    "ui_components/gradient_advanced_page_mixin.py",
    "ui_components/gradient_point_overlay_mixin.py",
)
FORBIDDEN_TOKENS = (
    "gradient_advanced",
    "gradient_control_points",
    "gradient_point_overlay",
)
PRODUCTION_ROOTS = ("services", "ui_components", "tools")


def test_gradient_advanced_sources_stay_removed() -> None:
    """Removed Advanced source modules must not return."""
    assert all(not Path(path).exists() for path in REMOVED_PATHS)


def test_gradient_advanced_paths_stay_disconnected() -> None:
    """Production code must not restore old Advanced integration tokens."""
    sources = _production_python_sources()
    assert all(token not in sources for token in FORBIDDEN_TOKENS)


def _production_python_sources() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for root in PRODUCTION_ROOTS
        for path in Path(root).rglob("*.py")
    )

