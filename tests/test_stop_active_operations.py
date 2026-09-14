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
        self.assertIn("self.cancel_active_background_tasks()", source)
        self.assertIn("self.stop_active_operations()", source)
        self.assertNotIn("if self.stop_active_operations():", source)
        self.assertIn("def closeEvent(self, event) -> None:", source)
        self.assertIn("self.stop_active_operations()", source)

    def test_fdm_stop_does_not_bypass_shared_stop_path(self) -> None:
        """FDM Stop must not reintroduce a local generation cancel path."""
        source = (ROOT / "ui_components" / "main_window_mode_state_mixin.py").read_text(encoding="utf-8")
        block = source.split("def stop_fdm_printing_operation", 1)[1].split("def _store_fdm_layer_metrics", 1)[0]

        self.assertIn("self.stop_active_operations()", block)
        self.assertNotIn("self.cancel_active_generation()", block)

    def test_status_stop_only_uses_the_shared_stop_owner(self) -> None:
        """The separate red Stop button must not clear the current model."""
        source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")

        self.assertIn("self.status_stop_button.clicked.connect(self.stop_active_operations)", source)
        self.assertIn("OperationProgressBar(self._sync_status_stop_button)", source)
        self.assertIn("self.status_stop_button.hide()", source)
        self.assertNotIn("self.status_stop_button.clicked.connect(self.clear_current_model)", source)

    def test_region_clear_stops_work_before_clearing(self) -> None:
        """Studio Clear must cancel workers and then clear the viewport."""
        source = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")
        block = source.split("def _region_studio_clear", 1)[1].split("def _region_studio_refresh_table", 1)[0]

        self.assertLess(block.index("self.app.stop_active_operations()"), block.index("RegionProject()"))
        self.assertIn("self.app._clear_current_model_state()", block)


if __name__ == "__main__":
    unittest.main()
