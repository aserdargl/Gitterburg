"""Material at the nominal bottom of a generated TPMS specimen."""

import numpy as np
from scipy.ndimage import map_coordinates

TPMS_BASE_SECTION_KEY = "tpms_support_base_section"


def tpms_has_nominal_base(values):
    from services.fdm_layer_quantizer import fdm_layer_quantization_enabled
    from services.tpms_morphology import is_zero_thickness_tpms_surface

    return (values.get("lattice_family", "tpms") == "tpms"
            and values.get("boundary") in {"Cuboid", "Cylindrical"}
            and values.get("imported_geometry") is None
            and not values.get("sandwich_enabled")
            and not values.get("twist_after_generated")
            and not fdm_layer_quantization_enabled(values)
            and not is_zero_thickness_tpms_surface(values))


def bottom_section(model):
    """Read only the first signed-field slice, including in Chunked Mode."""
    store = model.solid_field_store
    if store is not None and hasattr(store, "volume"):
        return store.volume.read((slice(None), slice(None), 0)), store.shape[2]
    field = model.solid_signed_field
    if field is not None:
        return field[:, :, 0], field.shape[2]
    return model.tpms_support_section, model.grid_shape[2]


def section_material(section, sites, lower, upper):
    inside = ((sites >= lower) & (sites <= upper)).all(axis=1)
    if section is None:
        return inside
    last = np.asarray(section.shape) - 1
    indices = np.clip((sites - lower) * (last / (upper - lower)), 0, last)
    return inside & (map_coordinates(section, indices.T, order=1) < 0)


def section_candidates(section, lower, upper, count):
    """Sample within and around material grid nodes, then reject voids."""
    nodes = np.flatnonzero(section < 0)
    if not len(nodes):
        return np.empty((0, 2))
    size = max(256, 12 * count)
    rng = np.random.default_rng(0)
    sampled = rng.choice(nodes, size=min(len(nodes), size), replace=False)
    anchors = np.column_stack(np.unravel_index(sampled, section.shape))
    jittered = anchors[rng.integers(len(anchors), size=size)] + rng.uniform(-.5, .5, size=(size, 2))
    last = np.asarray(section.shape) - 1
    indices = np.vstack((anchors, np.clip(jittered, 0, last)))
    return lower + indices * ((upper - lower) / np.maximum(last, 1))


def accumulate_base_section(section, tile, shape, bounds):
    if tile is None:
        return section
    if section is None:
        section = np.full(tuple(shape[:2]), np.nan, dtype=np.float32)
    x, _, y, _ = bounds[:4]
    section[x:x + tile.shape[0], y:y + tile.shape[1]] = tile
    return section


def completed_base_section(section):
    return section if section is not None and np.isfinite(section).all() else None
