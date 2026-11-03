from __future__ import annotations

import unittest

from services.generation_progress_parser import generation_stage_percent


class GenerationProgressStagesTest(unittest.TestCase):
    """Regression checks for expensive streamed sub-stage visibility."""

    def test_threshold_reduction_and_thickness_have_distinct_progress(self) -> None:
        """Post-threshold work must not remain labelled as the final brick."""
        threshold = generation_stage_percent("stream threshold brick 7/7")
        reduction = generation_stage_percent("stream threshold reduction")
        thickness = generation_stage_percent("stream thickness estimate")
        mesh = generation_stage_percent("stream mesh brick 1/7")

        self.assertLess(threshold, reduction)
        self.assertLess(reduction, thickness)
        self.assertLess(thickness, mesh)


if __name__ == "__main__":
    unittest.main()
