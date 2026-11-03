from __future__ import annotations

import unittest

from core.libraries import lattice_library, tpms_library
from services.model_lattice_evaluator import resolve_lattice_evaluator


class ModelLatticeEvaluatorTest(unittest.TestCase):
    """Regression tests for lattice evaluator resolution."""

    def test_resolves_known_lattice_families(self) -> None:
        """Known families must keep their existing evaluator functions."""
        self.assertIs(lattice_library, resolve_lattice_evaluator("lattice"))
        self.assertIs(tpms_library, resolve_lattice_evaluator("tpms"))

    def test_unknown_family_falls_back_to_tpms(self) -> None:
        """Unknown families must keep the old TPMS fallback."""
        self.assertIs(tpms_library, resolve_lattice_evaluator("unknown"))

    def test_model_service_does_not_own_lattice_selection(self) -> None:
        from source_pipeline_fixtures import model_stage_call

        model, call = model_stage_call("resolve_lattice_evaluator")
        self.assertEqual(("tpms",), call.args)


if __name__ == "__main__":
    unittest.main()

