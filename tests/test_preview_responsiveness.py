from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


class PreviewResponsivenessTests(unittest.TestCase):
    def test_live_preview_uses_lightweight_budgets(self) -> None:
        source = _source("ui_components/main_window_state.py")
        generation_source = _source("ui_components/main_window_generation_mixin.py")
        constants = _source("constants.py")

        self.assertIn("preview_point_budget: int = MODEL_PREVIEW_POINT_BUDGET", source)
        self.assertIn("live_preview_point_budget: int = MODEL_LIVE_PREVIEW_POINT_BUDGET", source)
        self.assertIn("cad_live_preview_mesh_points: int = DEFAULT_CAD_LIVE_PREVIEW_MESH_POINTS", source)
        self.assertIn("cad_live_preview_point_budget: int = MODEL_CAD_PREVIEW_POINT_BUDGET", source)
        self.assertIn("MODEL_PREVIEW_POINT_BUDGET = 350_000", constants)
        self.assertIn("MODEL_LIVE_PREVIEW_POINT_BUDGET = 180_000", constants)
        self.assertIn("MODEL_CAD_PREVIEW_POINT_BUDGET = 220_000", constants)
        self.assertIn(
            "def _point_budget_for_run(self, preview: bool, mode: str | None = None) -> int | None:\n            return None",
            generation_source,
        )
        self.assertNotIn("self.preview_point_budget = 900_000", source)
        self.assertNotIn("self.live_preview_point_budget = 450_000", source)

    def test_active_preview_is_replaced_instead_of_queued(self) -> None:
        source = _source("ui_components/main_window_generation_mixin.py")
        constants = _source("ui_components/main_window_generation_constants.py")

        self.assertIn("def _replace_active_preview_request(self, request: GenerationRequest) -> bool:", source)
        self.assertIn("self.cancel_active_generation(clear_pending=False)", source)
        self.assertIn("GENERATION_PREVIEW_SKIPPED_STATUS_TEMPLATE", source)
        self.assertIn("preview skipped while generation is running", constants)

    def test_live_preview_toggle_keys_are_centralized(self) -> None:
        source = _source("ui_components/main_window_generation_mixin.py")
        custom_page_source = _source("ui_components/custom_pages.py")
        constants = _source("ui_components/live_preview_policy_constants.py")

        self.assertIn("self.live_preview_policy.toggle_key", source)
        self.assertNotIn('if mode == "Custom Field":', source)
        self.assertIn("self.app.live_preview_policy.toggle_key(mode)", custom_page_source)
        self.assertNotIn('self.app.inputs["cf_live_preview"]', custom_page_source)
        self.assertIn('CUSTOM_FIELD_LIVE_PREVIEW_KEY = "cf_live_preview"', constants)

    def test_region_preview_does_not_clear_scene_before_worker(self) -> None:
        source = _source("ui_components/region_studio_generation_mixin.py")

        self.assertIn(
            "if not preview:\n                self._region_studio_clear_view_before_generate()",
            source,
        )


if __name__ == "__main__":
    unittest.main()
