from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMPARE_FILES = (
    ROOT / "ui_components" / "compare_windows.py",
    ROOT / "ui_components" / "compare_render_controls_mixin.py",
    ROOT / "ui_components" / "compare_camera_export_mixin.py",
)


class VedoCompareWindowTest(unittest.TestCase):
    """Protect the Vedo window from split lazy dependency state."""

    def test_compare_modules_use_shared_rendering_dependencies(self) -> None:
        """The legacy per-module None dependency must not return."""
        sources = [path.read_text(encoding="utf-8") for path in COMPARE_FILES]

        self.assertTrue(all("compare_rendering_dependencies import" in source for source in sources))
        self.assertTrue(all("_vedo = None" not in source for source in sources))
        self.assertTrue(all("def _ensure_rendering_libs" not in source for source in sources))

    def test_compare_window_uses_compact_button_layout(self) -> None:
        """Vedo Preview buttons must stay compact and keep View controls in a 2x2 grid."""
        source = (ROOT / "ui_components" / "compare_windows.py").read_text(encoding="utf-8")

        self.assertIn("VEDO_COMPARE_BUTTON_WIDTH", source)
        self.assertIn("index // VEDO_COMPARE_VIEW_GRID_COLUMNS", source)
        self.assertNotIn("view_grid.addWidget(btn, 0, col)", source)
        self.assertNotIn("setFixedSize(110, 25)", source)
        self.assertNotIn("setFixedSize(115, 30)", source)


if __name__ == "__main__":
    unittest.main()
