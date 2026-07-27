from __future__ import annotations

import inspect
import unittest

from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin


class RegionStudioLocalLiveTests(unittest.TestCase):
    """Regression tests for Region Studio local Live button behavior."""

    def test_local_live_toggle_schedules_preview_immediately(self) -> None:
        """Turning local Live on must not wait for a later parameter edit."""
        source = inspect.getsource(RegionStudioGenerationMixin._region_studio_local_live_toggled)

        self.assertIn("self._region_studio_schedule_single_region(control)", source)

    def test_local_region_generate_reports_running_status(self) -> None:
        """Local Generate must use the cancellable process path."""
        source = inspect.getsource(RegionStudioGenerationMixin._region_studio_generate_single_region)

        self.assertIn('status_prefix=f"{recipe.name} region {action}"', source)
        self.assertIn("self._region_studio_generate_async", source)
        self.assertNotIn("region_single_model_builder.build", source)


if __name__ == "__main__":
    unittest.main()
