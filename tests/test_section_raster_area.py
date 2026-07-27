"""Regression tests for fast rasterized section-area calculation."""

from types import SimpleNamespace

import numpy as np

from services.section_raster_area import rasterized_section_area
from ui_components.render_section_mixin import RenderSectionMixin


def test_rasterized_area_matches_the_represented_cell_geometry() -> None:
    """Raster area must equal the sum of the quads formerly built for the mask."""
    values = -np.ones((3, 3), dtype=np.float32)
    grid_min = np.asarray((0.0, 0.0, 0.0), dtype=np.float32)
    grid_max = np.asarray((2.0, 4.0, 6.0), dtype=np.float32)
    assert rasterized_section_area(values, grid_min, grid_max, axis_index=2) == 8.0


def test_empty_rasterized_section_has_zero_area() -> None:
    """A slice with no non-positive cells must keep the previous zero-area semantics."""
    values = np.ones((4, 5), dtype=np.float32)
    bounds = np.asarray((0.0, 0.0, 0.0), dtype=np.float32)
    assert rasterized_section_area(values, bounds, bounds + 1.0, axis_index=0) == 0.0


def test_csa_profile_is_cached_per_model_field() -> None:
    """Repeated CSA toggles must not recompute all profile sections."""

    class ProfileHarness(RenderSectionMixin):
        def __init__(self) -> None:
            self.current_model = SimpleNamespace(
                mesh_chunks=(),
                field_view_field=np.zeros((2, 2, 2), dtype=np.float32),
                thickness_field=None,
            )
            self.calls = 0

        def _csa_area_at_z(self, _z_value: float) -> float:
            self.calls += 1
            return 1.0

    harness = ProfileHarness()
    mesh = SimpleNamespace(bounds=(0.0, 1.0, 0.0, 1.0, 0.0, 1.0))
    first = harness._csa_profile_values(mesh)
    second = harness._csa_profile_values(mesh)
    assert harness.calls == len(first[0])
    assert second is first


def test_fast_axis_slice_matches_trilinear_sampling() -> None:
    """Optimized axis slicing must preserve the previous upscale interpolation."""
    rng = np.random.default_rng(42)
    field = rng.normal(size=(5, 6, 7)).astype(np.float32)
    grid_min = np.asarray((-1.0, -2.0, -3.0), dtype=np.float32)
    grid_max = np.asarray((2.0, 3.0, 4.0), dtype=np.float32)
    for axis_index in range(3):
        plane = float(grid_min[axis_index] * 0.35 + grid_max[axis_index] * 0.65)
        fast = RenderSectionMixin._section_axis_slice_values(field, axis_index, plane, grid_min, grid_max)
        reference = RenderSectionMixin._section_sampled_slice_values(field, axis_index, plane, grid_min, grid_max)
        np.testing.assert_allclose(fast, reference, rtol=1e-5, atol=1e-6)


def test_section_clipping_plane_is_reused_between_positions() -> None:
    """Slider movement must update one plane instead of rebuilding mapper state."""

    class Mapper:
        def __init__(self) -> None:
            self.remove_calls = 0
            self.planes = []

        def RemoveAllClippingPlanes(self) -> None:
            self.remove_calls += 1
            self.planes.clear()

        def AddClippingPlane(self, plane) -> None:
            self.planes.append(plane)

    harness = RenderSectionMixin()
    mapper = Mapper()
    harness._sync_section_clipping_planes((mapper,), (0.0, 0.0, 1.0), (0.0, 0.0, 2.0))
    first_plane = mapper.planes[0]
    harness._sync_section_clipping_planes((mapper,), (0.0, 0.0, 1.0), (0.0, 0.0, 3.0))
    assert mapper.remove_calls == 1
    assert mapper.planes[0] is first_plane
    assert first_plane.GetOrigin() == (0.0, 0.0, 3.0)
