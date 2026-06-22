from __future__ import annotations

from pathlib import Path
import unittest

from services.model_title_builder import build_model_title


class ModelTitleBuilderTest(unittest.TestCase):
    """Regression tests for generated model title building."""

    def test_model_service_delegates_title_building(self) -> None:
        """Model service must not own title-building mode branches."""
        service_source = Path("services/model_service.py").read_text(encoding="utf-8")
        assembly_source = Path("services/model_result_assembler.py").read_text(encoding="utf-8")
        self.assertIn("assemble_generated_model(", service_source)
        self.assertIn("build_model_title(", assembly_source)
        self.assertNotIn("def _build_title", service_source)

    def test_hybrid_title_uses_structure_names(self) -> None:
        """Hybrid title must keep its structure-name display behavior."""
        values = {"structures": [{"name": "Gyroid"}, {"tpms": "Schwarz P"}]}
        self.assertEqual("Gyroid + Schwarz P | Hybrid", build_model_title("Hybrid", values))

    def test_fusion_title_falls_back_to_mode_name(self) -> None:
        """Fusion title must fall back to the mode when structures are absent."""
        self.assertEqual("Fusion Studio", build_model_title("Fusion Studio", {"structures": []}))


if __name__ == "__main__":
    unittest.main()
