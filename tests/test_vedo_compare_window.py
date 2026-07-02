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


if __name__ == "__main__":
    unittest.main()

