from __future__ import annotations

from pathlib import Path
import subprocess
import unittest

from core.analysis import MeshStats
import numpy as np

from services.generated_model_npz import save_generated_model_npz
from services.model_entities import GeneratedModel
from services import region_project_interphase_runner


class RegionProjectInterphaseRunnerTests(unittest.TestCase):
    """Regression tests for the isolated interphase worker runner."""

    def setUp(self) -> None:
        self._original_run_command = region_project_interphase_runner._run_command

    def tearDown(self) -> None:
        region_project_interphase_runner._run_command = self._original_run_command

    def test_runner_loads_worker_output(self) -> None:
        """Runner must load the NPZ written by the worker process."""
        region_project_interphase_runner._run_command = _successful_worker

        model = region_project_interphase_runner.run_structured_interphase_worker("Normal", {}, 8, 100)

        self.assertIsNotNone(model)
        self.assertEqual("Interphase", model.title)

    def test_runner_returns_none_when_worker_fails(self) -> None:
        """Runner must not fabricate a model when the worker fails."""
        region_project_interphase_runner._run_command = _failed_worker

        with self.assertLogs(region_project_interphase_runner._log, level="WARNING"):
            model = region_project_interphase_runner.run_structured_interphase_worker("Normal", {}, 8, 100)

        self.assertIsNone(model)

    def test_generation_delegates_worker_process_boundary(self) -> None:
        """Region generation must not reintroduce subprocess worker code."""
        source = Path("services/region_project_generation.py").read_text(encoding="utf-8")
        builder_source = Path("services/region_project_interphase_builder.py").read_text(encoding="utf-8")
        self.assertIn("generate_contact_interphases(", source)
        self.assertIn("run_structured_interphase_worker(", builder_source)
        self.assertNotIn("subprocess.run", source)
        self.assertNotIn("TemporaryDirectory", source)
        self.assertNotIn("--interphase-worker", source)


def _successful_worker(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    save_generated_model_npz(_model(), Path(command[-1]))
    return subprocess.CompletedProcess(command, 0, "", "")


def _failed_worker(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(command, 1, "", "boom")


def _model() -> GeneratedModel:
    return GeneratedModel(
        vertices=np.zeros((1, 3), dtype=np.float32),
        faces=np.zeros((1, 3), dtype=np.int32),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="Interphase",
        description="runner",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


if __name__ == "__main__":
    unittest.main()
