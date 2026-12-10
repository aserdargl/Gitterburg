"""Inputs for native production of a standard partitioned TPMS surface."""

import numpy as np

from core.libraries import _tpms_lookup_name
from core.rust_backend import RustGridBackend
from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.gradient_spatial_profile import spatial_profile_enabled
from services.multiple_design_constants import MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY
from services.node_sphere_field import node_spheres_enabled
from services.periodic_display_policy import DISABLED_KEYS
from services.phase_origin import shifted_phase_coordinates
from services.streamed_generation_settings import streamed_generation_requested
from services.tpms_morphology import (
    TPMS_PRESERVED_SHELL_KEY,
    TPMS_SHEET,
    TPMS_SOLID,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)

_DENSITY_GRADIENT_AXES = frozenset({"grad_x", "grad_y", "grad_z"})
_RUST_CONTOUR_BACKEND = RustGridBackend()


def uses_standard_tpms_contour(mode, values):
    """Select the standard solid TPMS contour path only in Chunked Mode."""
    return (mode in ("Normal", "TPMS") and values.get("lattice_family", "tpms") == "tpms"
            and streamed_generation_requested(values) and _native_tpms_tile_eligible(values, varying=False))


def standard_tpms_contour(mode, values):
    return _RUST_CONTOUR_BACKEND.tpms_contour() if uses_standard_tpms_contour(mode, values) else None


def _native_tpms_tile_eligible(values, varying):
    disabled = DISABLED_KEYS - _DENSITY_GRADIENT_AXES if varying else DISABLED_KEYS
    if varying and (values.get("gradient_mode", "density") != "density"
                    or values.get("gradient_coord_system", "cartesian") != "cartesian"
                    or spatial_profile_enabled(values)):
        return False
    return (
        normalized_tpms_morphology(values) in (TPMS_SHEET, TPMS_SOLID)
        and not any(values.get(key) for key in disabled)
        and not values.get(MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY)
        and not normalized_preserved_shell_thickness(values.get(TPMS_PRESERVED_SHELL_KEY))
        and not node_spheres_enabled(values)
    )


def _phase_axes(values, coordinates):
    x, y, z = shifted_phase_coordinates(values, coordinates)
    return tuple(np.ascontiguousarray(axis, dtype=np.float32)
                 for axis in (x[:, 0, 0], y[0, :, 0], z[0, 0, :]))


def extract_native_tpms_tile(tiled, data):
    native = getattr(tiled, "tpms_tile_generator", None)
    if native is None or data.signed_field_override is not None or data.lattice_phase_coordinates is None:
        return None
    threshold = data.thickness_field
    varying = isinstance(threshold, np.ndarray)
    if not _native_tpms_tile_eligible(data.values, varying):
        return None
    if varying:
        if threshold.dtype != np.float32 or threshold.shape != data.boundary_field.shape:
            return None
        threshold = np.ascontiguousarray(threshold)
    elif np.isscalar(threshold):
        threshold = float(threshold)
    else:
        return None

    def contour(signed):
        return tiled(signed, data.real_x, data.real_y, data.real_z, raw_contour=True)

    morphology = normalized_tpms_morphology(data.values)
    kind = morphology if morphology == TPMS_SHEET else normalized_tpms_solid_phase(data.values)
    return native(_tpms_lookup_name(data.values["tpms"]), _phase_axes(data.values, data.lattice_phase_coordinates),
                  np.ascontiguousarray(data.boundary_field, dtype=np.float32),
                  threshold, kind, contour)
