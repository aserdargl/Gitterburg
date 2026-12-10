from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

from core.advanced_voronoi_field import build_advanced_voronoi_field
from core.rust_backend import RustGridBackend

if TYPE_CHECKING:
    import trimesh

_log = logging.getLogger(__name__)
_RUST_POROUS = RustGridBackend()
# For larger seed sets the spatial index avoids a scan over every seed per voxel.
_NATIVE_VORONOI_MAX_SEEDS = 64

_VENDOR_DIR = Path(__file__).resolve().parent.parent / "vendor"
if _VENDOR_DIR.exists():
    vendor_text = str(_VENDOR_DIR)
    if vendor_text not in sys.path:
        sys.path.insert(0, vendor_text)


def voronoi_distance_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    seed_count: int,
    rng_seed: int,
) -> np.ndarray:
    """Compute the gap between the two nearest seed distances."""
    return voronoi_distance_field_with_backend(real_x, real_y, real_z, lengths, seed_count, rng_seed)[0]


def voronoi_distance_field_with_backend(real_x, real_y, real_z, lengths, seed_count, rng_seed, *, native=False):
    rng = np.random.default_rng(int(rng_seed))
    lengths_arr = np.asarray(lengths, dtype=np.float32)
    seeds = rng.random((int(seed_count), 3), dtype=np.float32) * lengths_arr
    if native and 2 <= len(seeds) <= _NATIVE_VORONOI_MAX_SEEDS:
        coordinates = tuple(np.asarray(axis, dtype=np.float32) for axis in (real_x, real_y, real_z))
        field = _RUST_POROUS.porous_voronoi_gap(coordinates, seeds)
        if field is not None:
            return field, True

    original_shape = real_x.shape
    points = np.column_stack([
        real_x.ravel(),
        real_y.ravel(),
        real_z.ravel(),
    ]).astype(np.float32, copy=False)

    tree = cKDTree(seeds)
    try:
        distances, _ = tree.query(points, k=2, workers=-1)
    except TypeError:
        # scipy < 1.6 does not support the workers keyword
        distances, _ = tree.query(points, k=2)

    distances = np.asarray(distances, dtype=np.float32)
    d1 = distances[:, 0].reshape(original_shape).astype(np.float32, copy=False)
    d2 = distances[:, 1].reshape(original_shape).astype(np.float32, copy=False)
    return (d2 - d1).astype(np.float32, copy=False), False


def stochastic_foam_field(
    shape: tuple[int, int, int],
    smoothing_sigma: float,
    rng_seed: int,
) -> np.ndarray:
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.foam(smoothing_sigma,rng_seed)
    rng = np.random.default_rng(int(rng_seed))
    noise = rng.standard_normal(shape, dtype=np.float32)
    sigma = max(float(smoothing_sigma), 0.25)
    field = gaussian_filter(noise, sigma=sigma, mode="reflect")
    field = field.astype(np.float32, copy=False)
    field -= float(np.mean(field))
    std = float(np.std(field))
    if std > 1e-8:
        field /= std
    return field


def _normalize_field(field: np.ndarray) -> np.ndarray:
    field = np.asarray(field, dtype=np.float32)
    field -= float(np.mean(field))
    std = float(np.std(field))
    if std > 1e-8:
        field /= std
    return field

def advanced_voronoi_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    seed_count: int,
    rng_seed: int,
    weight_scale: float = 0.35,
    centroidal_iterations: int = 2,
    weighted: bool = True,
    centroidal: bool = True,
) -> np.ndarray:
    """Return an exact weighted or ordinary Advanced Voronoi field."""
    return build_advanced_voronoi_field(
        (real_x, real_y, real_z),
        tuple(float(value) for value in lengths),
        seed_count, rng_seed, weight_scale, centroidal_iterations,
        weighted, centroidal,
    )


def _validate_boolean_porous_inputs(
    bounding_box: tuple[float, float, float],
    num_pores: int,
    pore_radius_range: tuple[float, float],
) -> tuple[np.ndarray, float, float]:
    if len(bounding_box) != 3:
        raise ValueError("bounding_box must contain exactly three dimensions: (x, y, z).")

    extents = np.asarray(bounding_box, dtype=np.float64)
    if np.any(extents <= 0.0):
        raise ValueError("All bounding_box dimensions must be greater than 0.")

    if int(num_pores) <= 0:
        raise ValueError("num_pores must be greater than 0.")

    if len(pore_radius_range) != 2:
        raise ValueError("pore_radius_range must contain exactly two values: (min_radius, max_radius).")

    min_radius = float(pore_radius_range[0])
    max_radius = float(pore_radius_range[1])
    if min_radius <= 0.0 or max_radius <= 0.0:
        raise ValueError("Pore radii must be greater than 0.")
    if min_radius > max_radius:
        raise ValueError("pore_radius_range must satisfy min_radius <= max_radius.")

    half_extents = extents * 0.5
    if max_radius >= float(np.min(half_extents)):
        raise ValueError("max_radius must be smaller than half of the smallest box dimension.")

    return extents, min_radius, max_radius


def _sample_pore_centers_and_radii(
    extents: np.ndarray,
    num_pores: int,
    min_radius: float,
    max_radius: float,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    radii = rng.uniform(min_radius, max_radius, size=int(num_pores)).astype(np.float64)
    half_extents = extents * 0.5
    centers = np.empty((int(num_pores), 3), dtype=np.float64)
    face_specs = [
        (0, -1.0), (0, 1.0),
        (1, -1.0), (1, 1.0),
        (2, -1.0), (2, 1.0),
    ]
    rng.shuffle(face_specs)

    guaranteed_face_cutters = min(int(num_pores), max(2, min(3, int(np.ceil(num_pores * 0.18)))))
    for index in range(guaranteed_face_cutters):
        radius = radii[index]
        axis, sign = face_specs[index]
        center = rng.uniform(-half_extents, half_extents)
        face = sign * half_extents[axis]
        overshoot = rng.uniform(0.12 * radius, 0.42 * radius)
        center[axis] = face + sign * overshoot
        centers[index] = center

    for index in range(guaranteed_face_cutters, int(num_pores)):
        radius = radii[index]
        center = rng.uniform(-half_extents, half_extents)

        if rng.random() < 0.30:
            axis = int(rng.integers(0, 3))
            sign = -1.0 if rng.random() < 0.5 else 1.0
            face = sign * half_extents[axis]
            overshoot = rng.uniform(0.08 * radius, 0.35 * radius)
            center[axis] = face + sign * overshoot

        centers[index] = center

    return centers, radii


def _create_pore_spheres(
    centers: np.ndarray,
    radii: np.ndarray,
    subdivisions: int = 2,
) -> list[trimesh.Trimesh]:
    import trimesh

    spheres: list[trimesh.Trimesh] = []
    for center, radius in zip(centers, radii, strict=True):
        sphere = trimesh.creation.icosphere(subdivisions=subdivisions, radius=float(radius))
        sphere.apply_translation(center)
        spheres.append(sphere)
    return spheres


def _boolean_engines_available() -> bool:
    import trimesh

    return bool(getattr(trimesh.boolean, "engines_available", set()))


def _fallback_voxel_pitch(
    extents: np.ndarray,
    min_radius: float,
    num_pores: int,
    max_voxels: int = 1_500_000,
) -> float:
    pitch = max(min_radius / 3.0, float(np.min(extents)) / 160.0)
    shape = np.ceil(extents / pitch).astype(int)
    voxels = int(np.prod(np.maximum(shape, 1)))
    if voxels > max_voxels:
        scale = (voxels / max_voxels) ** (1.0 / 3.0)
        pitch *= scale
    pore_bias = max(1.0, min(num_pores / 24.0, 2.0))
    return float(pitch * pore_bias ** 0.15)


def _build_boolean_porous_voxel_fallback(
    extents: np.ndarray,
    centers: np.ndarray,
    radii: np.ndarray,
) -> trimesh.Trimesh:
    from trimesh.voxel import ops as voxel_ops

    pitch = _fallback_voxel_pitch(extents=extents, min_radius=float(np.min(radii)), num_pores=len(radii))
    shape = np.maximum(np.ceil(extents / pitch).astype(int), 8)
    solid = np.ones(tuple(int(v) for v in shape), dtype=bool)
    origin = -0.5 * extents

    xs = origin[0] + (np.arange(shape[0], dtype=np.float64) + 0.5) * pitch
    ys = origin[1] + (np.arange(shape[1], dtype=np.float64) + 0.5) * pitch
    zs = origin[2] + (np.arange(shape[2], dtype=np.float64) + 0.5) * pitch

    for center, radius in zip(centers, radii, strict=True):
        lower = np.maximum(np.floor((center - radius - origin) / pitch).astype(int), 0)
        upper = np.minimum(np.ceil((center + radius - origin) / pitch).astype(int) + 1, shape)
        if np.any(lower >= upper):
            continue

        x_local = xs[lower[0]:upper[0]]
        y_local = ys[lower[1]:upper[1]]
        z_local = zs[lower[2]:upper[2]]
        dx = (x_local[:, None, None] - center[0]) ** 2
        dy = (y_local[None, :, None] - center[1]) ** 2
        dz = (z_local[None, None, :] - center[2]) ** 2
        inside = (dx + dy + dz) <= radius ** 2
        solid[lower[0]:upper[0], lower[1]:upper[1], lower[2]:upper[2]] &= ~inside

    mesh = voxel_ops.matrix_to_marching_cubes(solid, pitch=pitch)
    mesh.apply_translation(origin)
    mesh.remove_unreferenced_vertices()
    mesh.process(validate=True)
    return mesh


def _build_boolean_result_mesh(
    base_box: trimesh.Trimesh,
    pore_meshes: list[trimesh.Trimesh],
    extents: np.ndarray,
    centers: np.ndarray,
    radii: np.ndarray,
) -> trimesh.Trimesh:
    import trimesh

    if not _boolean_engines_available():
        return _build_boolean_porous_voxel_fallback(extents=extents, centers=centers, radii=radii)

    try:
        pore_union = trimesh.boolean.union(pore_meshes)
    except Exception:
        _log.warning("Boolean union failed; falling back to voxel method.", exc_info=True)
        pore_union = None
    if pore_union is None:
        return _build_boolean_porous_voxel_fallback(extents=extents, centers=centers, radii=radii)

    try:
        porous_mesh = trimesh.boolean.difference([base_box, pore_union])
    except Exception:
        _log.warning("Boolean difference failed; falling back to voxel method.", exc_info=True)
        porous_mesh = None
    if porous_mesh is None:
        return _build_boolean_porous_voxel_fallback(extents=extents, centers=centers, radii=radii)

    if isinstance(porous_mesh, trimesh.Scene):
        porous_mesh = trimesh.util.concatenate(tuple(porous_mesh.dump()))
    elif not isinstance(porous_mesh, trimesh.Trimesh):
        porous_mesh = trimesh.util.concatenate(tuple(porous_mesh))

    porous_mesh.remove_unreferenced_vertices()
    return porous_mesh


def build_boolean_porous_mesh(
    bounding_box: tuple[float, float, float],
    num_pores: int,
    pore_radius_range: tuple[float, float],
) -> trimesh.Trimesh:
    """
    Create a porous box by subtracting a union of randomly placed spheres.

    The box is centered at the origin and uses `bounding_box` as its XYZ extents.
    A boundary-biased subset of pores intentionally intersects the box faces so
    the result reads as an open porous body rather than a closed shell.
    """
    import trimesh

    extents, min_radius, max_radius = _validate_boolean_porous_inputs(
        bounding_box=bounding_box,
        num_pores=num_pores,
        pore_radius_range=pore_radius_range,
    )
    rng = np.random.default_rng()

    base_box = trimesh.creation.box(extents=extents)
    centers, radii = _sample_pore_centers_and_radii(
        extents=extents,
        num_pores=int(num_pores),
        min_radius=min_radius,
        max_radius=max_radius,
        rng=rng,
    )
    pore_meshes = _create_pore_spheres(centers=centers, radii=radii)
    return _build_boolean_result_mesh(
        base_box=base_box,
        pore_meshes=pore_meshes,
        extents=extents,
        centers=centers,
        radii=radii,
    )
