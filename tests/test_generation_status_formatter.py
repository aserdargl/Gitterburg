from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import unittest

from ui_components.generation_status_formatter import GenerationStatusFormatter, GenerationStatusInput


MODEL_PROFILE = {
    "total": 1.2,
    "grid": 0.1,
    "field": 0.2,
    "thickness": 0.3,
    "mesh_extract": 0.4,
    "stats": 0.5,
    "resolution_applied_x": 10,
    "resolution_applied_y": 11,
    "resolution_applied_z": 12,
    "resolution_requested_mesh": 20,
    "resolution_applied_mesh": 18,
    "resolution_requested_spacing_mm": 0.05,
    "resolution_applied_spacing_mm": 0.06,
    "resolution_applied_points": 1320,
    "resolution_budget_limited": 1.0,
}


@dataclass(frozen=True)
class Stats:
    """Small stats object for status formatter tests."""

    relative_density: float
    porosity: float
    surface_area: float
    solid_volume: float


@dataclass(frozen=True)
class Model:
    """Small model object for status formatter tests."""

    title: str
    description: str
    stats: Stats
    profile: dict[str, float]


def make_model() -> Model:
    """Build a model with profile values used in status text."""
    return Model(
        title="Gyroid",
        description="Normal",
        stats=Stats(0.25, 0.75, 12.3456, 4.5678),
        profile=MODEL_PROFILE.copy(),
    )


class GenerationStatusFormatterTest(unittest.TestCase):
    """Regression tests for generation status formatting."""

    def test_preview_status_includes_resolution_and_viewport_note(self) -> None:
        """Preview status must keep the viewport warning as a suffix."""
        text = GenerationStatusFormatter().status_text(
            GenerationStatusInput(make_model(), "", "Normal", True, False)
        )

        self.assertIn("Gyroid | Preview | Density: 25.00%", text)
        self.assertIn("Grid: 10x11x12", text)
        self.assertIn("Viewport unavailable", text)

    def test_final_status_uses_stats_format_and_timing(self) -> None:
        """Final status must preserve localized stats format input."""
        stats_format = "Model: {title} | Description: {description} | Density: {density:.2f}%"
        text = GenerationStatusFormatter().status_text(
            GenerationStatusInput(make_model(), stats_format, "Custom equation", False, True)
        )

        self.assertIn("Description: Custom equation", text)
        self.assertIn("Time: 1.20s", text)
        self.assertIn("grid 0.10s, field 0.20s, thickness 0.30s, mesh 0.40s, stats 0.50s", text)
        self.assertIn("Budget limited", text)

    def test_main_window_delegates_generation_status_formatting(self) -> None:
        """The main window mixin must not own the status formatting details."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")

        self.assertIn("self.generation_status_formatter.status_text", source)
        self.assertNotIn("resolution_applied_x", source)
        self.assertNotIn("Viewport unavailable; model generated", source)


if __name__ == "__main__":
    unittest.main()
