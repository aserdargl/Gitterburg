from __future__ import annotations

import unittest
from pathlib import Path

from main_ui import GitterburgApp


class InputPanelWidthAutoAdjustTest(unittest.TestCase):
    """Checks that input panel width follows mode-aware automatic sizing with manual override."""

    @staticmethod
    def _stub_app() -> GitterburgApp:
        app = GitterburgApp.__new__(GitterburgApp)
        app._manual_input_panel_width_by_mode = {}
        app._programmatic_panel_resize = False
        return app

    def test_manual_width_is_kept_per_mode(self) -> None:
        app = self._stub_app()
        app._manual_input_panel_width_by_mode = {"Normal": 520}
        app._measure_mode_panel_width = lambda mode: 700
        widths: list[int] = []
        app._set_input_panel_width = lambda width, update_controls=True, remember_manual=False: widths.append(width)

        app._apply_mode_panel_width("Normal")

        self.assertEqual(widths[-1], 520)

    def test_auto_width_is_used_when_no_manual_override(self) -> None:
        app = self._stub_app()
        app._manual_input_panel_width_by_mode = {}
        app._measure_mode_panel_width = lambda mode: 1500
        widths: list[int] = []
        app._set_input_panel_width = lambda width, update_controls=True, remember_manual=False: widths.append(width)

        app._apply_mode_panel_width("Gradient")

        self.assertEqual(widths[-1], 720)

    def test_auto_width_can_shrink_below_legacy_default(self) -> None:
        app = self._stub_app()
        app._manual_input_panel_width_by_mode = {}
        app._measure_mode_panel_width = lambda mode: 386

        self.assertEqual(app._resolve_input_panel_width("Normal"), 386)

    def test_auto_width_stays_mode_specific_without_manual_override(self) -> None:
        app = self._stub_app()
        app._manual_input_panel_width_by_mode = {}
        measured = {"Normal": 386}
        app._measure_mode_panel_width = lambda mode: measured[mode]

        self.assertEqual(app._resolve_input_panel_width("Normal"), 386)
        self.assertEqual(app._resolve_input_panel_width("Hybrid"), 612)

    def test_hybrid_width_uses_hint_without_expensive_measurement(self) -> None:
        app = self._stub_app()
        app._manual_input_panel_width_by_mode = {}

        def fail_measurement(mode: str) -> int:
            raise AssertionError(f"{mode} should use the central width hint")

        app._measure_mode_panel_width = fail_measurement

        self.assertEqual(app._resolve_input_panel_width("Hybrid"), 612)

    def test_texture_studio_stays_within_its_compact_width(self) -> None:
        app = self._stub_app()
        app._manual_input_panel_width_by_mode = {"Texture Studio": 520}

        self.assertEqual(app._resolve_input_panel_width("Texture Studio"), 360)

    def test_programmatic_width_is_not_saved_as_manual_override(self) -> None:
        app = self._stub_app()
        app.current_mode = "Normal"
        app._programmatic_panel_resize = True
        app._schedule_left_panel_state_save = lambda: None

        app._remember_manual_input_panel_width(390, remember_manual=True)

        self.assertEqual(app._manual_input_panel_width_by_mode, {})

    def test_old_region_specific_path_is_removed(self) -> None:
        source = Path(__file__).resolve().parents[1] / "main_ui.py"
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("_auto_region_panel_width", text)
        self.assertNotIn("_set_input_panel_width(430", text)

    def test_auto_measurement_does_not_keep_default_width_as_floor(self) -> None:
        source = Path(__file__).resolve().parents[1] / "ui_components" / "main_window_mode_state_mixin.py"
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("[INPUT_PANEL_DEFAULT_WIDTH", text)
        self.assertNotIn("left_panel.sizeHint()", text)
        self.assertNotIn("sticky_actions_group.sizeHint().width()", text)
        self.assertIn("widget.minimumSizeHint().width()", text)
        self.assertIn("_collect_mode_panel_width_candidates", text)

    def test_widget_measurement_uses_required_width_not_comfort_width(self) -> None:
        source = Path(__file__).resolve().parents[1] / "ui_components" / "main_window_mode_state_mixin.py"
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("widget.sizeHint().width()", text)
        self.assertNotIn("maximumWidth() if widget.maximumWidth()", text)


if __name__ == "__main__":
    unittest.main()
