"""Sample in-memory scalar volumes at fractional grid indices."""

from __future__ import annotations

import numpy as np

from core.rust_backend import RustGridBackend


_RUST_SAMPLER = RustGridBackend()


def sample_volume(
    field: np.ndarray,
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
    *,
    mode: str = "nearest",
    cval: float = 0.0,
) -> np.ndarray:
    """Return float32 samples using linear interpolation and the given boundary."""
    native = _RUST_SAMPLER.sample_scalar_volume(field, coordinates, mode, cval)
    if native is not None:
        return native

    from scipy.ndimage import map_coordinates

    if any(axis.shape != coordinates[0].shape for axis in coordinates[1:]):
        coordinates = tuple(np.broadcast_arrays(*coordinates))
    return map_coordinates(field, coordinates, order=1, mode=mode, cval=cval).astype(np.float32, copy=False)
