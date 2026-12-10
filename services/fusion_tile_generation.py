"""Finish a bounded Fusion surface with native clipping and cleanup."""

import numpy as np

from services.cad_region_mapping import normalized_preserved_shell_thickness
from services.model_service_constants import CORE_LAYER_COORDINATES_ENABLED_KEY, CORE_LAYER_ENABLED_KEY
from services.node_sphere_field import node_spheres_enabled
from services.periodic_display_policy import DISABLED_KEYS
from services.tpms_morphology import TPMS_PRESERVED_SHELL_KEY

_MESH_MODIFIERS = DISABLED_KEYS - {CORE_LAYER_ENABLED_KEY, CORE_LAYER_COORDINATES_ENABLED_KEY}


def extract_native_fusion_tile(tiled, data):
    if (data.signed_field_override is None or data.boundary_field.dtype != np.float32
            or any(data.values.get(key) for key in _MESH_MODIFIERS)
            or node_spheres_enabled(data.values)
            or normalized_preserved_shell_thickness(data.values.get(TPMS_PRESERVED_SHELL_KEY))):
        return None

    def contour(signed):
        return tiled(signed, data.real_x, data.real_y, data.real_z, raw_contour=True)

    return tiled.fusion_tile_generator(
        np.asarray(data.signed_field_override, dtype=np.float32), data.boundary_field, contour,
    )
