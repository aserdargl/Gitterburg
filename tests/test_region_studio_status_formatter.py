from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import unittest

from ui_components.region_studio_status_formatter import RegionStudioStatusFormatter


@dataclass(frozen=True)
class Stats:
    """Small mesh stats test double."""

    surface_area: float
    solid_volume: float
    relative_density: float
    porosity: float


@dataclass(frozen=True)
class Model:
    """Small generated model test double."""

    stats: Stats | None = None
    faces: tuple = ()
    profile: dict | None = None
    overlay_info: dict | None = None


class RegionStudioStatusFormatterTest(unittest.TestCase):
    """Regression tests for Region Studio status formatting."""

    def test_status_without_stats_uses_faces_and_resolution(self) -> None:
        """Models without stats must still report face count."""
        text = RegionStudioStatusFormatter().model_status("Run", Model(faces=(1, 2)), "EN", " | Grid: 2x2x2")
        self.assertEqual("Run | Faces: 2 | Grid: 2x2x2", text)

    def test_english_status_includes_model_metrics(self) -> None:
        """English status must keep existing metric labels."""
        text = RegionStudioStatusFormatter().model_status("Run", _model_with_stats(), "EN", "")
        self.assertIn("Surface Area: 1.250 mm^2", text)
        self.assertIn("Density: 25.00%", text)

    def test_turkish_status_includes_model_metrics(self) -> None:
        """Turkish status must keep existing ASCII labels."""
        text = RegionStudioStatusFormatter().model_status("Run", _model_with_stats(), "TR", "")
        self.assertIn("Yuzey Alani: 1.250 mm^2", text)
        self.assertIn("Yogunluk: 25.00%", text)

    def test_warning_message_formats_interphase_warnings(self) -> None:
        """Warnings must format the interphase auto-lightening message."""
        message = RegionStudioStatusFormatter().warning_message(_model_with_warning())
        self.assertIsNotNone(message)
        self.assertEqual("Interphase Auto-Lightening", message.title)
        self.assertIn("Interphase otomatik hafifletildi.", message.body)
        self.assertIn("mesh 120 -> 60", message.body)
        self.assertIn("grid 32, seed 12, iteration 2", message.body)

    def test_mixin_delegates_status_formatting(self) -> None:
        """Region Studio mixin must not own status or warning templates."""
        source = Path("ui_components/region_studio_generation_mixin.py").read_text(encoding="utf-8")
        self.assertIn("self.app.region_studio_status_formatter.model_status", source)
        self.assertIn("self.app.region_studio_status_formatter.warning_message", source)
        self.assertNotIn("Surface Area:", source)
        self.assertNotIn("Interphase otomatik hafifletildi.", source)


def _model_with_stats() -> Model:
    return Model(Stats(1.25, 0.5, 0.25, 0.75), faces=(1, 2, 3))


def _model_with_warning() -> Model:
    warning = {
        "requested_mesh": 120,
        "applied_mesh": 60,
        "requested_point_budget": 900,
        "applied_point_budget": 300,
        "grid_size": 32,
        "seed_count": 12,
        "centroidal_iterations": 2,
    }
    return Model(overlay_info={"warnings": [warning]})


if __name__ == "__main__":
    unittest.main()
