from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class StopActiveOperationsTest(unittest.TestCase):
    """Regression coverage for shared stop and close cancellation paths."""

    def test_clear_and_close_use_shared_stop_path(self) -> None:
        """Stop buttons and window close must route through one owner."""
        source = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")

        self.assertIn("def stop_active_operations(self) -> bool:", source)
        self.assertIn("if self.stop_active_operations():", source)
        self.assertIn("def closeEvent(self, event) -> None:", source)
        self.assertIn("self.stop_active_operations()", source)

    def test_fdm_stop_does_not_bypass_shared_stop_path(self) -> None:
        """FDM Stop must not reintroduce a local generation cancel path."""
        source = (ROOT / "ui_components" / "main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        block = source.split("def stop_fdm_printing_operation", 1)[1].split("def _store_fdm_layer_metrics", 1)[0]

        self.assertIn("self.stop_active_operations()", block)
        self.assertNotIn("self.cancel_active_generation()", block)

    def test_sticky_stop_stays_on_clear_current_model(self) -> None:
        """The main red Stop button must keep using the shared clear owner."""
        source = (ROOT / "ui_components" / "sticky_actions_bar.py").read_text(encoding="utf-8")

        self.assertIn("owner.sticky_stop_btn.clicked.connect(owner.clear_current_model)", source)


if __name__ == "__main__":
    unittest.main()
