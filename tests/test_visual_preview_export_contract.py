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
        from unittest.mock import Mock, patch
        from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
        host = MainWindowGeometryProjectMixin()
        host.current_mode = "Normal"
        host.current_model = object()
        host.current_mesh = None
        host.current_model_is_visual_preview = True
        host._lattice_export_filename = lambda default: default
        host._select_step_solid_filename = lambda: "exact.step"
        host.ensure_product_for_action = Mock(return_value=False)
        host._start_surface_mesh_export = Mock()
        host._start_step_solid_export = Mock()
        with patch("ui_components.main_window_geometry_project_mixin.select_mesh_export_path", return_value=("stl", "exact.stl")):
            host.save_current_surface_mesh()
        host._start_surface_mesh_export.assert_not_called()
        callback = host.ensure_product_for_action.call_args.args[0]
        callback()
        host._start_surface_mesh_export.assert_called_once_with("exact.stl", "stl")
        host.save_current_step_solid()
        host._start_step_solid_export.assert_not_called()
        host.ensure_product_for_action.call_args.args[0]()
        host._start_step_solid_export.assert_called_once_with("exact.step")

    def test_only_exact_mesh_completion_releases_pending_export(self) -> None:
        from unittest.mock import Mock
        for preview, direct, expected in ((True, False, False), (False, True, False), (False, False, True)):
            host = MainWindowGenerationMixin()
            host.generation_lifecycle = SimpleNamespace(should_ignore_result=lambda _: False, active_request=__import__("services.generation_request", fromlist=["GenerationRequest"]).GenerationRequest(1, "Gradient", {}, preview, None, None, "Balanced", "exact", direct_geometry=direct), has_pending_request=lambda: False)
            host._store_generated_model = Mock()
            host.live_input_validation_controller = Mock()
            host._render_current_model = Mock()
            host.record_last_generated_product = Mock()
            host._show_rust_acceleration_warning = Mock()
            host._complete_product_action = Mock()
            model = object()
            host._handle_generation_finished(1, "Gradient", preview, "exact", model)
            self.assertIs(host.current_model, model)
            self.assertEqual(preview, host.current_model_is_visual_preview)
            self.assertEqual(direct, host.current_model_is_direct_geometry)
            self.assertEqual("exact" if expected else None, host.current_product_cache_key)
            self.assertEqual(int(expected), host._complete_product_action.call_count)
            if expected:
                host._complete_product_action.assert_called_once_with("exact")

    def test_region_step_export_waits_for_exact_region_generation(self) -> None:
        from unittest.mock import Mock, patch
        from PyQt6.QtCore import QProcess
        from tempfile import TemporaryDirectory
        from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin
        from services.product_action_queue import REGION_PRODUCT_CACHE_KEY
        for preview, cancelled in ((False, False), (True, False), (False, True)):
            with TemporaryDirectory() as directory:
                output = Path(directory) / "model.npz"
                output.touch()
                app = SimpleNamespace(_region_generation_handled=False, _region_generation_cancelled=cancelled,
                    _region_generation_output_path=output, _region_generation_preview=preview,
                    product_action_queue=Mock(), _gradient_data_available=lambda _: False,
                    _render_current_model=Mock(), record_last_generated_product=Mock(),
                    _complete_product_action=Mock(), current_mode="Region Studio")
                from tests.test_keyed_background_tasks import TaskHost
                from tests.qt_heartbeat import measure_operation
                from services.region_model_cache_loader import RegionModelCacheLoader
                scheduler = TaskHost()
                scheduler.__dict__.update(vars(app))
                scheduler.region_model_cache_loader = RegionModelCacheLoader()
                scheduler.region_single_model_builder = Mock()
                app = scheduler
                host = RegionStudioGenerationMixin()
                host.app = app
                host._qobject_is_valid = lambda process: False
                host._region_studio_generation_cleanup = Mock()
                host._region_studio_set_status = Mock()
                host._region_studio_model_status = Mock(return_value="ready")
                host._region_studio_show_generation_warnings = Mock()
                with patch("ui_components.region_studio_generation_mixin.load_generated_model_npz", return_value=object()):
                    measure_operation(lambda: host._region_studio_generation_finished(None, 0, QProcess.ExitStatus.NormalExit, []),
                                      lambda: not app._background_tasks and not app._background_pending)
                self.assertEqual(int(not preview and not cancelled), app._complete_product_action.call_count)
                if cancelled:
                    app.product_action_queue.cancel.assert_called_once_with(REGION_PRODUCT_CACHE_KEY)
                elif not preview:
                    app._complete_product_action.assert_called_once_with(REGION_PRODUCT_CACHE_KEY)
                host._region_studio_generation_cleanup.assert_called_once_with([])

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
