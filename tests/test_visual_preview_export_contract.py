from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from services.product_action_queue import ProductActionQueue
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


ROOT = Path(__file__).resolve().parents[1]


class VisualPreviewExportContractTest(unittest.TestCase):
    """Prevent the old Preview-to-export shortcut from returning."""

    def test_surface_and_step_exports_require_an_exact_product(self) -> None:
        """Both main export paths must pass through product generation."""
        source = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")

        surface = source.split("def save_current_surface_mesh", 1)[1].split("def _start_surface_mesh_export", 1)[0]
        step = source.split("def save_current_step_solid", 1)[1].split("def _select_step_solid_filename", 1)[0]
        self.assertIn("ensure_product_for_action", surface)
        self.assertIn("ensure_product_for_action", step)
        self.assertNotIn("_current_export_mesh_arrays", surface)

    def test_only_exact_mesh_completion_releases_pending_export(self) -> None:
        """Direct P geometry must not masquerade as an exact triangle product."""
        source = (ROOT / "ui_components" / "main_window_generation_mixin.py").read_text(encoding="utf-8")
        finished = source.split("def _handle_generation_finished", 1)[1].split("def _store_generated_model", 1)[0]

        self.assertIn("if not preview and not direct_geometry:", finished)
        self.assertIn("_complete_product_action(cache_key)", finished)
        self.assertIn("_mark_current_model_kind(preview, cache_key, direct_geometry)", finished)

    def test_region_step_export_waits_for_exact_region_generation(self) -> None:
        """Region Studio must release STEP only after its full worker succeeds."""
        source = (ROOT / "ui_components" / "region_studio_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("_complete_product_action(REGION_PRODUCT_CACHE_KEY)", source)
        self.assertIn("product_action_queue.cancel(REGION_PRODUCT_CACHE_KEY)", source)

    def test_preview_is_replaced_before_queued_export_runs(self) -> None:
        """Export must wait until the matching exact request completes."""
        host = _ProductHost()
        calls: list[str] = []

        completed = host.ensure_product_for_action(lambda: calls.append("export"))

        self.assertFalse(completed)
        self.assertEqual(["exact"], host.started_keys)
        self.assertEqual([], calls)
        host._complete_product_action("preview")
        self.assertEqual([], calls)
        host._mark_current_model_kind(False, "exact")
        host._complete_product_action("exact")
        self.assertEqual(["export"], calls)


class _ProductHost(MainWindowGenerationMixin):
    def __init__(self) -> None:
        self.current_mode = "Normal"
        self.current_model = object()
        self.current_mesh = None
        self.current_model_is_visual_preview = True
        self.current_product_cache_key = None
        self.product_action_queue = ProductActionQueue()
        self.placeholder_modes = set()
        self.started_keys: list[str] = []

    def _prepare_product_request(self):
        return SimpleNamespace(cache_key="exact")

    def _start_product_request(self, request) -> None:
        self.started_keys.append(request.cache_key)


if __name__ == "__main__":
    unittest.main()
