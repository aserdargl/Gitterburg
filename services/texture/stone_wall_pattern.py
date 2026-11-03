"""Deterministic, space-filling stone cells and individually rough surfaces."""

import numpy as np
from scipy.spatial import Voronoi


SEED_HALO = 3
SEED_JITTER = 0.72
GRAIN_OCTAVES = ((2.0, 0.17), (5.0, 0.10), (11.0, 0.045))


def stone_random(column, row, salt=0):
    """Hash integer cell coordinates without a short repeating motif."""
    value = (int(column) * 374761393 + int(row) * 668265263 + salt * 1442695041) & 0xFFFFFFFF
    value = ((value ^ (value >> 13)) * 1274126177) & 0xFFFFFFFF
    return (value ^ (value >> 16)) / 4294967296.0


def stone_tiles(bounds, pattern):
    """Yield complementary convex cells, optionally inset by half the joint."""
    from services.texture.architectural_patterns import ArchitecturalTile

    left, right, bottom, top = bounds
    scale = np.array((pattern.width_mm, pattern.height_mm))
    columns = range(int(np.floor(left / scale[0])) - SEED_HALO, int(np.ceil(right / scale[0])) + SEED_HALO + 1)
    rows = range(int(np.floor(bottom / scale[1])) - SEED_HALO, int(np.ceil(top / scale[1])) + SEED_HALO + 1)
    keys = [(column, row) for row in rows for column in columns]
    seeds = np.array([(column + 0.5 + SEED_JITTER * (stone_random(column, row, 1) - 0.5),
                       row + 0.5 + SEED_JITTER * (stone_random(column, row, 2) - 0.5)) for column, row in keys])
    diagram = Voronoi(seeds)
    for index, (column, row) in enumerate(keys):
        region = diagram.regions[diagram.point_region[index]]
        if not region or -1 in region:
            continue
        outline = diagram.vertices[region] * scale
        center = outline.mean(axis=0)
        outline = outline[np.argsort(np.arctan2(outline[:, 1] - center[1], outline[:, 0] - center[0]))]
        if outline[:, 0].max() < left or outline[:, 0].min() > right or outline[:, 1].max() < bottom or outline[:, 1].min() > top:
            continue
        outline = _inset(outline, pattern.joint_mm * 0.5)
        if len(outline) < 3:
            continue
        tile_bounds = (outline[:, 0].min(), outline[:, 0].max(), outline[:, 1].min(), outline[:, 1].max())
        yield ArchitecturalTile(outline, tile_bounds, stone_random(column, row, 3))


def _inset(outline, distance):
    """Intersect inward-shifted edge half planes with the original polygon."""
    result = outline.copy()
    if distance <= 0:
        return result
    for start, end in zip(outline, np.roll(outline, -1, axis=0)):
        edge = end - start
        normal = np.array((-edge[1], edge[0])) / np.linalg.norm(edge)
        signed = (result - start) @ normal - distance
        clipped = []
        for index in range(len(result)):
            previous = index - 1
            if (signed[index] >= 0) != (signed[previous] >= 0):
                fraction = signed[previous] / (signed[previous] - signed[index])
                clipped.append(result[previous] + fraction * (result[index] - result[previous]))
            if signed[index] >= 0:
                clipped.append(result[index])
        result = np.asarray(clipped)
        if len(result) < 3:
            return np.empty((0, 2))
    return result


def stone_profile(x, y, variation):
    """Combine unique low-frequency bulges and finer pits for each stone."""
    rng = np.random.default_rng(int(variation * 4294967296.0))
    height = np.full(np.shape(x), 0.61 + rng.uniform(-0.09, 0.09))
    for frequency, amplitude in GRAIN_OCTAVES:
        angle, phase_x, phase_y = rng.uniform(0, 2 * np.pi, 3)
        local_x = x * np.cos(angle) + y * np.sin(angle)
        local_y = -x * np.sin(angle) + y * np.cos(angle)
        height += amplitude * np.sin(local_x * frequency * np.pi + phase_x) * np.cos(local_y * frequency * np.pi + phase_y)
    return np.clip(height, 0.12, 1.0)
