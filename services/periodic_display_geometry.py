"""Cell-aligned viewport surfaces; never an export or physical-statistics input."""

from dataclasses import dataclass, field
from itertools import product
from math import ceil, prod

import numpy as np

from core.analysis import extract_solid_mesh_partition
from core.grid import _meshgrid_from_axes
from services.mesh_chunk import MeshChunk
from services.model_lattice_evaluator import resolve_lattice_evaluator
from services.periodic_display_policy import (
    MAX_CELL_INTERVALS, MAX_INSTANCES, periodic_display_eligible,
)
from services.tpms_morphology import morphology_signed_field


@dataclass
class PeriodicDisplay:
    """One field sample with sealed variants only at the six external faces."""

    sources: tuple[MeshChunk, ...]
    positions: tuple[np.ndarray, ...]
    cell: float
    counts: tuple[int, int, int]
    spacing: float
    reference_spacing: float
    normals: tuple[np.ndarray, ...] = ()
    error: dict = field(default_factory=dict)
    model_signature: tuple | None = None

    @property
    def bounds(self):
        return tuple(v for n in self.counts for v in (0., n * self.cell))

    @property
    def uploaded_triangles(self):
        return sum(len(source.faces) for source in self.sources)


def instance_groups(counts, cell):
    """Place the common body everywhere, and caps only on external faces."""
    groups = {}
    for sides in product((0, -1, 1), repeat=3):
        ranges = [range(n) if side == 0 else (0 if side < 0 else n - 1,)
                  for n, side in zip(counts, sides)]
        flags = tuple(v for side in sides for v in (side == -1, side == 1))
        groups[flags] = np.asarray(list(product(*ranges)), dtype=np.float32) * cell
    return groups


def _surface_normals(signed, flags, vertices, spacing):
    """Interpolate field gradients with periodic halos for seamless lighting."""
    from scipy.ndimage import map_coordinates

    extended = np.pad(signed, 1, mode="wrap")
    for axis in range(3):
        for side in range(2):
            target = [slice(None)] * 3
            source = target.copy()
            target[axis] = 0 if side == 0 else -1
            source[axis] = -3 if side == 0 else 2
            extended[tuple(target)] = extended[tuple(source)]
    for axis in range(3):
        for side in range(2):
            if flags[2 * axis + side]:
                target = [slice(None)] * 3
                target[axis] = 0 if side == 0 else -1
                extended[tuple(target)] = 1.
    gradients = np.gradient(extended, spacing)
    coordinates = (vertices / spacing + 1).T
    normals = np.column_stack([map_coordinates(g, coordinates, order=1, mode="nearest") for g in gradients])
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    # FlyingEdges' winding is opposite the positive signed-field gradient.
    return np.asarray(-normals / np.maximum(lengths, 1e-12), dtype=np.float32)


def _cap_patch(vertices, faces, flags, cell):
    mask = np.ones(len(faces), dtype=bool)
    triangles = vertices[faces]
    for axis in range(3):
        if flags[2 * axis]:
            mask &= np.any(triangles[:, :, axis] < 0., axis=1)
        if flags[2 * axis + 1]:
            mask &= np.any(triangles[:, :, axis] > cell, axis=1)
    return faces[mask]


def build_periodic_display(mode, values, plan, threshold):
    """Sample once at ceil(cell / display spacing) intervals and tile exactly."""
    if not periodic_display_eligible(mode, values) or not np.isscalar(threshold):
        return None
    cell = float(values["cell"])
    counts = tuple(int(round(float(values[key]) / cell)) for key in ("length", "width", "height"))
    reference = min(axis.step for axis in (plan.x_mm, plan.y_mm, plan.z_mm))
    intervals = ceil(cell / reference)
    if prod(counts) > MAX_INSTANCES or not 2 <= intervals <= MAX_CELL_INTERVALS:
        return None
    axis = np.linspace(0., cell, intervals + 1, dtype=np.float64)
    grids = _meshgrid_from_axes(np.full(3, cell), axis, axis, axis)
    evaluator = resolve_lattice_evaluator(values.get("lattice_family", "tpms"))
    raw = evaluator(values["tpms"], *grids[:3])
    signed = morphology_signed_field(raw, threshold, values.get("tpms_morphology", "Sheet"),
                                     values.get("tpms_solid_phase", "Phase A"))
    # Float32 trigonometry at 2*pi need not equal the sample at zero.
    # Reusing the first plane enforces bit-identical seams on all three axes.
    for dimension in range(3):
        first = [slice(None)] * 3
        last = first.copy()
        first[dimension], last[dimension] = 0, -1
        signed[tuple(last)] = signed[tuple(first)]
    sources, positions, normals = [], [], []
    bounded = np.maximum(signed, np.float32(-1.))
    for flags, origins in instance_groups(counts, cell).items():
        # Match the existing Cuboid field (-1 internally) and its padded
        # extraction on external faces. Do not cap any shared cell face.
        # Mesh the body once. Caps need only one voxel of field at each
        # active boundary: face slabs, edge strips, and corner cubes.
        region = tuple(slice(0, 2) if flags[2 * axis] else
                       slice(-2, None) if flags[2 * axis + 1] else slice(None)
                       for axis in range(3))
        coordinates = tuple(grid[region] for grid in grids[3:])
        vertices, faces = extract_solid_mesh_partition(bounded[region], *coordinates, flags)
        # Padding changes only cubes outside the cell. Keep those cap triangles
        # once per boundary subset; the open body is shared by every instance.
        if any(flags):
            faces = _cap_patch(vertices, faces, flags, cell)
        if len(faces):
            used, remapped = np.unique(faces, return_inverse=True)
            vertices = vertices[used]
            sources.append(MeshChunk(vertices, remapped.reshape(-1, 3).astype(np.int32)))
            positions.append(origins)
            normals.append(_surface_normals(bounded, flags, vertices, cell / intervals))
    if not sources:
        return None
    return PeriodicDisplay(tuple(sources), tuple(positions), cell, counts, cell / intervals, reference, tuple(normals))
