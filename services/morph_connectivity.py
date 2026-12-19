"""Join separated Morph regions before the final mesh-volume solve."""

import numpy as np
from scipy.ndimage import binary_erosion, gaussian_filter, generate_binary_structure

from services.advanced_porous_connectivity_constants import BRIDGE_FLOATING_PARTS
from services.model_service_fields import _raise_if_cancelled, set_generation_stage


def _isolated_voids(solid):
    # One empty sample surrounded on all six faces produces a separate
    # eight-triangle inner shell. Leave open pores and channels untouched.
    neighbours = generate_binary_structure(3, 1)
    neighbours[1, 1, 1] = False
    return binary_erosion(solid, structure=neighbours) & ~solid


def _rounded_bridge(added, spacing):
    # Round the one-voxel halo without losing any face-connected path.
    coverage = gaussian_filter(added.astype(np.float32), .65, radius=1, mode="constant")
    field = (.32 - coverage) * (2 * spacing)
    field[added] = np.minimum(field[added], -.35 * spacing)
    field[coverage == 0] = np.inf
    return field


def join_regions(sheet, boundary, spacing, cancel_check):
    from services.advanced_porous_print_connectivity import enforce_print_connectivity

    set_generation_stage("morph component bridges")
    _raise_if_cancelled(cancel_check)
    solid = (sheet < 0) & (boundary <= 0)
    result = enforce_print_connectivity(solid, BRIDGE_FLOATING_PARTS, "Z+")
    _raise_if_cancelled(cancel_check)
    added = (result.binary & ~solid) | _isolated_voids(solid)
    count = np.count_nonzero(added)
    return (_rounded_bridge(added, spacing) if count else None), count


def join_blocks(fields, thickness, attempt):
    """Label across brick seams and build one shared rounded bridge field."""
    from services.disk_volume import DiskVolume, volume_tiles
    from services.disk_voxel_connectivity import enforce_disk_connectivity
    from services.tpms_morph_streamed import _boundary, _coordinates, _copy_owned

    solid = DiskVolume(fields.directory / "solid.npy", fields.shape, bool)
    joined = DiskVolume(fields.directory / "joined.npy", fields.shape, bool)
    for partition in fields.partitions:
        _raise_if_cancelled(fields.cancel_check)
        slices, xyz = _coordinates(fields.axes, partition)
        sheet = fields.sheet(partition, slices, xyz, thickness)
        mask = (sheet < 0) & (_boundary(xyz, fields.dimensions) <= 0)
        for output in (solid, joined):
            _copy_owned(output, mask, slices, partition)
    topology = fields.directory / f"connectivity-{attempt}"
    topology.mkdir()
    stats = enforce_disk_connectivity(joined, topology, BRIDGE_FLOATING_PARTS,
                                      "Z+", fields.target, fields.cancel_check)
    count = int(stats["bridge_voxels"])
    halo = (1, 1, 1)
    for core in volume_tiles(fields.shape, fields.target, halo):
        _raise_if_cancelled(fields.cancel_check)
        voids = _isolated_voids(solid.halo(core, halo, "constant"))[1:-1, 1:-1, 1:-1]
        if voids.any():
            mask = joined.read(core)
            count += np.count_nonzero(voids & ~mask)
            joined.write(core, mask | voids)
    if count:
        bridges = fields.bridges or DiskVolume(fields.directory / "links.npy", fields.shape)
        for core in volume_tiles(fields.shape, fields.target, halo):
            _raise_if_cancelled(fields.cancel_check)
            added = joined.halo(core, halo, "constant") & ~solid.halo(core, halo, "constant")
            rounded = _rounded_bridge(added, fields.parameters.spacing)
            values = rounded[1:-1, 1:-1, 1:-1]
            if fields.bridges is not None:
                values = np.minimum(values, bridges.read(core))
            bridges.write(core, values)
        fields.bridges = bridges
    solid.close()
    joined.close()
    return count
