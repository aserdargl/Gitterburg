"""Bounded generation and completed display preserve exact production geometry."""

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from services.disk_mesh_chunks import DiskMeshChunks
from services.export_stl import export_model_stl
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_mesh_parts import materialize_model_mesh
from services.model_partition_plan import build_model_partition_plan
from services.model_service import generate_model
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed
from services.streamed_mesh_geometry import surface_area
from services.streamed_partition_geometry import partition_evaluation_bounds
from services.uniform_grid_axis import UniformGridAxis


def _values(**features):
    return dict(length=6., width=6., height=6., mesh=.5, boundary="Cuboid",
                radius=0., cell=2., density=30., tpms="Gyroid", lattice_family="tpms", **features)


def _streamed(values, cancel=None):
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    return generate_model_streamed("Normal", values, context, resolution, cancel, False,
                                   slab_target_voxels=400)


@pytest.mark.parametrize("features", [
    {}, {"custom_enabled": True, "custom_equation": "sin(x)+sin(y)+sin(z)"},
    {"twist_enabled": True, "twist_components": {"z": 20.}},
    {"twist_after_generated": True, "twist_components": {"z": 20.}},
    {"sandwich_enabled": True, "sandwich_thickness": .5},
    {"boundary_layers_enabled": True, "boundary_layer_thickness": .5},
    {"thickness_control_mode": "thickness", "field_thickness": .4},
    {"tpms_morphology": "Surface"},
])
def test_feature_geometry_matches_full_grid(features):
    values = _values(**features)
    full = generate_model("Normal", dict(values))
    with patch("services.model_slab_pipeline._ordered_parallel_map", side_effect=AssertionError("unbounded batch")):
        model = _streamed(dict(values))
    assert isinstance(model.mesh_chunks, DiskMeshChunks)
    assert len(model.mesh_chunks) > 0
    materialize_model_mesh(model)
    reference_area = surface_area(full.vertices, full.faces)
    assert surface_area(model.vertices, model.faces) == pytest.approx(reference_area, rel=.08)
    assert model.profile["resolution_applied_spacing_mm"] == full.profile["resolution_applied_spacing_mm"]
    if features.get("tpms_morphology") == "Surface":
        assert model.stats.solid_volume == 0


def test_plan_keeps_halos_bounded_and_large_axes_lazy():
    values = _values()
    values.update(length=1_000_000., mesh=.001)
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    plan = build_model_partition_plan(values, context, resolution, 400)
    assert isinstance(plan.x_mm, UniformGridAxis)
    assert len(plan.x_mm) == 1_000_000_000
    assert len(plan.partitions) > 4096
    for partition in (plan.partitions[0], plan.partitions[len(plan.partitions) // 2], plan.partitions[-1]):
        bounds = partition_evaluation_bounds(plan, partition)
        assert np.prod([stop - start + 1 for start, stop in zip(bounds[::2], bounds[1::2])]) <= 400
    assert np.prod([(int(n) + plan.view_stride - 1) // plan.view_stride for n in plan.point_counts]) <= 2_000_000


def test_disk_backed_stl_export_does_not_materialize(tmp_path):
    model = _streamed(_values())
    original = model.mesh_chunks
    path = tmp_path / "exact.stl"
    with patch("services.model_mesh_parts.materialize_model_mesh", side_effect=AssertionError("full mesh")):
        export_model_stl(str(path), model)
    count = int(np.frombuffer(path.read_bytes()[80:84], dtype=np.uint32)[0])
    from services.binary_stl_constants import BINARY_STL_MIN_NORMAL_LENGTH
    expected = sum(np.count_nonzero(np.linalg.norm(np.cross(
        chunk.vertices.astype(np.float32)[chunk.faces[:, 1]] - chunk.vertices.astype(np.float32)[chunk.faces[:, 0]],
        chunk.vertices.astype(np.float32)[chunk.faces[:, 2]] - chunk.vertices.astype(np.float32)[chunk.faces[:, 0]],
    ), axis=1) > BINARY_STL_MIN_NORMAL_LENGTH) for chunk in original)
    assert count == expected
    assert model.mesh_chunks is original
    assert path.stat().st_size == 84 + count * 50


def test_cancelled_generation_removes_disk_blocks():
    stores = []
    original = DiskMeshChunks.__init__
    def capture(store):
        original(store)
        stores.append(store)
    def cancelled():
        return bool(stores) and len(stores[0]) > 0
    with patch.object(DiskMeshChunks, "__init__", capture):
        with pytest.raises(Exception, match="stopped by user"):
            _streamed(_values(), cancelled)
    assert stores
    assert not Path(stores[0]._directory.name).exists()


def test_lazy_axis_matches_float32_linspace():
    axis = UniformGridAxis(13.75, 101)
    np.testing.assert_array_equal(axis[3:97:7], np.linspace(0., 13.75, 101, dtype=np.float32)[3:97:7])


def test_completed_display_ignores_progress_budget_and_coarse_preview():
    from services.bounded_mesh_display import iter_display_mesh_parts
    model = _streamed(_values())
    source = model.mesh_chunks
    from services.mesh_chunk import MeshChunk
    model.display_mesh = MeshChunk(np.eye(3), np.array([[0, 1, 2]], np.int32))
    with patch("services.bounded_mesh_display.DISPLAY_FACE_BUDGET", 1000):
        parts = tuple(iter_display_mesh_parts(model))
    assert model.mesh_chunks is source
    assert len(parts) == len(source)
    assert sum(len(part.faces) for part in parts) == source.face_count > 1000
    for expected, actual in zip(source, parts):
        np.testing.assert_array_equal(actual.vertices, expected.vertices)
        np.testing.assert_array_equal(actual.faces, expected.faces)
    source.close()
    assert all(np.isfinite(part.vertices).all() for part in parts)


@pytest.mark.parametrize("size", [20., 100.])
def test_large_completed_display_preserves_full_generated_surface(size):
    from services.bounded_mesh_display import iter_display_mesh_parts
    from services.model_mesh_parts import iter_model_mesh_parts

    values = _values()
    values.update(length=size, width=size, height=size, cell=5., mesh=1.)
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    model = generate_model_streamed("Normal", values, context, resolution, None, False,
                                    slab_target_voxels=150_000)
    try:
        reference_faces = 0
        reference_area = 0.
        for chunk in iter_model_mesh_parts(model):
            reference_faces += len(chunk.faces)
            reference_area += surface_area(chunk.vertices, chunk.faces)
        parts = tuple(iter_display_mesh_parts(model))
        assert sum(len(part.faces) for part in parts) == reference_faces
        assert sum(surface_area(part.vertices, part.faces) for part in parts) == pytest.approx(reference_area)
        if size == 100.:
            assert isinstance(model.mesh_chunks, DiskMeshChunks)
            assert reference_faces > 200_000
            assert model.display_mesh is None
    finally:
        if isinstance(model.mesh_chunks, DiskMeshChunks):
            model.mesh_chunks.close()
