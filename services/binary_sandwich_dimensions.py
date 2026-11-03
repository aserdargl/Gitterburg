"""Rasterize centered sandwich panels without resizing the porous core."""
import numpy as np
from scipy.ndimage import map_coordinates

from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index
from services.sandwich_dimensions import panel_grid_padding, panel_footprint
from services.sandwich_rounding import rounded_sandwich_union


def sized_binary_sandwich(binary, values, lengths, thickness):
    """Expand the sampling domain and union panels of the requested physical size."""
    axis = normalized_sandwich_axis(values)
    normal = sandwich_axis_index(axis)
    pad = list(panel_grid_padding(lengths, values, axis, values.get("boundary", "Cuboid"), values.get("radius", 0)))
    pad[normal] = thickness
    expanded = tuple(length + 2.0 * padding for length, padding in zip(lengths, pad))
    spacing = tuple(length / max(size - 1, 1) for length, size in zip(lengths, binary.shape))
    shape = tuple(max(int(np.ceil(length / step)) + 1, 2) for length, step in zip(expanded, spacing))
    coordinates = np.meshgrid(*(np.linspace(-pad[index], lengths[index] + pad[index], size) for index, size in enumerate(shape)), indexing="ij")
    indices = np.asarray([coordinate / spacing[index] for index, coordinate in enumerate(coordinates)])
    core = map_coordinates(binary.astype(np.uint8), indices, order=0, mode="constant", cval=0).astype(bool)
    footprint = panel_footprint(coordinates, lengths, values.get("boundary", "Cuboid"), values.get("radius", 0), axis, values)
    position = coordinates[normal]
    lower = np.maximum(-thickness - position, position)
    upper = np.maximum(lengths[normal] - position, position - lengths[normal] - thickness)
    panel = np.maximum(np.minimum(lower, upper), footprint)
    core_field = np.where(core, -min(spacing) * 0.5, min(spacing) * 0.5)
    result = rounded_sandwich_union(core_field, panel, coordinates, float(values.get("sandwich_rounding_mm", 0)), footprint)
    return result <= 0, expanded, tuple(pad)
