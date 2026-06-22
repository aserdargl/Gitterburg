from __future__ import annotations

from pathlib import Path
import unittest

from core.libraries import auxetic_library, lattice_library, tpms_library
from services.model_lattice_evaluator import resolve_lattice_evaluator


class ModelLatticeEvaluatorTest(unittest.TestCase):
    """Regression tests for lattice evaluator resolution."""

    def test_resolves_known_lattice_families(self) -> None:
        """Known families must keep their existing evaluator functions."""
        self.assertIs(auxetic_library, resolve_lattice_evaluator("auxetic"))
        self.assertIs(lattice_library, resolve_lattice_evaluator("lattice"))
        self.assertIs(tpms_library, resolve_lattice_evaluator("tpms"))

    def test_unknown_family_falls_back_to_tpms(self) -> None:
        """Unknown families must keep the old TPMS fallback."""
        self.assertIs(tpms_library, resolve_lattice_evaluator("unknown"))

    def test_model_service_does_not_own_lattice_selection(self) -> None:
        """Model service must not reintroduce inline family branching."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("resolve_lattice_evaluator(str(lattice_family))", source)
        self.assertNotIn('if lattice_family == "auxetic"', source)
        self.assertNotIn("from core.libraries import auxetic_library", source)


if __name__ == "__main__":
    unittest.main()

