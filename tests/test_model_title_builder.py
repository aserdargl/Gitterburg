from __future__ import annotations

import unittest

from services.model_title_builder import build_model_title


class ModelTitleBuilderTest(unittest.TestCase):
    """Regression tests for generated model title building."""

    def test_model_service_delegates_title_building(self) -> None:
        from source_pipeline_fixtures import model_stage_call

        model, call = model_stage_call("build_model_title", "services.model_result_assembler")
        self.assertEqual("Normal", call.args[0])
        self.assertEqual("Gyroid", call.args[1]["tpms"])
        self.assertEqual(build_model_title(*call.args, **call.kwargs), model.title)

    def test_hybrid_title_uses_structure_names(self) -> None:
        """Hybrid title must keep its structure-name display behavior."""
        values = {"structures": [{"name": "Gyroid"}, {"tpms": "Schwarz P"}]}
        self.assertEqual("Gyroid + Schwarz P | Hybrid", build_model_title("Hybrid", values))

    def test_fusion_title_falls_back_to_mode_name(self) -> None:
        """Fusion title must fall back to the mode when structures are absent."""
        self.assertEqual("Fusion Studio", build_model_title("Fusion Studio", {"structures": []}))


if __name__ == "__main__":
    unittest.main()
