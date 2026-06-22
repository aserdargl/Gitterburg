from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from services import region_project_interphase_worker
from services.result import Result


@dataclass
class _FakeStats:
    relative_density: float = 0.5
    porosity: float = 0.5
    solid_volume: float = 1.0
    surface_area: float = 2.0


@dataclass
class _FakeModel:
    visualization_field: np.ndarray | float = 0.0
    visualization_label: str = "Scalar"
    title: str = "Title"
    description: str = "Desc"
    profile: dict[str, float] | None = None
    grid_min: tuple[float, float, float] = (0.0, 0.0, 0.0)
    grid_max: tuple[float, float, float] = (1.0, 1.0, 1.0)
    grid_shape: tuple[int, int, int] = (2, 2, 2)
    thickness_field: float = 1.0
    vertices: np.ndarray = field(default_factory=lambda: np.zeros((1, 3), dtype=np.float32))
    faces: np.ndarray = field(default_factory=lambda: np.zeros((1, 3), dtype=np.int32))
    stats: _FakeStats = field(default_factory=_FakeStats)


class RegionProjectInterphaseWorkerTest(unittest.TestCase):
    """Result-aware regression tests for interphase worker."""

    def setUp(self) -> None:
        self._orig_generate_model_result = region_project_interphase_worker.generate_model_result

    def tearDown(self) -> None:
        region_project_interphase_worker.generate_model_result = self._orig_generate_model_result

    def _write_payload(self, path: Path) -> None:
        payload = {
            "mode": "TPMS",
            "values": {"tpms": "Gyroid", "length": 1, "width": 1, "height": 1, "mesh": 8, "cell": 1, "density": 30},
            "mesh": 8,
            "point_budget": 450000,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def test_main_returns_zero_with_result_ok(self) -> None:
        region_project_interphase_worker.generate_model_result = lambda *_args, **_kwargs: Result.ok(_FakeModel())
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "payload.json"
            output_path = Path(temp_dir) / "model.npz"
            self._write_payload(input_path)
            self.assertEqual(0, region_project_interphase_worker.main(["prog", str(input_path), str(output_path)]))

    def test_main_raises_on_result_fail(self) -> None:
        region_project_interphase_worker.generate_model_result = lambda *_args, **_kwargs: Result.fail("boom")
        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / "payload.json"
            output_path = Path(temp_dir) / "model.npz"
            self._write_payload(input_path)
            with self.assertRaises(RuntimeError):
                region_project_interphase_worker.main(["prog", str(input_path), str(output_path)])


if __name__ == "__main__":
    unittest.main()
