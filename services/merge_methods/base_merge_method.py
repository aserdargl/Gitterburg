from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np

from core.rust_backend import RustGridBackend
from core.tiled_generation_context import active_fusion_tile_generator


_RUST_MERGE = RustGridBackend()


@dataclass(frozen=True)
class MergeMethodParameter:
    key: str
    label: str
    default: Any
    kind: str = "float"
    minimum: float | None = None
    maximum: float | None = None
    decimals: int = 3
    unit: str = ""
    options: tuple[str, ...] = ()
    tooltip: str = ""


@dataclass
class MergeFieldState:
    name: str
    family: str
    raw_field: np.ndarray
    threshold: np.ndarray
    signed_field: np.ndarray | None = None
    description_lines: list[str] = field(default_factory=list)
    signed_field_authoritative: bool = False

    def as_signed(self) -> np.ndarray:
        if self.signed_field is not None:
            return self.signed_field
        return np.abs(self.raw_field) - self.threshold


@dataclass(frozen=True)
class MergeContext:
    axis: str
    coord: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    lengths: tuple[float, float, float]
    boundary_position: float
    region_index: int
    total_regions: int
    penetration_shift: float = 0.0
    local_center: tuple[float, float, float] | None = None

    def normalized_position_fields(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        lx = max(self.lengths[0], 1e-9)
        ly = max(self.lengths[1], 1e-9)
        lz = max(self.lengths[2], 1e-9)
        return self.real_x / lx, self.real_y / ly, self.real_z / lz


def _as_float_array(value: np.ndarray | float, template: np.ndarray) -> np.ndarray:
    if isinstance(value, np.ndarray):
        return value.astype(np.float32, copy=False)
    return np.full(template.shape, float(value), dtype=np.float32)


def clamp01(values: np.ndarray) -> np.ndarray:
    return np.clip(values, 0.0, 1.0)


def smoothstep(values: np.ndarray) -> np.ndarray:
    values = clamp01(values)
    return values * values * (3.0 - 2.0 * values)


def smootherstep(values: np.ndarray) -> np.ndarray:
    values = clamp01(values)
    return values * values * values * (values * (values * 6.0 - 15.0) + 10.0)


def transition_coordinate(
    context: MergeContext,
    width: float,
    center_shift: float = 0.0,
) -> np.ndarray:
    return transition_weights(context, width, center_shift)


def transition_weights(
    context: MergeContext,
    width: float,
    center_shift: float = 0.0,
    *,
    profile: str = "linear",
    parameters: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> np.ndarray:
    half_width = max(float(width), 1e-5) * 0.5
    center = float(context.boundary_position) + float(center_shift) + float(getattr(context, "penetration_shift", 0.0))
    start = center - half_width
    return _transition_profile(context.coord, start, max(2.0 * half_width, 1e-5), profile, parameters)


def _transition_profile(
    coordinate: np.ndarray,
    start: float,
    width: float,
    profile: str,
    parameters: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> np.ndarray:
    native = _RUST_MERGE.merge_transition_weights(coordinate, start, width, profile, parameters)
    if native is not None:
        return native
    t = clamp01((coordinate - start) / width)
    if profile == "linear":
        return t
    if profile == "smoothstep":
        return smoothstep(t)
    if profile == "smootherstep":
        exponent = parameters[0]
        return smootherstep(t if exponent == 1.0 else np.power(t, exponent))
    if profile == "cosine":
        return 0.5 * (1.0 - np.cos(np.pi * t))
    if profile == "wendland":
        left = _wendland_c2(t)
        right = _wendland_c2(1.0 - t)
        return right / np.maximum(left + right, parameters[0])
    if profile == "periodic":
        frequency, phase, amplitude = parameters
        envelope = smoothstep(t)
        oscillation = np.sin((2.0 * np.pi * frequency * t) + np.float64(phase))
        return clamp01(envelope + amplitude * envelope * (1.0 - envelope) * oscillation)
    raise ValueError(f"Unknown transition profile: {profile}")


def _wendland_c2(radius: np.ndarray) -> np.ndarray:
    radius = clamp01(radius)
    support = np.maximum(1.0 - radius, 0.0)
    return np.power(support, 4) * ((4.0 * radius) + 1.0)


def gaussian_mask(
    context: MergeContext,
    center_x: float, center_y: float, center_z: float, sigma: float,
    anisotropy_x: float = 1.0,
    anisotropy_y: float = 1.0,
    anisotropy_z: float = 1.0,
) -> np.ndarray:
    lengths = tuple(max(length, 1e-9) for length in context.lengths)
    center = (float(center_x), float(center_y), float(center_z))
    anisotropy = (max(float(anisotropy_x), 1e-6), max(float(anisotropy_y), 1e-6), max(float(anisotropy_z), 1e-6))
    sigma_sq = max(float(sigma), 1e-6) ** 2
    native = _RUST_MERGE.merge_gaussian_mask(
        (context.real_x, context.real_y, context.real_z), lengths, center, anisotropy, sigma_sq,
    )
    if native is not None:
        return native
    nx, ny, nz = context.normalized_position_fields()
    dx = (nx - center[0]) / anisotropy[0]
    dy = (ny - center[1]) / anisotropy[1]
    dz = (nz - center[2]) / anisotropy[2]
    radius_sq = dx * dx + dy * dy + dz * dz
    return np.exp(-0.5 * radius_sq / sigma_sq).astype(np.float32, copy=False)


def interpolated_merge_state(
    left: MergeFieldState, right: MergeFieldState, weight: np.ndarray,
    left_threshold: np.ndarray | None = None, right_threshold: np.ndarray | None = None,
    left_signed: np.ndarray | None = None,
    right_signed: np.ndarray | None = None,
) -> MergeFieldState:
    """Return one field state interpolated without discarding signed morphology."""
    left_threshold = _as_float_array(left.threshold, left.raw_field) if left_threshold is None else left_threshold
    right_threshold = _as_float_array(right.threshold, right.raw_field) if right_threshold is None else right_threshold
    left_signed = left.as_signed() if left_signed is None else left_signed
    right_signed = right.as_signed() if right_signed is None else right_signed
    if active_fusion_tile_generator() is not None:
        fields = _RUST_MERGE.interpolate_fusion_fields(
            (left.raw_field, left_threshold, left_signed),
            (right.raw_field, right_threshold, right_signed),
            weight,
        )
        if fields is not None:
            return MergeFieldState(right.name, right.family, *fields)
    raw = _interpolate(left.raw_field, right.raw_field, weight)
    threshold = _interpolate(left_threshold, right_threshold, weight)
    signed = _interpolate(left_signed, right_signed, weight)
    return MergeFieldState(right.name, right.family, raw, threshold, signed)


def interpolated_threshold(
    left: MergeFieldState,
    right: MergeFieldState,
    weight: np.ndarray,
) -> np.ndarray:
    """Interpolate source thresholds for scalar visualization."""
    left_threshold = _as_float_array(left.threshold, left.raw_field)
    right_threshold = _as_float_array(right.threshold, right.raw_field)
    return _interpolate(left_threshold, right_threshold, weight)


def _interpolate(left: np.ndarray, right: np.ndarray, weight: np.ndarray) -> np.ndarray:
    merged = _RUST_MERGE.blend_merge_fields("linear", left, right, weight)
    if merged is not None:
        return merged
    return ((1.0 - weight) * left + weight * right).astype(np.float32, copy=False)


class BaseMergeMethod:
    key = "base"
    display_name = "Base Merge"
    short_description = ""
    equation_text = ""
    academic_note = ""
    domain = "Unspecified merge domain."
    exactness = "Unspecified numerical behavior."
    limitations: tuple[str, ...] = ()

    def parameter_definitions(self) -> list[MergeMethodParameter]:
        return []

    def default_parameters(self) -> dict[str, Any]:
        return {param.key: param.default for param in self.parameter_definitions()}

    def metadata_lines(self) -> list[str]:
        """Return shared metadata lines for UI and academic descriptions."""
        return [
            f"Domain: {self.domain}",
            f"Exactness: {self.exactness}",
            *[f"Limitation: {item}" for item in self.limitations],
        ]

    def apply(
        self,
        left: MergeFieldState,
        right: MergeFieldState,
        context: MergeContext,
        params: Mapping[str, Any],
    ) -> MergeFieldState:
        raise NotImplementedError

    def description_block(self, region_label: str, left_name: str, right_name: str, params: Mapping[str, Any]) -> str:
        parameter_summary = self._parameter_description_lines(params)
        metadata = "\n".join(self.metadata_lines())
        return (
            f"{region_label} ({left_name} ↔ {right_name})\n"
            f"{self.display_name}\n"
            f"{self.equation_text}\n"
            f"{metadata}\n"
            f"Academic note: {self.academic_note}"
            f"{parameter_summary}"
        )

    def _parameter_description_lines(self, params: Mapping[str, Any]) -> str:
        from services.merge_parameter_presentation import merge_parameter_definition_line

        definitions = self.parameter_definitions()
        if not definitions:
            return ""
        lines = ["", "Parameters:"]
        for definition in definitions:
            value = params.get(definition.key, definition.default)
            lines.append(merge_parameter_definition_line(definition, value))
        return "\n".join(lines)
