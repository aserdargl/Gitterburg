from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from services.model_service_constants import (
    FDM_ENABLED_KEY,
    FDM_LAYER_THICKNESS_ENABLED_KEY,
    FDM_LAYER_THICKNESS_KEY,
)


@dataclass(frozen=True)
class FdmLayerStairStepResult:
    """Geometry and metrics produced by FDM layer stair-stepping."""

    vertices: np.ndarray
    metrics: dict[str, float | int | bool]


def fdm_layer_quantization_enabled(values: dict[str, Any]) -> bool:
    """Return whether FDM layer-thickness geometry quantization should run."""
    return bool(values.get(FDM_ENABLED_KEY) and values.get(FDM_LAYER_THICKNESS_ENABLED_KEY))


def fdm_layer_thickness(values: dict[str, Any]) -> float:
    """Return the requested FDM layer thickness in millimeters."""
    return float(values.get(FDM_LAYER_THICKNESS_KEY, 0.0) or 0.0)


def quantize_vertices_to_fdm_layers(vertices: np.ndarray, values: dict[str, Any]) -> np.ndarray:
    """Snap vertex Z coordinates to FDM layer-thickness steps."""
    return apply_fdm_layer_stair_steps(vertices, values).vertices


def apply_fdm_layer_stair_steps(vertices: np.ndarray, values: dict[str, Any]) -> FdmLayerStairStepResult:
    """Apply model-origin FDM layer stair-stepping and return layer metrics."""
    if not fdm_layer_quantization_enabled(values):
        return FdmLayerStairStepResult(vertices, _disabled_metrics(vertices))
    thickness = fdm_layer_thickness(values)
    if thickness <= 0.0 or vertices.size == 0:
        return FdmLayerStairStepResult(vertices, _disabled_metrics(vertices))
    snapped = np.asarray(vertices, dtype=np.float32).copy()
    z_min = float(np.min(snapped[:, 2]))
    snapped[:, 2] = _quantized_z(snapped[:, 2], thickness, z_min)
    return FdmLayerStairStepResult(snapped, _layer_metrics(vertices, snapped, thickness, z_min))


def _disabled_metrics(vertices: np.ndarray) -> dict[str, float | int | bool]:
    if vertices.size == 0:
        return {"enabled": False, "layer_count": 0}
    return {"enabled": False, "layer_count": 0, "z_min": float(np.min(vertices[:, 2])), "z_max": float(np.max(vertices[:, 2]))}


def _layer_metrics(vertices: np.ndarray, snapped: np.ndarray, thickness: float, z_min: float) -> dict[str, float | int | bool]:
    z_max = float(np.max(vertices[:, 2]))
    return {
        "enabled": True,
        "layer_thickness": float(thickness),
        "z_min": z_min,
        "z_max": z_max,
        "layer_count": int(np.floor(max(z_max - z_min, 0.0) / thickness)) + 1,
        "active_layers": int(np.unique(snapped[:, 2]).size),
        "max_z_shift": float(np.max(np.abs(snapped[:, 2] - vertices[:, 2]))),
    }


def _quantized_z(z_values: np.ndarray, thickness: float, z_min: float) -> np.ndarray:
    layer_index = np.floor(np.maximum(z_values - z_min, 0.0) / thickness)
    return (z_min + (layer_index * thickness)).astype(np.float32, copy=False)
