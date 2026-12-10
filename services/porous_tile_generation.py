"""Apply the resolved Porous threshold and clean a precise mesh tile."""

import numpy as np

from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.node_sphere_field import node_spheres_enabled
from services.periodic_display_policy import DISABLED_KEYS
from services.tpms_morphology import (
    TPMS_PRESERVED_SHELL_KEY,
    TPMS_SOLID,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)


def extract_native_porous_tile(tiled, data):
    if (data.signed_field_override is not None or data.boundary_field.dtype != np.float32
            or not np.isscalar(data.thickness_field) or any(data.values.get(key) for key in DISABLED_KEYS)
            or node_spheres_enabled(data.values)
            or normalized_preserved_shell_thickness(data.values.get(TPMS_PRESERVED_SHELL_KEY))):
        return None

    def contour(signed):
        return tiled(signed, data.real_x, data.real_y, data.real_z, raw_contour=True)

    morphology = normalized_tpms_morphology(data.values)
    kind = normalized_tpms_solid_phase(data.values) if morphology == TPMS_SOLID else morphology
    return tiled.porous_tile_generator(
        np.asarray(data.field_values, dtype=np.float32), data.boundary_field, float(data.thickness_field), kind, contour,
    )
