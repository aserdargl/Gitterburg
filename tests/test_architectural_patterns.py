"""Physical and persistence coverage for roof and stone Architectural motifs."""

import numpy as np
import pyvista as pv
import pytest

from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern
from services.texture.advanced_brick_stl_applier import apply_bricks_to_stl_mesh
from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY
from services.texture.advanced_brick_visual_texture import build_advanced_brick_visual_texture
from services.texture.architectural_patterns import architectural_preview_heights, texture_periods


@pytest.mark.parametrize("kind", ["roof_tiles", "stone_wall"])
@pytest.mark.parametrize("height", [0.0, 1e-12])
def test_collapsed_clipping_fragments_are_skipped_before_subdivision(kind, height):
    from services.texture.architectural_patterns import ArchitecturalTile
    from services.texture.architectural_surface import _tile_shell

    fragment = pv.PolyData(np.array(((0., 0, 0), (1, 0, 0), (2, height, 0))), [3, 0, 1, 2])
    tile = ArchitecturalTile(np.array(((0., 0), (2, 0), (2, 1), (0, 1))), (0, 2, 0, 1))
    pattern = AdvancedBrickPattern(2, 1, 0.1, 0.5, kind)
    shell = _tile_shell(fragment, tile, pattern, np.array((1., 0, 0)), np.array((0., 1, 0)), np.zeros(3))
    assert shell.n_cells == 0
    assert shell.n_points == 0


@pytest.mark.parametrize("kind", ["roof_tiles", "stone_wall"])
def test_shells_are_closed_and_preserve_source_and_holes(kind, tmp_path):
    source = pv.Plane(i_size=8, j_size=6, i_resolution=8, j_resolution=6).triangulate()
    centers = source.cell_centers().points
    kept = np.flatnonzero((np.abs(centers[:, 0]) >= 1) | (np.abs(centers[:, 1]) >= 1))
    source = source.extract_cells(kept).extract_surface(algorithm="dataset_surface").triangulate()
    pattern = AdvancedBrickPattern(2, 1.5, 0.15, 0.5, kind)
    applied = apply_bricks_to_stl_mesh(source, set(range(source.n_cells)), pattern, AdvancedBrickAlignment())
    relief = applied.extract_cells(applied.cell_data[ADVANCED_BRICK_REGION_ARRAY] == 1).extract_surface(algorithm="dataset_surface")
    assert relief.n_open_edges == 0
    assert np.isfinite(relief.points).all()
    assert np.count_nonzero(applied.cell_data[ADVANCED_BRICK_REGION_ARRAY] == 0) == source.n_cells
    assert applied.bounds.z_max > 0.3
    assert relief.bounds.x_min >= source.bounds.x_min - 1e-6
    assert relief.bounds.x_max <= source.bounds.x_max + 1e-6
    centers = relief.cell_centers().points
    assert not np.any((np.abs(centers[:, 0]) < 0.99) & (np.abs(centers[:, 1]) < 0.99))
    path = tmp_path / f"{kind}.stl"
    relief.save(path)
    assert pv.read(path).n_open_edges == 0


@pytest.mark.parametrize("kind", ["roof_tiles", "stone_wall"])
def test_preview_repeat_matches_physical_motif(kind):
    pattern = AdvancedBrickPattern(2, 1.5, 0.15, 0.5, kind)
    u, v = np.meshgrid(np.linspace(-3, 3, 75), np.linspace(-2, 2, 61))
    width, height = texture_periods(pattern)
    base = architectural_preview_heights(u, v, pattern)
    shifted = architectural_preview_heights(u + width, v + height, pattern)
    if kind == "roof_tiles":
        assert np.allclose(base, shifted)
    else:
        assert not np.allclose(base, shifted)
    assert base.max() > 0.7 and base.min() == 0
    brick = build_advanced_brick_visual_texture(AdvancedBrickPattern(2, 1.5, 0.15, 0.5), "#C2410C")
    image = build_advanced_brick_visual_texture(pattern, "#C2410C")
    assert image.shape == brick.shape
    assert not np.array_equal(image, brick)


@pytest.mark.parametrize("kind", ["roof_tiles", "stone_wall"])
def test_patterns_follow_inclined_surface(kind):
    source = pv.Plane(i_size=4, j_size=3, direction=(0, -1, 1), i_resolution=2, j_resolution=2).triangulate()
    normal = np.array((0, -1, 1)) / np.sqrt(2)
    pattern = AdvancedBrickPattern(2, 1.5, 0.15, 0.5, kind)
    applied = apply_bricks_to_stl_mesh(source, set(range(source.n_cells)), pattern, AdvancedBrickAlignment())
    relief = applied.extract_cells(applied.cell_data[ADVANCED_BRICK_REGION_ARRAY] == 1).extract_surface(algorithm="dataset_surface")
    distance = relief.points @ normal
    assert relief.n_open_edges == 0
    assert distance.min() == pytest.approx(-0.125, abs=1e-5)
    assert 0.3 < distance.max() <= 0.50001


def test_stones_cover_every_point_without_gaps_and_joint_width_is_monotonic():
    u, v = np.meshgrid(np.linspace(-8, 8, 191), np.linspace(-5, 5, 157))
    masks = []
    for gap in (0, 0.1, 0.3):
        pattern = AdvancedBrickPattern(2, 1.5, gap, 0.5, "stone_wall")
        masks.append(architectural_preview_heights(u, v, pattern) > 0)
    assert masks[0].all()
    assert np.all(masks[2] <= masks[1])
    assert 0 < masks[2].sum() < masks[1].sum() < masks[0].sum()


def test_stone_geometry_is_independent_of_sampling_window():
    pattern = AdvancedBrickPattern(2, 1.5, 0.1, 0.5, "stone_wall")
    u, v = np.meshgrid(np.linspace(-8, 8, 81), np.linspace(-5, 5, 61))
    whole = architectural_preview_heights(u, v, pattern)
    crop = np.s_[20:40, 30:55]
    assert np.allclose(whole[crop], architectural_preview_heights(u[crop], v[crop], pattern))


def test_stone_preview_maps_the_entire_patch_without_repeating():
    from services.texture.advanced_brick_visual_preview import build_advanced_brick_visual_patches

    source = pv.Plane(i_size=16, j_size=10).triangulate()
    pattern = AdvancedBrickPattern(2, 1.5, 0, 0.5, "stone_wall")
    patch, = build_advanced_brick_visual_patches(source, set(range(source.n_cells)), pattern)
    assert patch.texture_bounds is not None
    assert np.allclose(patch.texture_coordinates.min(axis=0), 0)
    assert np.allclose(patch.texture_coordinates.max(axis=0), 1)
    left, right, bottom, top = patch.texture_bounds
    assert (right - left) * (top - bottom) == pytest.approx(source.area)


def test_zero_gap_stone_footprints_tile_actual_selected_surface():
    from services.texture.architectural_patterns import architectural_tiles
    from services.texture.architectural_surface import _clip_footprint

    plane = pv.Plane(i_size=8, j_size=6).triangulate()
    pattern = AdvancedBrickPattern(2, 1.5, 0, 0.5, "stone_wall")
    tiles = list(architectural_tiles((-4, 4, -3, 3), pattern))
    areas = [_clip_footprint(plane, tile.outline, np.array((1, 0, 0)), np.array((0, 1, 0)), np.zeros(3)).area for tile in tiles]
    assert sum(areas) == pytest.approx(plane.area, rel=1e-6)
    assert len({tile.variation for tile in tiles}) == len(tiles)
