from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from time import perf_counter
from typing import Any

import numpy as np


@dataclass(frozen=True)
class AdvancedPorousParameter:
    key: str
    label: str
    default: float
    unit: str = ""


@dataclass
class AdvancedPorousModel:
    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    thickness_field: float
    visualization_field: float | np.ndarray | None
    visualization_label: str
    title: str
    description: str
    profile: dict[str, float]
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]
    grid_shape: tuple[int, int, int]


@dataclass(frozen=True)
class WangTile:
    tile_id: int
    edges: tuple[int, int, int, int, int, int]  # -x, +x, -y, +y, -z, +z
    volume: np.ndarray


def _normalize_field(field: np.ndarray) -> np.ndarray:
    field = np.asarray(field, dtype=np.float32)
    field -= float(np.mean(field))
    std = float(np.std(field))
    if std > 1e-8:
        field /= std
    return field


def _scaled_shape(lengths: tuple[float, float, float], base_resolution: int) -> tuple[int, int, int]:
    longest = max(max(lengths), 1e-6)
    scale = max(int(base_resolution), 8) / longest
    return tuple(max(8, int(round(length * scale))) for length in lengths)


def _real_coordinate_grids(shape: tuple[int, int, int], lengths: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.linspace(0.0, lengths[0], shape[0], dtype=np.float32)
    y = np.linspace(0.0, lengths[1], shape[1], dtype=np.float32)
    z = np.linspace(0.0, lengths[2], shape[2], dtype=np.float32)
    return np.meshgrid(x, y, z, indexing="ij")


def _boundary_mask(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: tuple[float, float, float],
    boundary: str,
    radius: float,
) -> np.ndarray:
    if boundary == "Cuboid":
        return np.ones(real_x.shape, dtype=bool)

    cx = lengths[0] * 0.5
    cy = lengths[1] * 0.5
    cz = lengths[2] * 0.5
    if boundary == "Spherical":
        effective_radius = max(float(radius), min(lengths) * 0.45)
        return ((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) <= effective_radius ** 2

    effective_radius = max(float(radius), min(lengths[0], lengths[1]) * 0.45)
    return ((real_x - cx) ** 2 + (real_y - cy) ** 2) <= effective_radius ** 2


def _sandwich_mask(real_z: np.ndarray, sample_height: float, panel_thickness: float) -> np.ndarray:
    height = max(float(sample_height), 1e-9)
    thickness = min(max(float(panel_thickness), 0.0), height)
    if thickness <= 0.0:
        return np.zeros(real_z.shape, dtype=bool)
    return (real_z <= thickness) | (real_z >= (height - thickness))


def _mesh_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if len(vertices) == 0 or len(faces) == 0:
        return 0.0
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(edge_a, edge_b)
    return float(np.sum(0.5 * np.sqrt(np.sum(cross * cross, axis=1))))


def _force_mixed_binary(binary: np.ndarray, mask: np.ndarray) -> np.ndarray:
    inside = binary[mask]
    if inside.size == 0:
        return binary
    if np.all(inside):
        coords = np.argwhere(mask)
        center = coords.mean(axis=0)
        distances = np.sum((coords - center) ** 2, axis=1)
        binary[tuple(coords[np.argmax(distances)])] = False
    elif not np.any(inside):
        coords = np.argwhere(mask)
        center = coords.mean(axis=0)
        distances = np.sum((coords - center) ** 2, axis=1)
        binary[tuple(coords[np.argmin(distances)])] = True
    return binary


def _binary_from_threshold(field: np.ndarray, mask: np.ndarray, threshold: float) -> np.ndarray:
    binary = field >= float(threshold)
    binary &= mask
    return _force_mixed_binary(binary, mask)


def _binary_from_volume_fraction(field: np.ndarray, mask: np.ndarray, volume_fraction: float) -> tuple[np.ndarray, float]:
    target = float(np.clip(volume_fraction, 0.01, 0.99))
    active = field[mask]
    threshold = float(np.quantile(active, 1.0 - target))
    return _binary_from_threshold(field, mask, threshold), threshold


def _build_model_from_binary(
    binary: np.ndarray,
    values: dict[str, Any],
    title: str,
    description: str,
    visualization_field: np.ndarray | None,
    visualization_label: str,
    profile: dict[str, float],
) -> AdvancedPorousModel:
    from core.analysis import MeshStats, extract_solid_mesh

    object_lengths = (
        max(float(values.get("length", 10.0)), 1e-3),
        max(float(values.get("width", 10.0)), 1e-3),
        max(float(values.get("height", 10.0)), 1e-3),
    )
    sandwich_enabled = bool(values.get("sandwich_enabled"))
    sandwich_thickness = float(values.get("sandwich_thickness", 0.0)) if sandwich_enabled else 0.0
    binary = np.asarray(binary, dtype=bool)
    if sandwich_enabled and sandwich_thickness > 0.0:
        dz = object_lengths[2] / max(binary.shape[2] - 1, 1)
        pad_voxels = max(int(round(sandwich_thickness / max(dz, 1e-9))), 1)
        binary = np.pad(binary, ((0, 0), (0, 0), (pad_voxels, pad_voxels)), mode="constant", constant_values=False)
        binary[:, :, :pad_voxels] = True
        binary[:, :, -pad_voxels:] = True
        lengths = (
            object_lengths[0],
            object_lengths[1],
            object_lengths[2] + (2.0 * sandwich_thickness),
        )
    else:
        lengths = object_lengths
    shape = tuple(int(v) for v in binary.shape)
    real_x, real_y, real_z = _real_coordinate_grids(shape, lengths)
    mask = _boundary_mask(real_x, real_y, real_z, lengths, str(values.get("boundary", "Cuboid")), float(values.get("radius", 1.0)))
    binary = np.asarray(binary, dtype=bool) & mask
    binary = _force_mixed_binary(binary, mask)
    signed_field = np.where(binary, -1.0, 1.0).astype(np.float32, copy=False)
    signed_field[~mask] = 1.0

    t_mesh = perf_counter()
    vertices, faces = extract_solid_mesh(signed_field, real_x, real_y, real_z)
    profile["mesh_extract"] = perf_counter() - t_mesh

    total_mask = int(np.sum(mask))
    solid_count = int(np.sum(binary))
    relative_density = (solid_count / total_mask) if total_mask else 0.0
    porosity = 1.0 - relative_density
    dx = lengths[0] / max(shape[0] - 1, 1)
    dy = lengths[1] / max(shape[1] - 1, 1)
    dz = lengths[2] / max(shape[2] - 1, 1)
    solid_volume = solid_count * dx * dy * dz
    surface_area = _mesh_area(vertices, faces)
    stats = MeshStats(
        relative_density=relative_density,
        porosity=porosity,
        solid_volume=solid_volume,
        surface_area=surface_area,
    )
    profile["total"] = profile.get("total", 0.0) + profile.get("mesh_extract", 0.0)
    if values.get("sandwich_enabled"):
        description = f"{description} | Sandwich={float(values.get('sandwich_thickness', 0.0)):.3g} mm"
    return AdvancedPorousModel(
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=0.0,
        visualization_field=visualization_field if visualization_field is not None else binary.astype(np.float32),
        visualization_label=visualization_label,
        title=title,
        description=description,
        profile=profile,
        grid_min=(0.0, 0.0, 0.0),
        grid_max=lengths,
        grid_shape=shape,
    )


def _build_model_from_trimesh(
    mesh: Any,
    values: dict[str, Any],
    title: str,
    description: str,
    visualization_field: np.ndarray | None,
    visualization_label: str,
    profile: dict[str, float],
) -> AdvancedPorousModel:
    from core.analysis import MeshStats

    vertices = np.asarray(mesh.vertices, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32)
    lengths = (
        max(float(values.get("length", 10.0)), 1e-3),
        max(float(values.get("width", 10.0)), 1e-3),
        max(float(values.get("height", 10.0)), 1e-3),
    )
    box_volume = lengths[0] * lengths[1] * lengths[2]
    solid_volume = float(getattr(mesh, "volume", 0.0))
    surface_area = float(getattr(mesh, "area", 0.0))
    relative_density = float(np.clip(solid_volume / max(box_volume, 1e-9), 0.0, 1.0))
    stats = MeshStats(
        relative_density=relative_density,
        porosity=1.0 - relative_density,
        solid_volume=solid_volume,
        surface_area=surface_area,
    )
    profile["total"] = profile.get("total", 0.0)
    return AdvancedPorousModel(
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=0.0,
        visualization_field=visualization_field,
        visualization_label=visualization_label,
        title=title,
        description=description,
        profile=profile,
        grid_min=(-lengths[0] * 0.5, -lengths[1] * 0.5, -lengths[2] * 0.5),
        grid_max=(lengths[0] * 0.5, lengths[1] * 0.5, lengths[2] * 0.5),
        grid_shape=(0, 0, 0),
    )


class AdvancedPorousGenerator(ABC):
    key: str = ""
    display_name: str = ""
    summary: str = ""
    preview_hint: str = ""

    @abstractmethod
    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        raise NotImplementedError

    @abstractmethod
    def generate(self, values: dict[str, Any]) -> AdvancedPorousModel:
        raise NotImplementedError

    def build_placeholder_model(self, values: dict[str, Any], description: str) -> AdvancedPorousModel:
        lengths = (
            max(float(values.get("length", 10.0)), 1e-3),
            max(float(values.get("width", 10.0)), 1e-3),
            max(float(values.get("height", 10.0)), 1e-3),
        )
        shape = _scaled_shape(lengths, 18)
        field = np.ones(shape, dtype=np.float32)
        binary, _ = _binary_from_volume_fraction(field, np.ones(shape, dtype=bool), float(values.get("density", 30.0)) / 100.0)
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            description,
            visualization_field=field,
            visualization_label="Placeholder Field",
            profile={"field": 0.0, "total": 0.0},
        )

    def _preview_mode(self, values: dict[str, Any]) -> bool:
        return bool(values.get("_preview", False))

    def _base_resolution(self, values: dict[str, Any], default_value: int) -> int:
        if "grid_size" in values:
            return max(int(round(values["grid_size"])), 8)
        mesh_value = int(round(values.get("mesh", default_value)))
        return max(default_value, mesh_value)


class GaussianRandomFieldGenerator(AdvancedPorousGenerator):
    key = "Gaussian Random Field"
    display_name = "Gaussian Random Field"
    summary = "Correlated random-field porous generator scaffold."
    preview_hint = "Preview uses a placeholder block until the GRF solver is implemented."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 28, "vox"),
            AdvancedPorousParameter("correlation_length", "Correlation Length", 1.5, "vox"),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("threshold", "Threshold", 0.0, ""),
        )

    def generate(self, values: dict[str, Any]) -> AdvancedPorousModel:
        from scipy.ndimage import gaussian_filter

        rng = np.random.default_rng(int(values.get("random_seed", 42)))
        lengths = (
            float(values.get("length", 10.0)),
            float(values.get("width", 10.0)),
            float(values.get("height", 10.0)),
        )
        shape = _scaled_shape(lengths, self._base_resolution(values, 24))
        real_x, real_y, real_z = _real_coordinate_grids(shape, lengths)
        mask = _boundary_mask(real_x, real_y, real_z, lengths, str(values.get("boundary", "Cuboid")), float(values.get("radius", 1.0)))
        field = rng.standard_normal(shape, dtype=np.float32)
        field = gaussian_filter(field, sigma=max(float(values.get("correlation_length", 1.5)), 0.25), mode="wrap")
        field = _normalize_field(field)
        binary = _binary_from_threshold(field, mask, float(values.get("threshold", 0.0)))
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            "Gaussian random field prototype generated.",
            visualization_field=field,
            visualization_label="GRF Field",
            profile={"field": 0.0, "total": 0.0},
        )


class ReactionDiffusionGenerator(AdvancedPorousGenerator):
    key = "Reaction-Diffusion"
    display_name = "Reaction-Diffusion"
    summary = "Gray-Scott style 3D reaction-diffusion porous generator."
    preview_hint = "Preview colors the mesh with an intermediate V-field snapshot."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 28, "vox"),
            AdvancedPorousParameter("du", "Diffusion U", 0.16, ""),
            AdvancedPorousParameter("dv", "Diffusion V", 0.08, ""),
            AdvancedPorousParameter("feed_rate", "Feed", 0.0367, ""),
            AdvancedPorousParameter("kill_rate", "Kill", 0.0649, ""),
            AdvancedPorousParameter("time_step", "Time Step", 1.0, ""),
            AdvancedPorousParameter("iteration_count", "Iterations", 90, ""),
            AdvancedPorousParameter("initial_noise", "Initial Noise", 0.03, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("threshold", "Threshold", 0.0, ""),
        )

    def generate(self, values: dict[str, Any]) -> AdvancedPorousModel:
        t0 = perf_counter()
        preview = self._preview_mode(values)
        rng = np.random.default_rng(int(values.get("random_seed", 42)))
        lengths = (
            float(values.get("length", 10.0)),
            float(values.get("width", 10.0)),
            float(values.get("height", 10.0)),
        )
        shape = _scaled_shape(lengths, self._base_resolution(values, 26 if preview else 32))
        real_x, real_y, real_z = _real_coordinate_grids(shape, lengths)
        mask = _boundary_mask(real_x, real_y, real_z, lengths, str(values.get("boundary", "Cuboid")), float(values.get("radius", 1.0)))

        u = np.ones(shape, dtype=np.float32)
        v = np.zeros(shape, dtype=np.float32)
        noise = float(values.get("initial_noise", 0.03))
        u += noise * rng.standard_normal(shape, dtype=np.float32)
        nx, ny, nz = shape
        seed_count = max(6, int(round((nx * ny * nz) ** (1.0 / 3.0) * (2.2 if preview else 3.0))))
        span_x = max(1, nx // 14)
        span_y = max(1, ny // 14)
        span_z = max(1, nz // 14)
        margin_x = max(span_x + 1, 2)
        margin_y = max(span_y + 1, 2)
        margin_z = max(span_z + 1, 2)

        for _ in range(seed_count):
            cx = int(rng.integers(margin_x, max(margin_x + 1, nx - margin_x)))
            cy = int(rng.integers(margin_y, max(margin_y + 1, ny - margin_y)))
            cz = int(rng.integers(margin_z, max(margin_z + 1, nz - margin_z)))
            rx = int(rng.integers(1, span_x + 1))
            ry = int(rng.integers(1, span_y + 1))
            rz = int(rng.integers(1, span_z + 1))
            xs = slice(max(cx - rx, 0), min(cx + rx + 1, nx))
            ys = slice(max(cy - ry, 0), min(cy + ry + 1, ny))
            zs = slice(max(cz - rz, 0), min(cz + rz + 1, nz))
            local_shape = v[xs, ys, zs].shape
            v[xs, ys, zs] = np.maximum(
                v[xs, ys, zs],
                0.22 + noise * rng.random(local_shape, dtype=np.float32),
            )
            u[xs, ys, zs] = np.minimum(
                u[xs, ys, zs],
                0.48 + 0.08 * rng.random(local_shape, dtype=np.float32),
            )

        du = float(values.get("du", 0.16))
        dv = float(values.get("dv", 0.08))
        feed = float(values.get("feed_rate", 0.0367))
        kill = float(values.get("kill_rate", 0.0649))
        dt = float(values.get("time_step", 1.0))
        iterations = int(max(1, round(values.get("iteration_count", 90))))
        if preview:
            iterations = max(8, iterations // 2)

        preview_field = None
        preview_mark = max(1, iterations // 2)
        for step in range(iterations):
            lap_u = (
                np.roll(u, 1, 0) + np.roll(u, -1, 0)
                + np.roll(u, 1, 1) + np.roll(u, -1, 1)
                + np.roll(u, 1, 2) + np.roll(u, -1, 2)
                - 6.0 * u
            )
            lap_v = (
                np.roll(v, 1, 0) + np.roll(v, -1, 0)
                + np.roll(v, 1, 1) + np.roll(v, -1, 1)
                + np.roll(v, 1, 2) + np.roll(v, -1, 2)
                - 6.0 * v
            )
            uvv = u * v * v
            u += (du * lap_u - uvv + feed * (1.0 - u)) * dt
            v += (dv * lap_v + uvv - (feed + kill) * v) * dt
            np.clip(u, 0.0, 1.2, out=u)
            np.clip(v, 0.0, 1.2, out=v)
            if step == preview_mark:
                preview_field = v.copy()

        final_field = _normalize_field(v - 0.35 * u)
        threshold = float(values.get("threshold", 0.0))
        binary = _binary_from_threshold(final_field, mask, threshold)
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            f"Gray-Scott 3D prototype generated | iter={iterations} | threshold={threshold:.3f}",
            visualization_field=_normalize_field(preview_field if preview and preview_field is not None else final_field),
            visualization_label="RD Preview" if preview else "RD Final Field",
            profile={"field": perf_counter() - t0, "total": perf_counter() - t0},
        )


def _wang_edge_slices(size: int) -> dict[str, tuple[slice, slice, slice]]:
    band = max(1, size // 4)
    return {
        "xm": (slice(0, 1), slice(None), slice(None)),
        "xp": (slice(size - 1, size), slice(None), slice(None)),
        "ym": (slice(None), slice(0, 1), slice(None)),
        "yp": (slice(None), slice(size - 1, size), slice(None)),
        "zm": (slice(None), slice(None), slice(0, 1)),
        "zp": (slice(None), slice(None), slice(size - 1, size)),
        "core": (slice(band, size - band), slice(band, size - band), slice(band, size - band)),
    }


def _build_wang_tile_library(tile_size: int, rng: np.random.Generator, porosity_bias: float, count: int = 18) -> list[WangTile]:
    from scipy.ndimage import gaussian_filter

    tiles: list[WangTile] = []
    slices = _wang_edge_slices(tile_size)
    for tile_id in range(count):
        edges = tuple(int(v) for v in rng.integers(0, 2, size=6))
        field = rng.random((tile_size, tile_size, tile_size), dtype=np.float32)
        field = gaussian_filter(field, sigma=max(tile_size / 5.0, 0.75), mode="wrap")
        field[slices["core"]] += rng.uniform(-0.15, 0.15)
        for edge_index, edge_name in enumerate(("xm", "xp", "ym", "yp", "zm", "zp")):
            field[slices[edge_name]] += 0.35 if edges[edge_index] else -0.35
        threshold = np.quantile(field, np.clip(0.52 + porosity_bias, 0.08, 0.92))
        tiles.append(WangTile(tile_id=tile_id, edges=edges, volume=(field >= threshold)))
    return tiles


class WangTileGenerator(AdvancedPorousGenerator):
    key = "Wang Tile"
    display_name = "Wang Tile"
    summary = "Stochastic tile-assembly based porous generator."
    preview_hint = "Preview colors the mesh with the assembled tile occupancy field."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("tile_size", "Tile Size", 6, "vox"),
            AdvancedPorousParameter("grid_tile_count", "Grid Tile Count", 4, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("porosity_bias", "Porosity Bias", 0.0, ""),
        )

    def generate(self, values: dict[str, Any]) -> AdvancedPorousModel:
        from scipy.ndimage import gaussian_filter

        t0 = perf_counter()
        rng = np.random.default_rng(int(values.get("random_seed", 42)))
        preview = self._preview_mode(values)
        tile_size = max(3, int(round(values.get("tile_size", 6))))
        tile_count = max(2, int(round(values.get("grid_tile_count", 4))))
        if preview:
            tile_count = max(2, min(tile_count, 3))
        porosity_bias = float(values.get("porosity_bias", 0.0))
        tiles = _build_wang_tile_library(tile_size, rng, porosity_bias)

        placed: list[list[list[WangTile | None]]] = [[[None for _ in range(tile_count)] for _ in range(tile_count)] for _ in range(tile_count)]
        for ix in range(tile_count):
            for iy in range(tile_count):
                for iz in range(tile_count):
                    candidates = []
                    for tile in tiles:
                        if ix > 0 and placed[ix - 1][iy][iz] is not None and placed[ix - 1][iy][iz].edges[1] != tile.edges[0]:
                            continue
                        if iy > 0 and placed[ix][iy - 1][iz] is not None and placed[ix][iy - 1][iz].edges[3] != tile.edges[2]:
                            continue
                        if iz > 0 and placed[ix][iy][iz - 1] is not None and placed[ix][iy][iz - 1].edges[5] != tile.edges[4]:
                            continue
                        candidates.append(tile)
                    if not candidates:
                        candidates = tiles

                    # Reduce obvious repetition by slightly penalizing the same tile as immediate neighbors.
                    scores = []
                    for tile in candidates:
                        score = rng.random()
                        if ix > 0 and placed[ix - 1][iy][iz] is not None and placed[ix - 1][iy][iz].tile_id == tile.tile_id:
                            score -= 0.25
                        if iy > 0 and placed[ix][iy - 1][iz] is not None and placed[ix][iy - 1][iz].tile_id == tile.tile_id:
                            score -= 0.25
                        if iz > 0 and placed[ix][iy][iz - 1] is not None and placed[ix][iy][iz - 1].tile_id == tile.tile_id:
                            score -= 0.25
                        scores.append(score)
                    placed[ix][iy][iz] = candidates[int(np.argmax(scores))]

        volume = np.zeros((tile_count * tile_size, tile_count * tile_size, tile_count * tile_size), dtype=bool)
        for ix in range(tile_count):
            for iy in range(tile_count):
                for iz in range(tile_count):
                    tile = placed[ix][iy][iz]
                    xs = slice(ix * tile_size, (ix + 1) * tile_size)
                    ys = slice(iy * tile_size, (iy + 1) * tile_size)
                    zs = slice(iz * tile_size, (iz + 1) * tile_size)
                    volume[xs, ys, zs] = tile.volume

        # TODO: replace this simple tile library with curated microstructure tiles and richer edge-color grammars.
        field = gaussian_filter(volume.astype(np.float32), sigma=max(tile_size / 7.0, 0.6), mode="nearest")
        lengths = (
            float(values.get("length", 10.0)),
            float(values.get("width", 10.0)),
            float(values.get("height", 10.0)),
        )
        real_x, real_y, real_z = _real_coordinate_grids(volume.shape, lengths)
        mask = _boundary_mask(real_x, real_y, real_z, lengths, str(values.get("boundary", "Cuboid")), float(values.get("radius", 1.0)))
        bias_density = float(np.clip(values.get("density", 30.0) / 100.0 + porosity_bias * 0.15, 0.05, 0.95))
        binary, _ = _binary_from_volume_fraction(field, mask, bias_density)
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            f"Wang tile prototype generated | tile={tile_size} | grid={tile_count}^3",
            visualization_field=_normalize_field(field),
            visualization_label="Tile Occupancy Field",
            profile={"field": perf_counter() - t0, "total": perf_counter() - t0},
        )


def _void_pore_size_proxy(binary: np.ndarray) -> float:
    from scipy.ndimage import distance_transform_edt

    void = ~binary
    if not np.any(void):
        return 0.0
    distances = distance_transform_edt(void)
    return float(2.0 * np.mean(distances[void]))


def _reconstruction_objective(binary: np.ndarray, target_porosity: float, target_pore_size: float) -> float:
    porosity = 1.0 - float(np.mean(binary))
    pore_proxy = _void_pore_size_proxy(binary)
    porosity_error = abs(porosity - target_porosity)
    pore_error = abs(pore_proxy - target_pore_size) / max(target_pore_size, 1.0)
    return porosity_error + 0.35 * pore_error


class StochasticReconstructionGenerator(AdvancedPorousGenerator):
    key = "Stochastic Reconstruction"
    display_name = "Stochastic Reconstruction"
    summary = "Iterative stochastic binary-volume reconstruction prototype."
    preview_hint = "Preview colors the mesh with a smoothed reconstruction field."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 24, "vox"),
            AdvancedPorousParameter("target_porosity", "Target Porosity", 70, "%"),
            AdvancedPorousParameter("target_pore_size", "Target Pore Size", 3.0, "vox"),
            AdvancedPorousParameter("iteration_count", "Iterations", 60, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
        )

    def generate(self, values: dict[str, Any]) -> AdvancedPorousModel:
        from scipy.ndimage import gaussian_filter

        t0 = perf_counter()
        preview = self._preview_mode(values)
        rng = np.random.default_rng(int(values.get("random_seed", 42)))
        lengths = (
            float(values.get("length", 10.0)),
            float(values.get("width", 10.0)),
            float(values.get("height", 10.0)),
        )
        shape = _scaled_shape(lengths, self._base_resolution(values, 20 if preview else 24))
        target_porosity = float(np.clip(values.get("target_porosity", 70.0), 5.0, 95.0)) / 100.0
        target_pore_size = float(max(values.get("target_pore_size", 3.0), 0.5))
        iterations = int(max(4, round(values.get("iteration_count", 60))))
        if preview:
            iterations = max(8, iterations // 2)

        binary = rng.random(shape) >= target_porosity
        best_obj = _reconstruction_objective(binary, target_porosity, target_pore_size)
        batch = max(12, int(np.prod(shape) * 0.002))
        for _ in range(iterations):
            proposal = binary.copy()
            idx = np.column_stack([rng.integers(0, shape[axis], size=batch) for axis in range(3)])
            proposal[idx[:, 0], idx[:, 1], idx[:, 2]] = ~proposal[idx[:, 0], idx[:, 1], idx[:, 2]]
            candidate_obj = _reconstruction_objective(proposal, target_porosity, target_pore_size)
            if candidate_obj <= best_obj:
                binary = proposal
                best_obj = candidate_obj

        field = gaussian_filter(binary.astype(np.float32), sigma=1.0, mode="nearest")
        lengths = (
            float(values.get("length", 10.0)),
            float(values.get("width", 10.0)),
            float(values.get("height", 10.0)),
        )
        real_x, real_y, real_z = _real_coordinate_grids(shape, lengths)
        mask = _boundary_mask(real_x, real_y, real_z, lengths, str(values.get("boundary", "Cuboid")), float(values.get("radius", 1.0)))
        binary &= mask
        binary = _force_mixed_binary(binary, mask)
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            f"Stochastic reconstruction prototype | objective={best_obj:.4f}",
            visualization_field=field,
            visualization_label="Reconstruction Field",
            profile={"field": perf_counter() - t0, "total": perf_counter() - t0},
        )


class SpinodalCahnHilliardGenerator(AdvancedPorousGenerator):
    key = "Spinodal / Cahn-Hilliard"
    display_name = "Spinodal / Cahn-Hilliard"
    summary = "3D phase-field separation prototype for bicontinuous porous geometry."
    preview_hint = "Preview colors the mesh with the phase field from an intermediate snapshot."

    def parameter_definitions(self) -> tuple[AdvancedPorousParameter, ...]:
        return (
            AdvancedPorousParameter("grid_size", "Grid Size", 26, "vox"),
            AdvancedPorousParameter("mobility", "Mobility", 1.0, ""),
            AdvancedPorousParameter("epsilon", "Epsilon", 1.0, ""),
            AdvancedPorousParameter("time_step", "dt", 0.12, ""),
            AdvancedPorousParameter("iteration_count", "Iterations", 80, ""),
            AdvancedPorousParameter("initial_noise", "Initial Noise", 0.05, ""),
            AdvancedPorousParameter("random_seed", "Random Seed", 42, ""),
            AdvancedPorousParameter("threshold", "Threshold", 0.0, ""),
        )

    def generate(self, values: dict[str, Any]) -> AdvancedPorousModel:
        t0 = perf_counter()
        preview = self._preview_mode(values)
        rng = np.random.default_rng(int(values.get("random_seed", 42)))
        lengths = (
            float(values.get("length", 10.0)),
            float(values.get("width", 10.0)),
            float(values.get("height", 10.0)),
        )
        shape = _scaled_shape(lengths, self._base_resolution(values, 22 if preview else 28))
        real_x, real_y, real_z = _real_coordinate_grids(shape, lengths)
        mask = _boundary_mask(real_x, real_y, real_z, lengths, str(values.get("boundary", "Cuboid")), float(values.get("radius", 1.0)))

        phi = float(values.get("initial_noise", 0.05)) * rng.standard_normal(shape, dtype=np.float32)
        mobility = float(values.get("mobility", 1.0))
        epsilon = float(values.get("epsilon", 1.0))
        dt = float(values.get("time_step", 0.12))
        iterations = int(max(6, round(values.get("iteration_count", 80))))
        if preview:
            iterations = max(12, iterations // 2)
        preview_field = None
        preview_mark = max(1, iterations // 2)

        # Performance-critical path:
        # `laplacian` is called twice per iteration and dominates runtime.
        # We keep it vectorized with `np.roll` so the prototype stays simple and extensible.
        def laplacian(arr: np.ndarray) -> np.ndarray:
            return (
                np.roll(arr, 1, 0) + np.roll(arr, -1, 0)
                + np.roll(arr, 1, 1) + np.roll(arr, -1, 1)
                + np.roll(arr, 1, 2) + np.roll(arr, -1, 2)
                - 6.0 * arr
            )

        for step in range(iterations):
            # This explicit Cahn-Hilliard update is intentionally compact for the first prototype.
            chemical_potential = phi ** 3 - phi - (epsilon ** 2) * laplacian(phi)
            phi += dt * mobility * laplacian(chemical_potential)
            phi = np.clip(phi, -2.5, 2.5)
            if step == preview_mark:
                preview_field = phi.copy()

        phi = _normalize_field(phi)
        binary = _binary_from_threshold(phi, mask, float(values.get("threshold", 0.0)))
        return _build_model_from_binary(
            binary,
            values,
            self.display_name,
            f"Spinodal / Cahn-Hilliard prototype | iter={iterations}",
            visualization_field=_normalize_field(preview_field if preview and preview_field is not None else phi),
            visualization_label="Phase Field",
            profile={"field": perf_counter() - t0, "total": perf_counter() - t0},
        )


ADVANCED_POROUS_GENERATORS: dict[str, AdvancedPorousGenerator] = {
    generator.key: generator
    for generator in (
        GaussianRandomFieldGenerator(),
        ReactionDiffusionGenerator(),
        WangTileGenerator(),
        StochasticReconstructionGenerator(),
        SpinodalCahnHilliardGenerator(),
    )
}

ADVANCED_POROUS_MODES: tuple[str, ...] = tuple(ADVANCED_POROUS_GENERATORS.keys())


def get_advanced_porous_generator(mode: str) -> AdvancedPorousGenerator:
    try:
        return ADVANCED_POROUS_GENERATORS[mode]
    except KeyError as exc:
        raise ValueError(f"Unknown advanced porous generator: {mode}") from exc
