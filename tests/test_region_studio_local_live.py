from __future__ import annotations

import unittest

from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin


class RegionStudioLocalLiveTests(unittest.TestCase):
    """Regression tests for Region Studio local Live button behavior."""

    def test_local_live_toggle_schedules_preview_immediately(self) -> None:
        from unittest.mock import Mock

        host = RegionStudioGenerationMixin()
        host._region_studio_schedule_single_region = Mock()
        control = {}
        host._region_studio_local_live_toggled(control, False)
        host._region_studio_schedule_single_region.assert_not_called()
        host._region_studio_local_live_toggled(control, True)
        host._region_studio_schedule_single_region.assert_called_once_with(control)

    def test_local_region_generate_reports_running_status(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from services.region_project_domain import RegionProject, RegionRecipe

        for preview in (False, True):
            host = RegionStudioGenerationMixin()
            control = {}
            host.app = SimpleNamespace(region_studio_controls=[control], region_studio_project=RegionProject(regions=[RegionRecipe("R1", "part.stl")]), current_model=object())
            host._region_studio_sync_project = Mock()
            host._region_studio_generate_async = Mock()
            host._region_studio_generate_single_region(control, preview)
            call = host._region_studio_generate_async.call_args
            self.assertEqual((preview,), call.args)
            self.assertEqual("R1 region " + ("live" if preview else "generate"), call.kwargs["status_prefix"])
            self.assertEqual(1, len(call.kwargs["project_override"].regions))
            self.assertIs(host.app.current_model, call.kwargs["single_input"].current_model)


if __name__ == "__main__":
    unittest.main()
