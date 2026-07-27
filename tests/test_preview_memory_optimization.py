from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from services.model_generation_result import generate_model_result
from services.preview_generation_policy import with_memory_optimized_preview
from services.process_memory import ProcessMemorySnapshot
from services.solid_volume_source import solid_volume_input_from_model


class PreviewMemoryOptimizationTest(unittest.TestCase):
    """Protect the reversible coarse-mesh Preview memory path."""

    def test_optimized_preview_preserves_fields_and_records_rss(self) -> None:
        """Preview streaming must preserve generated fields and record RSS."""
        model = _model()
        field = model.solid_signed_field
        snapshots = [ProcessMemorySnapshot(10, 20), ProcessMemorySnapshot(12, 24)]
        with (
            patch("services.model_generation_result.generate_model", return_value=model) as generate,
            patch("services.model_generation_result.process_memory_snapshot", side_effect=snapshots),
            patch("services.model_generation_result.trim_grid_caches") as trim,
        ):
            result = generate_model_result(
                "Normal", with_memory_optimized_preview({"mesh": 0.2}),
                None, None, None, True,
            )

        self.assertTrue(result.is_success)
        self.assertTrue(generate.call_args.args[5])
        self.assertTrue(generate.call_args.args[1]["_preview"])
        self.assertAlmostEqual(0.2, generate.call_args.args[1]["mesh"])
        self.assertIs(result.value.solid_signed_field, field)
        self.assertNotIn("preview_memory_optimized", result.value.profile)
        self.assertIn("preview_process_peak_rss_mib", result.value.profile)
        self.assertTrue(solid_volume_input_from_model(result.value).is_success)
        trim.assert_called_with(0)

    def test_generate_path_does_not_compact_or_add_preview_telemetry(self) -> None:
        """Generate must retain its existing fields and profile."""
        model = _model()
        solid_field = model.solid_signed_field
        with patch("services.model_generation_result.generate_model", return_value=model) as generate:
            result = generate_model_result("Normal", {"mesh": 0.2}, None, None, None, False)

        self.assertTrue(result.is_success)
        self.assertFalse(generate.call_args.args[5])
        self.assertIs(result.value.solid_signed_field, solid_field)
        self.assertNotIn("preview_memory_optimized", result.value.profile)


def _model() -> SimpleNamespace:
    """Build a generated-model test double with aliased volume fields."""
    field = np.arange(1_000_000, dtype=np.float32).reshape(100, 100, 100)
    return SimpleNamespace(
        vertices=np.array([[0.0, 0.0, 0.0]], dtype=np.float32),
        faces=np.array([[0, 0, 0]], dtype=np.int32),
        visualization_field=field,
        field_view_field=field,
        thickness_field=field,
        solid_signed_field=field,
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        profile={},
    )


if __name__ == "__main__":
    unittest.main()
