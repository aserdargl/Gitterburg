from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MeshGenerationWarningTest(unittest.TestCase):
    """Regression tests that high mesh no longer asks for confirmation."""

    def test_main_generation_does_not_confirm_expensive_mesh(self) -> None:
        """Main generation must not restore the old high-mesh warning dialog."""
        source = (ROOT / "ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("if not self._confirm_expensive_mesh_request(mode, values, preview):", source)
        self.assertIn("def _confirm_expensive_mesh_request", source)
        self.assertNotIn("High mesh cost", source)
        self.assertNotIn("mesh_generation_warning", source)
        self.assertNotIn("QMessageBox.StandardButton.Yes", source)


if __name__ == "__main__":
    unittest.main()
