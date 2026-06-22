import unittest

import ast
from pathlib import Path


class GenerationRenderBoundaryTests(unittest.TestCase):
    """Regression tests for generation success when the viewport cannot render."""

    def test_render_current_model_uses_viewport_result_boundary(self) -> None:
        """Generation rendering must report viewport availability separately."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("def _try_render_current_model", source)
        self.assertIn("RenderResult.unavailable", source)
        self.assertIn("self._set_generation_status_text(mode, preview, result.viewport_available)", source)

    def test_render_failure_does_not_report_generation_error(self) -> None:
        """Viewport failures must not call the generation error reporter."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        render_start = source.index("    def _render_current_model")
        status_start = source.index("    def _set_generation_status_text", render_start)
        render_body = source[render_start:status_start]

        self.assertNotIn("_report_error", render_body)
        self.assertIn("RenderResult.unavailable", source)

    def test_try_render_current_model_stays_small(self) -> None:
        """Current model render orchestration must stay split into helpers."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        segment = _function_source(source, "_try_render_current_model")

        self.assertLessEqual(len(segment.splitlines()), 15)
        self.assertIn("_prepare_viewport_for_current_model", segment)
        self.assertIn("_apply_current_model_render", segment)


def _function_source(source: str, function_name: str) -> str:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            return ast.get_source_segment(source, node) or ""
    return ""


if __name__ == "__main__":
    unittest.main()
