from __future__ import annotations

import types
import unittest
from unittest.mock import patch

import numpy as np

from constants import GPU_FIELD_BACKEND_CPU, GPU_FIELD_BACKEND_CUPY
from services.acceleration_settings import (
    current_acceleration_settings,
    set_gpu_acceleration_enabled,
)
from services.gpu_field_backend import evaluate_lattice_field_on_gpu
from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field


class GpuAccelerationFieldTests(unittest.TestCase):
    """Regression tests for optional CuPy scalar-field acceleration."""

    def tearDown(self) -> None:
        """Reset optional GPU acceleration after each test."""
        set_gpu_acceleration_enabled(False)

    def test_unavailable_cupy_keeps_gpu_disabled(self) -> None:
        """GPU acceleration must not stay enabled when CuPy is unavailable."""
        with patch("services.acceleration_settings.importlib.util.find_spec", return_value=None):
            set_gpu_acceleration_enabled(True)

        self.assertFalse(current_acceleration_settings().gpu_enabled)

    def test_gpu_backend_falls_back_to_cpu_when_disabled(self) -> None:
        """Disabled GPU acceleration must leave field evaluation on CPU."""
        result = evaluate_lattice_field_on_gpu("Gyroid", _cpu_eval, _array(), _array(), _array())

        self.assertIsNone(result.field_values)
        self.assertEqual(GPU_FIELD_BACKEND_CPU, result.backend)

    def test_enabled_gpu_backend_uses_cupy_result(self) -> None:
        """Enabled GPU acceleration should return a CuPy-tagged field result."""
        cupy = _fake_cupy()
        with patch("services.acceleration_settings.importlib.util.find_spec", return_value=object()):
            with patch("services.acceleration_settings._cupy_device_count", return_value=1):
                set_gpu_acceleration_enabled(True)
        with patch("services.gpu_field_backend._cupy_module", return_value=cupy):
            result = evaluate_lattice_field_on_gpu("Gyroid", _cpu_eval, _array(), _array(), _array())

        np.testing.assert_allclose(result.field_values, np.array([3.0, 3.0], dtype=np.float32))
        self.assertEqual(GPU_FIELD_BACKEND_CUPY, result.backend)

    def test_model_field_evaluator_records_cupy_backend(self) -> None:
        """Model field evaluation must expose the backend used for profiling."""
        cupy = _fake_cupy()
        input_data = _input()
        with patch("services.acceleration_settings.importlib.util.find_spec", return_value=object()):
            with patch("services.acceleration_settings._cupy_device_count", return_value=1):
                set_gpu_acceleration_enabled(True)
        with patch("services.gpu_field_backend._cupy_module", return_value=cupy):
            result = evaluate_model_field(input_data)

        self.assertEqual(GPU_FIELD_BACKEND_CUPY, result.backend)


def _array() -> np.ndarray:
    return np.array([1.0, 1.0], dtype=np.float32)


def _cpu_eval(_name: str, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    return x + y + z


def _fake_cupy() -> object:
    runtime = types.SimpleNamespace(getDeviceCount=lambda: 1)
    cuda = types.SimpleNamespace(runtime=runtime)
    return types.SimpleNamespace(asarray=np.asarray, asnumpy=np.asarray, cuda=cuda)


def _input() -> FieldEvaluationInput:
    array = _array()
    return FieldEvaluationInput(
        mode="Normal",
        values={"tpms": "Gyroid"},
        lattice_family="tpms",
        lattice_eval=_cpu_eval,
        eval_x_grid=array,
        eval_y_grid=array,
        eval_z_grid=array,
        eval_real_x=array,
        eval_real_y=array,
        eval_real_z=array,
        real_x=array,
        real_y=array,
        real_z=array,
        lengths=[1.0, 1.0, 1.0],
        mask=np.array([True, True]),
    )


if __name__ == "__main__":
    unittest.main()
