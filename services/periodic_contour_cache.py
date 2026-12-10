"""Reuse structured-grid contour connectivity across matching periodic blocks."""

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

import numpy as np

from core.precise_surface_contour import precise_contour_mesh
from services.periodic_display_policy import DISABLED_KEYS
from services.streamed_generation_settings import streamed_generation_requested


_CACHE_BYTES = 32 * 1024**2
_SEEN_BYTES = 2 * 1024**2


def cell_aligned_grid(lengths, cell_sizes, point_counts) -> bool:
    """Check the actual grid, including any resolution adjustment by the planner."""
    for length, cell, points in zip(lengths, cell_sizes, point_counts, strict=True):
        if not np.isfinite(cell) or not np.isfinite(length) or cell <= 0.:
            return False
        periods = length / cell
        count = round(periods)
        if count < 1 or abs(periods - count) > 1e-8 or (points - 1) % count:
            return False
    return True


def build_periodic_contour_cache(mode, values, lengths, cell_sizes, point_counts, *, preview):
    """Use production templates for uniform, aligned surface-mesh requests."""
    if (preview or not streamed_generation_requested(values) or mode not in {"Normal", "TPMS", "Lattice"}
            or values.get("lattice_family", "tpms") not in {"tpms", "lattice"}
            or values.get("boundary") != "Cuboid" or values.get("imported_geometry") is not None
            or values.get("conical_supports")
            or any(values.get(key) for key in DISABLED_KEYS)):
        return None
    if cell_aligned_grid(lengths, cell_sizes, point_counts):
        return PeriodicContourCache()
    return None


@dataclass(frozen=True)
class _ContourTemplate:
    lower: np.ndarray
    lower_flat: np.ndarray
    upper_flat: np.ndarray
    varying: tuple[np.ndarray, ...]
    faces: np.ndarray

    @property
    def nbytes(self):
        return (self.lower.nbytes + self.lower_flat.nbytes + self.upper_flat.nbytes + self.faces.nbytes
                + sum(rows.nbytes for rows in self.varying))

    def vertices(self, field, axes):
        # Use this block's actual scalar values and coordinates. The cached
        # connectivity and grid edge indices carry no interpolated geometry.
        samples = field.ravel(order="F")
        low_value = samples[self.lower_flat].astype(np.float64)
        high_value = samples[self.upper_flat].astype(np.float64)
        fraction = -low_value / (high_value - low_value)
        result = np.column_stack([axis[index] for axis, index in zip(axes, self.lower.T)])
        for axis, rows in enumerate(self.varying):
            start = result[rows, axis]
            end = axes[axis][self.lower[rows, axis] + 1]
            crossing = start + fraction[rows] * (end - start)
            # A rounded endpoint can alter vertex identity or mesh cleanup.
            if np.any((crossing <= start) | (crossing >= end)):
                return None
            result[rows, axis] = crossing
        return result


def _template(vertices, faces, field, axes):
    if not len(vertices) or vertices.dtype != np.float64:
        return None
    upper = np.column_stack([np.searchsorted(axis, coordinate) for axis, coordinate in zip(axes, vertices.T)])
    if np.any(upper >= np.asarray(field.shape)):
        return None
    fixed = np.column_stack([axis[index] == coordinate for axis, index, coordinate in zip(axes, upper.T, vertices.T)])
    if not np.all(fixed.sum(axis=1) == 2):
        return None
    lower = upper - ~fixed
    if np.any(lower < 0):
        return None
    if not np.all(np.signbit(field[tuple(lower.T)]) != np.signbit(field[tuple(upper.T)])):
        return None
    candidate = _ContourTemplate(
        lower.astype(np.int32), np.ravel_multi_index(tuple(lower.T), field.shape, order="F"),
        np.ravel_multi_index(tuple(upper.T), field.shape, order="F"),
        tuple(np.flatnonzero(changes) for changes in (~fixed).T), faces.copy(),
    )
    rebuilt = candidate.vertices(field, axes)
    if rebuilt is None or not np.array_equal(rebuilt.view(np.uint64), vertices.view(np.uint64)):
        return None
    return candidate


class PeriodicContourCache:
    """A bounded, request-local cache shared by the generation workers."""

    def __init__(self):
        self._templates = OrderedDict()
        self._seen = OrderedDict()
        self._seen_bytes = 0
        self._bytes = 0
        self._lock = Lock()
        self.hits = 0

    def extract(self, field, image_factory, origin, spacing, padding):
        # VTK's structured contour uses the sign pattern to select faces.
        # Values exactly on the isosurface have special vertex-joining rules.
        if not np.isfinite(field).all() or np.any(field == 0.):
            return precise_contour_mesh(image_factory())
        signs = np.packbits(np.signbit(field).ravel(order="F")).tobytes()
        key = (field.shape, padding, signs)
        with self._lock:
            template = self._templates.get(key)
            seen = key in self._seen
            if template is not None:
                self._templates.move_to_end(key)
            elif seen:
                self._seen.move_to_end(key)
            elif len(signs) <= _SEEN_BYTES:
                while self._seen_bytes + len(signs) > _SEEN_BYTES:
                    oldest, _ = self._seen.popitem(last=False)
                    self._seen_bytes -= len(oldest[2])
                self._seen[key] = None
                self._seen_bytes += len(signs)
        # Compile a template only after the pattern has actually repeated.
        if template is None and not seen:
            return precise_contour_mesh(image_factory())
        axes = tuple(start + np.arange(size, dtype=np.float64) * delta
                     for start, size, delta in zip(origin, field.shape, spacing, strict=True))
        if template is not None:
            vertices = template.vertices(field, axes)
            if vertices is not None:
                with self._lock:
                    self.hits += 1
                return vertices, template.faces.copy()
            return precise_contour_mesh(image_factory())

        vertices, faces = precise_contour_mesh(image_factory())
        template = _template(vertices, faces, field, axes)
        if template is not None:
            size = template.nbytes + len(signs)
            with self._lock:
                if key not in self._templates and size <= _CACHE_BYTES:
                    while self._bytes + size > _CACHE_BYTES:
                        old_key, old_template = self._templates.popitem(last=False)
                        self._bytes -= old_template.nbytes + len(old_key[2])
                    self._templates[key] = template
                    self._bytes += size
        return vertices, faces
