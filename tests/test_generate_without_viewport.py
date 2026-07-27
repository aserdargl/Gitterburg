from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class GenerateWithoutViewportTests(unittest.TestCase):
    def test_model_mesh_is_built_before_viewport_guard(self):
        source = (ROOT / "ui_components" / "main_window_generation_mixin.py").read_text(encoding="utf-8")
        start = source.index("    def _render_current_model(self, mode: str, preview: bool) -> None:")
        end = source.index("    def _set_generation_status_text", start)
        body = source[start:end]

        self.assertLess(
            body.index("mesh_result = self._prepare_render_mesh_with_progress()"),
            body.index('if getattr(self, "plotter", None) is None:'),
        )
        self.assertIn("self._build_pyvista_mesh(self.current_model)", body)
        self.assertIn("RenderResult.unavailable(GENERATION_VIEWPORT_UNAVAILABLE_MESSAGE)", body)
        self.assertNotIn('self.status.setText("Viewport is not available.")', body)


if __name__ == "__main__":
    unittest.main()
