"""Reactive parameter coupling for the Wall Layers mode.

Couples three parameters through a single physical relationship (``C1``):

    density (%)  ⇄  layer_thickness (mm)  ⇄  unit_cell_size (mm)

For a periodic TPMS/lattice field the relative density depends only on the
implicit threshold relative to the field amplitude, so it is *independent* of the
unit cell size.  The physical wall thickness, in contrast, scales linearly with
the cell size (the field period equals one cell).  Therefore a single small
calibration per ``(family, name)`` is enough: it maps ``density% → thickness``
at a reference cell size of 1 mm, and every runtime query is closed-form.

The :func:`solve` routine applies per-parameter *locks*: a locked parameter is
never changed, the freshly edited parameter is authoritative, and one unlocked
dependent parameter is recomputed to keep ``C1`` (and the geometric bound
``C2``) consistent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any
from contextvars import ContextVar
from services.task_cancellation import TaskCancelledError

import numpy as np
from scipy.ndimage import distance_transform_edt

from services.model_lattice_evaluator import resolve_lattice_evaluator
from services.model_service_constants import (
    WALL_CALIB_CELLS,
    WALL_CALIB_SAMPLES_PER_CELL,
    WALL_LAYERS_EFFECTIVE_THICKNESS_PERCENTILE,
)

# Coupled parameter keys used by :func:`solve`.
DENSITY = "density"
THICKNESS = "thickness"
CELL = "cell"
COUNT = "count"

_CALIBRATION_CANCELLED = ContextVar("calibration_cancelled", default=None)


def run_calibration_task(task, cancelled):
    """Supply per-worker cancellation checkpoints without changing cache keys."""
    token = _CALIBRATION_CANCELLED.set(cancelled)
    try:
        _check_calibration_cancelled()
        return task()
    finally:
        _CALIBRATION_CANCELLED.reset(token)


def _check_calibration_cancelled():
    cancelled = _CALIBRATION_CANCELLED.get()
    if cancelled is not None and cancelled():
        raise TaskCancelledError()


_MIN_DENSITY = 1.0
_MAX_DENSITY = 99.0
_DENSITY_SAMPLES = 33


@dataclass(frozen=True)
class FamilyCalibration:
    """Monotonic ``density% → thickness_per_cell`` table for a structure."""

    densities: np.ndarray
    thickness_per_cell: np.ndarray

    def density_to_thickness(self, density: float, cell: float) -> float:
        """Physical layer thickness (mm) for *density* at *cell* size (mm)."""
        d = float(np.clip(density, _MIN_DENSITY, _MAX_DENSITY))
        per_cell = float(np.interp(d, self.densities, self.thickness_per_cell))
        return per_cell * max(float(cell), 0.0)

    def thickness_to_density(self, thickness: float, cell: float) -> float:
        """Relative density (%) for *thickness* (mm) at *cell* size (mm)."""
        cell = max(float(cell), 1e-9)
        per_cell = max(float(thickness), 0.0) / cell
        # thickness_per_cell is increasing in density → valid interp x-axis.
        return float(np.interp(per_cell, self.thickness_per_cell, self.densities))

    def cell_for_density_thickness(self, density: float, thickness: float) -> float:
        """Cell size (mm) that yields *thickness* at the given *density*."""
        d = float(np.clip(density, _MIN_DENSITY, _MAX_DENSITY))
        per_cell = float(np.interp(d, self.densities, self.thickness_per_cell))
        if per_cell <= 1e-12:
            return 0.0
        return max(float(thickness), 0.0) / per_cell


@dataclass
class SolveResult:
    """Outcome of :func:`solve`."""

    changes: dict[str, float] = field(default_factory=dict)
    conflict: bool = False


@lru_cache(maxsize=64)
def build_calibration(family: str, name: str) -> FamilyCalibration:
    """Build (and cache) the density→thickness table for one structure.

    The calibration is evaluated on a small periodic phase-space grid spanning
    :data:`WALL_CALIB_CELLS` unit cells.  At a reference cell size of 1 mm the
    real-space coordinate of a phase ``p`` is ``p / (2π)``.
    """
    _check_calibration_cancelled()
    evaluator = resolve_lattice_evaluator(family)
    n = int(WALL_CALIB_CELLS * WALL_CALIB_SAMPLES_PER_CELL)
    phase = np.linspace(0.0, 2.0 * np.pi * WALL_CALIB_CELLS, n, endpoint=False, dtype=np.float32)
    real_axis = (phase / (2.0 * np.pi)).astype(np.float32)  # mm at cell = 1
    xg, yg, zg = np.meshgrid(phase, phase, phase, indexing="ij")
    abs_field = np.abs(np.asarray(evaluator(name, xg, yg, zg), dtype=np.float32))

    # Measure the ACTUAL wall thickness of the generated TPMS at each density,
    # not the linear gradient estimate (which diverges above ~50 % and produced
    # thicknesses larger than the unit cell).  The threshold for a density is the
    # density-th percentile of |field|; the solid sheet at that threshold is
    # ``|field| <= threshold`` and its physical thickness comes from the EDT of
    # that solid — bounded by the geometry, so it can never exceed the cell.
    densities = np.linspace(_MIN_DENSITY, _MAX_DENSITY, _DENSITY_SAMPLES, dtype=np.float64)
    abs_sorted = np.sort(abs_field.ravel())
    size = abs_sorted.size
    indices = np.clip(np.ceil(densities / 100.0 * size).astype(int) - 1, 0, size - 1)
    thresholds = abs_sorted[indices].astype(np.float64)
    spacing = float(real_axis[1] - real_axis[0]) if real_axis.size > 1 else 1.0
    sampling = (spacing, spacing, spacing)
    per_cell = np.array(
        [_solid_effective_thickness(abs_field <= thr, sampling) for thr in thresholds],
        dtype=np.float64,
    )
    per_cell = _monotonic(per_cell)
    return FamilyCalibration(densities=densities, thickness_per_cell=per_cell)


def _solid_effective_thickness(solid_mask: np.ndarray, sampling: tuple[float, float, float]) -> float:
    """Physical sheet thickness (mm at cell = 1) from the EDT of the solid."""
    _check_calibration_cancelled()
    if not np.any(solid_mask):
        return 0.0
    inside = distance_transform_edt(solid_mask, sampling=sampling)
    distances = inside[solid_mask]
    half = float(np.percentile(distances, WALL_LAYERS_EFFECTIVE_THICKNESS_PERCENTILE))
    return max(2.0 * half, 0.0)


def _monotonic(values: np.ndarray) -> np.ndarray:
    """Force a non-decreasing table so it stays invertible via ``np.interp``."""
    return np.maximum.accumulate(np.nan_to_num(values, nan=0.0)).astype(np.float64)


def solve(
    calibration: FamilyCalibration,
    values: dict[str, float],
    locks: dict[str, bool],
    edited_key: str,
    available_span: float | None = None,
) -> SolveResult:
    """Recompute unlocked dependents after *edited_key* changed.

    ``values`` holds the current ``density``/``thickness``/``cell``/``count``.
    ``locks`` maps the same keys to ``True`` when locked.  The edited key is
    authoritative and never changed.  Returns only the keys that change; sets
    ``conflict`` when no unlocked dependent is available to absorb the edit.
    """
    def locked(key: str) -> bool:
        return bool(locks.get(key, False))

    result = SolveResult()
    if edited_key in (DENSITY, THICKNESS, CELL):
        _solve_c1(calibration, values, locked, edited_key, result)
        if result.conflict:
            return result
    _apply_c2(values, locked, edited_key, available_span, result)
    return result


def _solve_c1(
    calibration: FamilyCalibration,
    values: dict[str, float],
    locked: Any,
    edited_key: str,
    result: SolveResult,
) -> None:
    density = float(values.get(DENSITY, 0.0))
    thickness = float(values.get(THICKNESS, 0.0))
    cell = float(values.get(CELL, 0.0))

    if edited_key == DENSITY:
        if not locked(THICKNESS):
            result.changes[THICKNESS] = calibration.density_to_thickness(density, cell)
        elif not locked(CELL):
            result.changes[CELL] = calibration.cell_for_density_thickness(density, thickness)
        else:
            result.conflict = True
    elif edited_key == THICKNESS:
        if not locked(DENSITY):
            result.changes[DENSITY] = calibration.thickness_to_density(thickness, cell)
        elif not locked(CELL):
            result.changes[CELL] = calibration.cell_for_density_thickness(density, thickness)
        else:
            result.conflict = True
    elif edited_key == CELL:
        if not locked(THICKNESS):
            result.changes[THICKNESS] = calibration.density_to_thickness(density, cell)
        elif not locked(DENSITY):
            result.changes[DENSITY] = calibration.thickness_to_density(thickness, cell)
        else:
            result.conflict = True


def _apply_c2(
    values: dict[str, float],
    locked: Any,
    edited_key: str,
    available_span: float | None,
    result: SolveResult,
) -> None:
    """Keep ``(2N-1)·thickness`` within the available radial span."""
    if available_span is None or available_span <= 0.0:
        return
    thickness = float(result.changes.get(THICKNESS, values.get(THICKNESS, 0.0)))
    count = int(round(float(result.changes.get(COUNT, values.get(COUNT, 1)))))
    count = max(count, 1)
    span = (2 * count - 1) * thickness
    if span <= available_span or thickness <= 0.0:
        return
    if edited_key != THICKNESS and not locked(THICKNESS):
        result.changes[THICKNESS] = available_span / (2 * count - 1)
    elif edited_key != COUNT and not locked(COUNT):
        fitted = int((available_span / thickness + 1.0) // 2)
        result.changes[COUNT] = float(max(fitted, 1))
    else:
        result.conflict = True
