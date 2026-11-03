from __future__ import annotations

from dataclasses import dataclass
import unittest

from services.multiple_design_constants import (
    MULTIPLE_SAMPLE_DENSITY_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_POROSITY_KEY,
    MULTIPLE_SAMPLE_SOLID_VOLUME_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_SURFACE_AREA_KEY,
)
from ui_components.generation_status_formatter import (
    GenerationStatusFormatter,
    GenerationStatusInput,
)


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
    "physical_thickness_mm": 0.64,
    "physical_thickness_approximate": 1.0,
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
    profile: dict[str, object]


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

        self.assertIn("Gyroid | Visual Preview | Display only", text)
        self.assertNotIn("Density:", text)
        self.assertIn("Grid: 10x11x12", text)
        self.assertIn("Viewport unavailable", text)

    def test_final_status_uses_stats_format_and_timing(self) -> None:
        """Final status must preserve localized stats format input."""
        stats_format = (
            "Model: {title} | Description: {description} | Density: {density:.2f}%"
        )
        text = GenerationStatusFormatter().status_text(
            GenerationStatusInput(
                make_model(), stats_format, "Custom equation", False, True
            )
        )

        self.assertIn("Description: Custom equation", text)
        self.assertIn("Calculation Time: 1.20 s", text)
        self.assertIn("Physical Thickness~0.64 mm", text)
        self.assertIn("thickness calculation 0.30 s", text)
        self.assertNotIn("thickness 0.30s", text)
        self.assertIn("Budget limited", text)

    def test_streamed_status_exposes_backend_and_field_reuse(self) -> None:
        """Streamed generation must report the optimization that was applied."""
        model = make_model()
        model.profile.update(
            {
                "field_backend": "CPU streamed",
                "stream_threshold_seconds": 0.3,
                "stream_mesh_seconds": 0.7,
                "stream_field_cache_hits": 7,
                "stream_field_cache_misses": 1,
                "stream_field_cache_bytes": 32 * 1024**2,
            }
        )
        text = GenerationStatusFormatter().status_text(
            GenerationStatusInput(model, "Model: {title}", "Normal", False, True)
        )

        self.assertIn("CPU streamed", text)
        self.assertIn("field reuse 7/8", text)
        self.assertIn("cache 32.0 MiB", text)

    def test_final_status_includes_applied_method_and_equations(self) -> None:
        """Completed generation must retain its academic method record."""
        status_input = GenerationStatusInput(
            make_model(),
            "Model: {title} | Description: {description}",
            "Density threshold and iso-surface extraction",
            False,
            True,
            operation="Normal",
            academic_details="Gyroid\nF(X,Y,Z) = 0",
        )

        text = GenerationStatusFormatter().status_text(status_input)

        self.assertIn("Academic record: Operation=Normal", text)
        self.assertIn(
            "Applied method/model=Density threshold and iso-surface extraction", text
        )
        self.assertIn("Equations and method definitions: Gyroid F(X,Y,Z) = 0", text)

    def test_preview_status_does_not_claim_a_completed_academic_record(self) -> None:
        """Preview feedback must remain compact and distinct from final results."""
        status_input = GenerationStatusInput(
            make_model(),
            "",
            "Normal",
            True,
            True,
            operation="Normal",
            academic_details="F(X,Y,Z) = 0",
        )

        text = GenerationStatusFormatter().status_text(status_input)

        self.assertNotIn("Academic record:", text)

    def test_multiple_status_lists_each_sample_technical_summary(self) -> None:
        """Multiple status must expose each sample instead of only aggregate stats."""
        model = make_model()
        model.profile["multiple_samples"] = [
            _multiple_sample("S1", "tpms", "Gyroid", 0.25, 0.75, 1.2, 0.4),
            _multiple_sample("S2", "lattice", "BCC", 30.0, 70.0, 2.3, 0.8),
        ]

        text = GenerationStatusFormatter().status_text(
            GenerationStatusInput(model, "Model: {title}", "Multiple", False, True)
        )

        self.assertIn("Samples: S1: tpms/Gyroid D 25.00% P 75.00% A 1.2 V 0.4", text)
        self.assertIn("S2: lattice/BCC D 30.00% P 70.00% A 2.3 V 0.8", text)

    def test_main_window_delegates_generation_status_formatting(self):
        from unittest.mock import Mock
        from localization import UI_LABELS
        from ui_components.main_window_generation_mixin import MainWindowGenerationMixin

        host = MainWindowGenerationMixin()
        host.current_model = make_model()
        host.current_language = "EN"
        host._generation_status_descriptor = Mock(return_value="Normal descriptor")
        host._generation_academic_details = Mock(return_value="equation")
        host.status = Mock()
        host.generation_status_formatter = Mock()
        host.generation_status_formatter.status_text.return_value = "formatted result"
        host._set_generation_status_text("Normal", False, False)
        value = host.generation_status_formatter.status_text.call_args.args[0]
        self.assertIs(host.current_model, value.model)
        self.assertEqual("Normal descriptor", value.descriptor)
        self.assertEqual("equation", value.academic_details)
        self.assertFalse(value.preview)
        self.assertFalse(value.viewport_available)
        self.assertEqual(UI_LABELS["EN"], value.labels)
        host.status.setText.assert_called_once_with("formatted result")


def _multiple_sample(
    name: str,
    family: str,
    structure: str,
    density: float,
    porosity: float,
    area: float,
    volume: float,
) -> dict[str, object]:
    return {
        MULTIPLE_SAMPLE_NAME_KEY: name,
        MULTIPLE_SAMPLE_FAMILY_KEY: family,
        MULTIPLE_SAMPLE_STRUCTURE_KEY: structure,
        MULTIPLE_SAMPLE_DENSITY_KEY: density,
        MULTIPLE_SAMPLE_POROSITY_KEY: porosity,
        MULTIPLE_SAMPLE_SURFACE_AREA_KEY: area,
        MULTIPLE_SAMPLE_SOLID_VOLUME_KEY: volume,
    }


if __name__ == "__main__":
    unittest.main()
