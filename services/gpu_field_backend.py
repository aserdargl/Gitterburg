from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

_log = logging.getLogger(__name__)

from constants import GPU_ACCELERATION_MODULE_NAME, GPU_FIELD_BACKEND_CPU, GPU_FIELD_BACKEND_CUPY
from services.acceleration_settings import current_acceleration_settings


@dataclass(frozen=True)
class GpuFieldResult:
    """Optional GPU scalar field evaluation result."""

    field_values: np.ndarray | None
    backend: str = GPU_FIELD_BACKEND_CPU


def evaluate_lattice_field_on_gpu(
    name: str,
    evaluator: Callable[[str, Any, Any, Any], Any],
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> GpuFieldResult:
    """Evaluate a built-in scalar field with CuPy when it is enabled."""
    if not current_acceleration_settings().gpu_enabled:
        return GpuFieldResult(None)
    cupy = _cupy_module()
    if cupy is None:
        return GpuFieldResult(None)
    return _evaluate_with_cupy(cupy, name, evaluator, x_grid, y_grid, z_grid)


def _cupy_module() -> Any | None:
    try:
        return __import__(GPU_ACCELERATION_MODULE_NAME)
    except Exception:
        return None


def _evaluate_with_cupy(
    cupy: Any,
    name: str,
    evaluator: Callable[[str, Any, Any, Any], Any],
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> GpuFieldResult:
    try:
        result = evaluator(name, cupy.asarray(x_grid), cupy.asarray(y_grid), cupy.asarray(z_grid))
        return GpuFieldResult(cupy.asnumpy(result).astype(np.float32, copy=False), GPU_FIELD_BACKEND_CUPY)
    except Exception as exc:
        _log.warning("GPU field evaluation failed, falling back to CPU: %s", exc)
        return GpuFieldResult(None)
