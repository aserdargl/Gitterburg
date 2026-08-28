from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MeshGenerationWarningTest(unittest.TestCase):
    """Regression tests for non-blocking topology-preserving Auto Mesh warnings."""

    def test_expensive_auto_mesh_uses_status_notification_without_confirmation(self) -> None:
        """The removed modal confirmation path must not return."""
        source = (ROOT / "ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        constants = (ROOT / "services/mesh_auto_spacing_constants.py").read_text(encoding="utf-8")

        self.assertIn("self._remember_expensive_mesh_warning(values, preview or direct_geometry)", source)
        self.assertIn("values.get(AUTO_MESH_ACTIVE_KEY)", source)
        self.assertIn("MESH_EXPENSIVE_WARNING_POINT_THRESHOLD", source)
        self.assertIn("StatusSeverity.WARNING", source)
        self.assertIn("_publish_pending_auto_mesh_warning()", source)
        self.assertNotIn("_confirm_expensive_mesh_request", source)
        self.assertNotIn("show_question_box(", source)
        self.assertNotIn("QMessageBox.StandardButton", source)
        self.assertNotIn("Continue?", constants)
        self.assertNotIn("High mesh cost", source)
        self.assertNotIn("mesh_generation_warning", source)


if __name__ == "__main__":
    unittest.main()
