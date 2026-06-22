from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable, cast

import numpy as np

from services.advanced_porous_field_result import AdvancedPorousBinaryField
from services.advanced_porous_wang_tile_constants import (
    BOUNDARY_KEY,
    CORE_SLICE_KEY,
    DEFAULT_BOUNDARY,
    DEFAULT_DENSITY,
    DEFAULT_GRID_TILE_COUNT,
    DEFAULT_LENGTH,
    DEFAULT_POROSITY_BIAS,
    DEFAULT_RADIUS,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TILE_SIZE,
    DENSITY_KEY,
    EDGE_COUNT,
    EDGE_NAMES,
    FIELD_PROFILE_KEY,
    FIELD_SMOOTHING_MODE,
    FIELD_SMOOTHING_MIN_SIGMA,
    FIELD_SMOOTHING_SIGMA_DIVISOR,
    GRID_TILE_COUNT_KEY,
    HEIGHT_KEY,
    LENGTH_KEY,
    LIBRARY_COUNT,
    LIBRARY_SMOOTHING_MODE,
    LIBRARY_SMOOTHING_MIN_SIGMA,
    LIBRARY_SMOOTHING_SIGMA_DIVISOR,
    MAX_DENSITY,
    MAX_THRESHOLD,
    MIN_DENSITY,
    MIN_GRID_TILE_COUNT,
    MIN_THRESHOLD,
    MIN_TILE_SIZE,
    POROSITY_BIAS_KEY,
    POROSITY_DENSITY_SCALE,
    PREVIEW_MAX_TILE_COUNT,
    RADIUS_KEY,
    RANDOM_SEED_KEY,
    REPETITION_PENALTY,
    THRESHOLD_BASE,
    TILE_CORE_BAND_DIVISOR,
    TILE_CORE_VARIATION,
    TILE_EDGE_BIAS,
    TILE_OCCUPANCY_LABEL,
    TILE_SIZE_KEY,
    TOTAL_PROFILE_KEY,
    WIDTH_KEY,
)

GridBuilder = Callable[
    [tuple[int, int, int], tuple[float, float, float]],
    tuple[np.ndarray, np.ndarray, np.ndarray],
]
BoundaryMaskBuilder = Callable[
    [np.ndarray, np.ndarray, np.ndarray, tuple[float, float, float], str, float],
    np.ndarray,
]
NormalizeField = Callable[[np.ndarray], np.ndarray]
VolumeFractionBinaryBuilder = Callable[[np.ndarray, np.ndarray, float], tuple[np.ndarray, float]]
SmoothField = Callable[[np.ndarray, float, str], np.ndarray]
Int6Builder = Callable[[Any], tuple[int, int, int, int, int, int]]


@dataclass(frozen=True)
class WangTile:
    """Single stochastic Wang tile with six edge labels and a binary volume."""

    tile_id: int
    edges: tuple[int, int, int, int, int, int]
    volume: np.ndarray


@dataclass(frozen=True)
class WangTileDependencies:
    """Injected helpers for Wang tile field generation."""

    int6: Int6Builder
    real_coordinate_grids: GridBuilder
    boundary_mask: BoundaryMaskBuilder
    normalize_field: NormalizeField
    binary_from_volume_fraction: VolumeFractionBinaryBuilder
    smooth_field: SmoothField


@dataclass(frozen=True)
class _WangTileSettings:
    rng: np.random.Generator
    tile_size: int
    tile_count: int
    porosity_bias: float


def generate_wang_tile_field(
    values: dict[str, Any],
    preview: bool,
    dependencies: WangTileDependencies,
) -> AdvancedPorousBinaryField:
    """Generate the Wang tile binary and visualization fields."""
    started_at = perf_counter()
    settings = _settings(values, preview)
    tiles = _build_tile_library(settings, dependencies)
    volume = _assembled_volume(settings, tiles)
    field = _smoothed_volume(volume, settings, dependencies)
    binary = _binary_field(values, settings, field, dependencies)
    visual = dependencies.normalize_field(field)
    return _result(binary, visual, settings, started_at)


def _settings(values: dict[str, Any], preview: bool) -> _WangTileSettings:
    return _WangTileSettings(
        rng=np.random.default_rng(int(values.get(RANDOM_SEED_KEY, DEFAULT_RANDOM_SEED))),
        tile_size=_tile_size(values),
        tile_count=_tile_count(values, preview),
        porosity_bias=float(values.get(POROSITY_BIAS_KEY, DEFAULT_POROSITY_BIAS)),
    )


def _tile_size(values: dict[str, Any]) -> int:
    return max(MIN_TILE_SIZE, int(round(values.get(TILE_SIZE_KEY, DEFAULT_TILE_SIZE))))


def _tile_count(values: dict[str, Any], preview: bool) -> int:
    tile_count = max(MIN_GRID_TILE_COUNT, int(round(values.get(GRID_TILE_COUNT_KEY, DEFAULT_GRID_TILE_COUNT))))
    if preview:
        return max(MIN_GRID_TILE_COUNT, min(tile_count, PREVIEW_MAX_TILE_COUNT))
    return tile_count


def _build_tile_library(settings: _WangTileSettings, dependencies: WangTileDependencies) -> list[WangTile]:
    tiles: list[WangTile] = []
    slices = _edge_slices(settings.tile_size)
    for tile_id in range(LIBRARY_COUNT):
        tiles.append(_build_tile(tile_id, settings, dependencies, slices))
    return tiles


def _edge_slices(size: int) -> dict[str, tuple[slice, slice, slice]]:
    band = max(1, size // TILE_CORE_BAND_DIVISOR)
    return {
        "xm": (slice(0, 1), slice(None), slice(None)),
        "xp": (slice(size - 1, size), slice(None), slice(None)),
        "ym": (slice(None), slice(0, 1), slice(None)),
        "yp": (slice(None), slice(size - 1, size), slice(None)),
        "zm": (slice(None), slice(None), slice(0, 1)),
        "zp": (slice(None), slice(None), slice(size - 1, size)),
        CORE_SLICE_KEY: (slice(band, size - band), slice(band, size - band), slice(band, size - band)),
    }


def _build_tile(
    tile_id: int,
    settings: _WangTileSettings,
    dependencies: WangTileDependencies,
    slices: dict[str, tuple[slice, slice, slice]],
) -> WangTile:
    edges = dependencies.int6(settings.rng.integers(0, 2, size=EDGE_COUNT))
    field = _tile_field(settings, dependencies, slices, edges)
    threshold = np.quantile(field, np.clip(THRESHOLD_BASE + settings.porosity_bias, MIN_THRESHOLD, MAX_THRESHOLD))
    return WangTile(tile_id, edges, field >= threshold)


def _tile_field(
    settings: _WangTileSettings,
    dependencies: WangTileDependencies,
    slices: dict[str, tuple[slice, slice, slice]],
    edges: tuple[int, int, int, int, int, int],
) -> np.ndarray:
    field = settings.rng.random(_tile_shape(settings.tile_size), dtype=np.float32)
    field = dependencies.smooth_field(field, _library_sigma(settings.tile_size), LIBRARY_SMOOTHING_MODE)
    field[slices[CORE_SLICE_KEY]] += settings.rng.uniform(-TILE_CORE_VARIATION, TILE_CORE_VARIATION)
    _apply_edge_biases(field, slices, edges)
    return field


def _tile_shape(tile_size: int) -> tuple[int, int, int]:
    return (tile_size, tile_size, tile_size)


def _library_sigma(tile_size: int) -> float:
    return max(tile_size / LIBRARY_SMOOTHING_SIGMA_DIVISOR, LIBRARY_SMOOTHING_MIN_SIGMA)


def _apply_edge_biases(
    field: np.ndarray,
    slices: dict[str, tuple[slice, slice, slice]],
    edges: tuple[int, int, int, int, int, int],
) -> None:
    for edge_index, edge_name in enumerate(EDGE_NAMES):
        field[slices[edge_name]] += TILE_EDGE_BIAS if edges[edge_index] else -TILE_EDGE_BIAS


def _assembled_volume(settings: _WangTileSettings, tiles: list[WangTile]) -> np.ndarray:
    placed = _place_tiles(settings, tiles)
    volume = np.zeros(_volume_shape(settings), dtype=bool)
    for ix in range(settings.tile_count):
        for iy in range(settings.tile_count):
            for iz in range(settings.tile_count):
                _copy_tile_volume(volume, settings.tile_size, ix, iy, iz, cast(WangTile, placed[ix][iy][iz]))
    return volume


def _place_tiles(settings: _WangTileSettings, tiles: list[WangTile]) -> list[list[list[WangTile | None]]]:
    placed = _empty_tile_grid(settings.tile_count)
    for ix in range(settings.tile_count):
        for iy in range(settings.tile_count):
            for iz in range(settings.tile_count):
                placed[ix][iy][iz] = _select_tile(settings, tiles, placed, ix, iy, iz)
    return placed


def _empty_tile_grid(tile_count: int) -> list[list[list[WangTile | None]]]:
    return [[[None for _ in range(tile_count)] for _ in range(tile_count)] for _ in range(tile_count)]


def _select_tile(
    settings: _WangTileSettings,
    tiles: list[WangTile],
    placed: list[list[list[WangTile | None]]],
    ix: int,
    iy: int,
    iz: int,
) -> WangTile:
    candidates = _matching_tiles(tiles, placed, ix, iy, iz)
    candidates = candidates if candidates else tiles
    scores = [_tile_score(settings, placed, tile, ix, iy, iz) for tile in candidates]
    return candidates[int(np.argmax(scores))]


def _matching_tiles(
    tiles: list[WangTile],
    placed: list[list[list[WangTile | None]]],
    ix: int,
    iy: int,
    iz: int,
) -> list[WangTile]:
    return [tile for tile in tiles if _tile_matches_neighbors(tile, placed, ix, iy, iz)]


def _tile_matches_neighbors(
    tile: WangTile,
    placed: list[list[list[WangTile | None]]],
    ix: int,
    iy: int,
    iz: int,
) -> bool:
    x_neighbor, y_neighbor, z_neighbor = _previous_neighbors(placed, ix, iy, iz)
    return _x_edge_matches(x_neighbor, tile) and _y_edge_matches(y_neighbor, tile) and _z_edge_matches(z_neighbor, tile)


def _previous_neighbors(
    placed: list[list[list[WangTile | None]]],
    ix: int,
    iy: int,
    iz: int,
) -> tuple[WangTile | None, WangTile | None, WangTile | None]:
    return (
        placed[ix - 1][iy][iz] if ix > 0 else None,
        placed[ix][iy - 1][iz] if iy > 0 else None,
        placed[ix][iy][iz - 1] if iz > 0 else None,
    )


def _x_edge_matches(neighbor: WangTile | None, tile: WangTile) -> bool:
    return neighbor is None or neighbor.edges[1] == tile.edges[0]


def _y_edge_matches(neighbor: WangTile | None, tile: WangTile) -> bool:
    return neighbor is None or neighbor.edges[3] == tile.edges[2]


def _z_edge_matches(neighbor: WangTile | None, tile: WangTile) -> bool:
    return neighbor is None or neighbor.edges[5] == tile.edges[4]


def _tile_score(
    settings: _WangTileSettings,
    placed: list[list[list[WangTile | None]]],
    tile: WangTile,
    ix: int,
    iy: int,
    iz: int,
) -> float:
    neighbors = _previous_neighbors(placed, ix, iy, iz)
    return float(settings.rng.random()) - _repetition_penalty(tile, neighbors)


def _repetition_penalty(tile: WangTile, neighbors: tuple[WangTile | None, WangTile | None, WangTile | None]) -> float:
    return sum(REPETITION_PENALTY for neighbor in neighbors if neighbor is not None and neighbor.tile_id == tile.tile_id)


def _volume_shape(settings: _WangTileSettings) -> tuple[int, int, int]:
    size = settings.tile_count * settings.tile_size
    return (size, size, size)


def _copy_tile_volume(
    volume: np.ndarray,
    tile_size: int,
    ix: int,
    iy: int,
    iz: int,
    tile: WangTile,
) -> None:
    volume[_tile_slice(ix, tile_size), _tile_slice(iy, tile_size), _tile_slice(iz, tile_size)] = tile.volume


def _tile_slice(index: int, tile_size: int) -> slice:
    return slice(index * tile_size, (index + 1) * tile_size)


def _smoothed_volume(
    volume: np.ndarray,
    settings: _WangTileSettings,
    dependencies: WangTileDependencies,
) -> np.ndarray:
    return dependencies.smooth_field(volume.astype(np.float32), _field_sigma(settings.tile_size), FIELD_SMOOTHING_MODE)


def _field_sigma(tile_size: int) -> float:
    return max(tile_size / FIELD_SMOOTHING_SIGMA_DIVISOR, FIELD_SMOOTHING_MIN_SIGMA)


def _binary_field(
    values: dict[str, Any],
    settings: _WangTileSettings,
    field: np.ndarray,
    dependencies: WangTileDependencies,
) -> np.ndarray:
    mask = _boundary_mask(values, field.shape, dependencies)
    binary, _threshold = dependencies.binary_from_volume_fraction(field, mask, _density(values, settings))
    return binary


def _boundary_mask(values: dict[str, Any], shape: tuple[int, ...], dependencies: WangTileDependencies) -> np.ndarray:
    lengths = _lengths(values)
    real_x, real_y, real_z = dependencies.real_coordinate_grids(cast(tuple[int, int, int], shape), lengths)
    return dependencies.boundary_mask(
        real_x,
        real_y,
        real_z,
        lengths,
        str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)),
        float(values.get(RADIUS_KEY, DEFAULT_RADIUS)),
    )


def _lengths(values: dict[str, Any]) -> tuple[float, float, float]:
    return (
        float(values.get(LENGTH_KEY, DEFAULT_LENGTH)),
        float(values.get(WIDTH_KEY, DEFAULT_LENGTH)),
        float(values.get(HEIGHT_KEY, DEFAULT_LENGTH)),
    )


def _density(values: dict[str, Any], settings: _WangTileSettings) -> float:
    density = float(values.get(DENSITY_KEY, DEFAULT_DENSITY)) / 100.0
    return float(np.clip(density + settings.porosity_bias * POROSITY_DENSITY_SCALE, MIN_DENSITY, MAX_DENSITY))


def _result(
    binary: np.ndarray,
    visualization_field: np.ndarray,
    settings: _WangTileSettings,
    started_at: float,
) -> AdvancedPorousBinaryField:
    elapsed = perf_counter() - started_at
    return AdvancedPorousBinaryField(binary, visualization_field, TILE_OCCUPANCY_LABEL, _description(settings), _profile(elapsed))


def _description(settings: _WangTileSettings) -> str:
    return f"Wang tile prototype generated | tile={settings.tile_size} | grid={settings.tile_count}^3"


def _profile(elapsed: float) -> dict[str, float]:
    return {FIELD_PROFILE_KEY: elapsed, TOTAL_PROFILE_KEY: elapsed}

