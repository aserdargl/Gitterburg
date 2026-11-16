"""Runtime source model used as the first input of a Hybrid conversion."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ExistingHybridSource:
    """Preserve a generated predecessor for an explicit New Way feature."""

    name: str
    raw_field: np.ndarray
    threshold_field: np.ndarray
    signed_field: np.ndarray
    grid_shape: tuple[int, int, int]
    base_values: dict[str, Any]
    fingerprint: str
    density_percent: float

    @classmethod
    def from_model(
        cls, model: object, base_values: dict[str, Any], fingerprint: str
    ) -> "ExistingHybridSource":
        """Build and validate a conversion source from a generated model."""
        raw_store=getattr(model,"raw_field_store",None)
        signed_store=getattr(model,"solid_field_store",None)
        threshold_store=getattr(model,"threshold_field_store",None)
        raw = _field_array(raw_store if raw_store is not None else getattr(model, "field_view_field", None), "implicit field")
        signed = _field_array(signed_store if signed_store is not None else getattr(model, "solid_signed_field", None), "signed field")
        threshold = _threshold_array(threshold_store if threshold_store is not None else getattr(model, "thickness_field", None),
                                     raw.shape,lazy=raw_store is not None)
        _require_matching_shapes(raw, threshold, signed)
        density = _density_percent(model, signed)
        return cls(
            str(getattr(model, "title", "Existing Structure")), raw, threshold,
            signed, _shape3(raw.shape), _predecessor_values(base_values), fingerprint,
            density,
        )

    def apply_geometry_to(self, values: dict[str, Any]) -> dict[str, Any]:
        """Return Hybrid values using the source geometry and boundary settings."""
        result = dict(values)
        result.update(self.base_values)
        return result

    def apply_gradient_to(self, values: dict[str, Any]) -> dict[str, Any]:
        """Return Gradient values based on the predecessor architecture."""
        result = dict(values)
        result.update(self.base_values)
        return result


def _field_array(value: object, label: str) -> np.ndarray:
    from services.disk_scalar_field import DiskScalarField

    if isinstance(value,DiskScalarField):
        return value
    if value is None or np.isscalar(value):
        raise ValueError(f"The generated model has no reusable {label}.")
    return np.asarray(value, dtype=np.float32)


def _threshold_array(value: object, shape: tuple[int, ...],*,lazy=False) -> np.ndarray:
    from services.disk_scalar_field import DiskScalarField,ConstantScalarField

    if isinstance(value,DiskScalarField):
        return value
    if value is None:
        raise ValueError("The generated model has no reusable threshold field.")
    if np.isscalar(value):
        if lazy:
            return ConstantScalarField(value,shape)
        return np.full(shape, float(value), dtype=np.float32)
    return np.asarray(value, dtype=np.float32)


def _require_matching_shapes(*fields: np.ndarray) -> None:
    if len({field.shape for field in fields}) != 1:
        raise ValueError("The generated model fields do not share one grid.")


def _density_percent(model: object, signed: np.ndarray) -> float:
    value = getattr(getattr(model, "stats", None), "relative_density", None)
    if value is not None:
        return float(value) * 100.0
    return float(np.count_nonzero(signed < 0.0) / max(signed.size, 1)) * 100.0


def _shape3(shape: tuple[int, ...]) -> tuple[int, int, int]:
    if len(shape) != 3:
        raise ValueError("Hybrid conversion requires a three-dimensional field.")
    return int(shape[0]), int(shape[1]), int(shape[2])


def _predecessor_values(values: dict[str, Any]) -> dict[str, Any]:
    return dict(values)
