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


def test_gradient_advanced_paths_stay_disconnected():
    """Removed integrations cannot be referenced by executable production code."""
    import ast

    forbidden = {Path(path).stem for path in REMOVED_PATHS}
    violations = []
    for root in PRODUCTION_ROOTS:
        for path in Path(root).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or "", *(item.name for item in node.names)]
                elif isinstance(node, ast.Name):
                    names = [node.id]
                elif isinstance(node, ast.Attribute):
                    names = [node.attr]
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    names = [node.value]
                else:
                    continue
                if any(
                    set(name.split(".")) & forbidden
                    or any(token in name for token in FORBIDDEN_TOKENS)
                    for name in names
                ):
                    violations.append((str(path), node.lineno))
    assert not violations
