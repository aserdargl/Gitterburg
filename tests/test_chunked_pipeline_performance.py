"""Exact output and bounded lifetimes for the restored chunked pipeline."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import numpy as np
import pytest
import trimesh

from services.bounded_array_cache import BoundedArrayCache
from services.disk_mesh_validation import DiskMeshValidator, mesh_block_bounds
from services.mesh_chunk import MeshChunk
from services.streamed_field_cache import StreamedFieldCache


def test_exact_cache_shares_one_ram_budget_and_borrows_spills(tmp_path):
    cache = BoundedArrayCache(tmp_path, 128)
    values = np.arange(16, dtype=np.float64)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda key: cache.put(key, values.copy()), range(12)))
    assert cache.ram_bytes == 128
    assert cache.disk_bytes == 11 * 128
    arrays = [cache.get(key) for key in range(12)]
    assert sum(isinstance(array, np.memmap) for array in arrays) == 11
    for array in arrays:
        assert array.dtype == np.float64
        np.testing.assert_array_equal(array, values)
    mappings = [array._mmap for array in arrays if isinstance(array, np.memmap)]
    cache.close()
    assert all(mapping.closed for mapping in mappings)
    assert not list(tmp_path.glob("*.npy"))


def test_active_cache_evicts_old_fields_within_shared_allowance(tmp_path):
    from services.persistent_streamed_field_store import PERSISTENT_STREAMED_FIELD_STORE as old

    old.clear()
    old.configure(128)
    old.put("old", 0, np.zeros(16, np.float64), 128)
    cache = BoundedArrayCache(tmp_path, 128)
    try:
        cache.put(0, np.ones(8, np.float64))
        assert old.stored_bytes + cache.ram_bytes <= 128
        cache.put(1, np.ones(8, np.float64))
        assert old.stored_bytes + cache.ram_bytes == 128
    finally:
        cache.close()
        old.clear()


def test_streamed_cache_take_does_not_copy_windows_spills(monkeypatch, tmp_path):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    cache = StreamedFieldCache(0)
    values = np.arange(100, dtype=np.float32)
    assert cache.store(0, values)
    borrowed = cache.take(0, borrow=True).values
    assert isinstance(borrowed, np.memmap)
    np.testing.assert_array_equal(borrowed, values)
    assert cache.take(0) is None
    mapping = borrowed._mmap
    cache.close()
    assert mapping.closed
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["closed", "open", "duplicate", "reverse", "empty", "disconnected"])
def test_spatial_reduction_matches_full_global_validation(tmp_path, kind):
    mesh = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    if kind == "open":
        mesh.update_faces(np.arange(len(mesh.faces) - 1))
    elif kind == "duplicate":
        mesh = trimesh.Trimesh(mesh.vertices, np.vstack((mesh.faces, mesh.faces[:1])), process=False)
    elif kind == "reverse":
        mesh.faces[0] = mesh.faces[0][::-1]
    chunks = [MeshChunk(np.asarray(mesh.vertices), np.asarray(mesh.faces[:6])),
              MeshChunk(np.asarray(mesh.vertices), np.asarray(mesh.faces[6:]))]
    other = trimesh.creation.box(bounds=[[3, 0, 0], [4, 1, 1]])
    chunks.append(MeshChunk(np.asarray(other.vertices), np.asarray(other.faces)))
    if kind == "empty":
        chunks.insert(0, MeshChunk(np.empty((0, 3)), np.empty((0, 3), np.int32)))
    results = []
    for name, boxes in (("global", None), ("spatial", mesh_block_bounds(chunks))):
        folder = tmp_path / name
        folder.mkdir()
        with DiskMeshValidator(folder, (4, 1, 1), block_bounds=boxes) as validator:
            output = [validator.append(chunk) for chunk in chunks]
            results.append((output, validator.finish(), validator.area, validator.volume))
    for a, b in zip(results[0][0], results[1][0]):
        np.testing.assert_array_equal(a.vertices, b.vertices)
        np.testing.assert_array_equal(a.faces, b.faces)
    assert results[0][1:] == results[1][1:]


def close_model(model):
    for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
        resource = getattr(model, name, None)
        if hasattr(resource, "close"):
            resource.close()


@pytest.mark.parametrize("kind", ["tpms", "morph", "gradient", "custom"])
def test_parallel_spilled_pipeline_is_bit_identical_to_sequential_ram(monkeypatch, tmp_path, kind):
    from services import tiled_model_generation as tiled
    from services import tpms_morph_streamed as morph
    from services.model_service import generate_model
    from services.progressive_generation import ProgressiveSurfaceExtractor
    from core.surface_extraction_context import use_surface_extractor
    from services.tpms_morph_field import MorphParameters
    from services.tpms_morph_mesh import generate_morph

    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    module = morph if kind == "morph" else tiled
    models = []
    try:
        for workers, budget in ((1, 1024**2), (3, 0)):
            monkeypatch.setattr(module, "bounded_parallel_workers", lambda *args: workers)
            monkeypatch.setattr(module, "streamed_field_cache_limit_bytes", lambda: budget)
            if kind == "morph":
                model = generate_morph(MorphParameters(dimensions=(4., 4., 4.), spacing=.3,
                    cell=2., start=1., end=3.), block_target_points=2_000)
            else:
                with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 2_000)):
                    values = dict(length=4., width=4., height=4., mesh=.3, boundary="Cuboid", radius=0.,
                                  cell=2., density=30., tpms="Gyroid", lattice_family="tpms")
                    mode = "Normal"
                    if kind == "gradient":
                        mode = "Gradient"
                        values.update(gradient_mode="cell_pitch", cp_density=30., grad_x=True,
                            grad_y=False, grad_z=False, x_start=2., x_end=4.,
                            y_start=2., y_end=2., z_start=2., z_end=2.)
                    elif kind == "custom":
                        mode = "Custom Field"
                        values["custom_equation"] = "sin(X)*cos(Y)+sin(Y)*cos(Z)+sin(Z)*cos(X)"
                    model = generate_model(mode, values)
            models.append(model)
        assert models[0].stats == models[1].stats
        for a, b in zip(models[0].mesh_chunks, models[1].mesh_chunks, strict=True):
            np.testing.assert_array_equal(a.vertices, b.vertices)
            np.testing.assert_array_equal(a.faces, b.faces)
        for name in ("solid_signed_field", "visualization_field", "field_view_field"):
            np.testing.assert_array_equal(getattr(models[0], name), getattr(models[1], name))
    finally:
        for model in models:
            close_model(model)
    assert not list(tmp_path.iterdir())


def test_normal_mode_memory_guard_is_independent_of_block_target(monkeypatch):
    from services import model_service
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY

    monkeypatch.setattr(model_service, "_slab_target_voxels", lambda _: 64)
    values = dict(length=4., width=4., height=4., mesh=.4, boundary="Cuboid", radius=0.,
                  cell=2., density=30., tpms="Gyroid", lattice_family="tpms")
    model = model_service.generate_model("Normal", {**values, STREAMED_GENERATION_REQUESTED_KEY: False})
    assert len(model.faces)
    assert not model.mesh_chunks


def test_full_grid_memory_guard_respects_current_free_ram(monkeypatch):
    from types import SimpleNamespace
    from services.streaming_policy import full_grid_memory_point_limit
    from services.performance_constants import GENERATION_BYTES_PER_VOXEL_ESTIMATE, MEMORY_RESERVE_BYTES

    monkeypatch.setattr("services.performance_runtime.current_performance_settings",
                        lambda: SimpleNamespace(cache_byte_limit=1024**3))
    monkeypatch.setattr("services.system_resources.current_system_resources", lambda:
        SimpleNamespace(available_memory_bytes=MEMORY_RESERVE_BYTES + 192_000))
    assert full_grid_memory_point_limit() == 192_000 // GENERATION_BYTES_PER_VOXEL_ESTIMATE


def test_validation_workers_overlap_with_bounded_ordered_results(monkeypatch, tmp_path):
    from services import disk_mesh_validation as validation

    barrier = Barrier(3)
    measured = []
    lock = Lock()
    original = validation.measure_block
    mesh = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    chunk = MeshChunk(np.asarray(mesh.vertices), np.asarray(mesh.faces))

    def measure(*args):
        with lock:
            index = len(measured)
            measured.append(index)
        if index < 3:
            barrier.wait(timeout=10)
        return original(*args)

    monkeypatch.setattr(validation, "measure_block", measure)
    with DiskMeshValidator(tmp_path, (1, 1, 1)) as validator:
        from contextlib import closing
        with closing(validator.validated_chunks((chunk for _ in range(50)), 3)) as chunks:
            result = next(chunks)
            assert len(result.faces) == 12
            assert validator.blocks == 3
            assert len(measured) == 3
    assert len(measured) == 3


def test_disk_volume_writes_do_not_force_per_block_flush(monkeypatch, tmp_path):
    from services.disk_volume import DiskVolume

    volume = DiskVolume(tmp_path / "volume.npy", (4, 4, 4))
    def reject(*args):
        raise AssertionError("Per-block flush serializes mapped writes")
    monkeypatch.setattr(np.memmap, "flush", reject)
    values = np.arange(64, dtype=np.float32).reshape(4, 4, 4)
    volume.write((slice(None),) * 3, values)
    volume.flat_write(0, values.ravel()[:8])
    np.testing.assert_array_equal(volume.read((slice(None),) * 3), values)
    volume.close()


@pytest.mark.parametrize("variant", ["Normal", "Phased", "TransitionPhase"])
def test_morph_tight_seam_bounds_match_full_sqlite_validation(monkeypatch, variant):
    from services import tpms_morph_streamed as streamed
    from services.tpms_morph_field import MorphParameters
    from services.tpms_morph_mesh import generate_morph

    p = MorphParameters(dimensions=(4.7, 3.1, 5.2), cell=2., spacing=.3, start=1., end=4.,
                        variant=variant, match_density=False, thickness=.4)
    models = []
    try:
        models.append(generate_morph(p, block_target_points=2_000))
        original = streamed.DiskMeshValidator.__init__
        def full_sqlite(self, *args, **kwargs):
            kwargs.pop("block_bounds", None)
            original(self, *args, **kwargs)
        monkeypatch.setattr(streamed.DiskMeshValidator, "__init__", full_sqlite)
        models.append(generate_morph(p, block_target_points=2_000))
        assert models[0].stats == models[1].stats
        assert models[0].profile["morph_quality"] == models[1].profile["morph_quality"]
        for a, b in zip(models[0].mesh_chunks, models[1].mesh_chunks, strict=True):
            np.testing.assert_array_equal(a.vertices, b.vertices)
            np.testing.assert_array_equal(a.faces, b.faces)
    finally:
        for model in models:
            close_model(model)


def test_worker_handoff_uses_raw_entries_and_preserves_exact_arrays(tmp_path):
    from zipfile import ZipFile, ZIP_STORED
    from core.analysis import MeshStats
    from services.disk_mesh_chunks import DiskMeshChunks
    from services.disk_scalar_field import DiskScalarField
    from services.generated_model_npz import save_generated_model_npz, load_generated_model_npz
    from services.model_entities import GeneratedModel

    mesh = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    chunks = DiskMeshChunks()
    chunks.append(MeshChunk(np.asarray(mesh.vertices, np.float64), np.asarray(mesh.faces, np.int32)))
    field = DiskScalarField((3, 4, 5))
    values = np.arange(60, dtype=np.float32).reshape(3, 4, 5)
    field[(slice(None),) * 3] = values
    model = GeneratedModel(np.empty((0, 3)), np.empty((0, 3), np.int32), MeshStats(.3, .7, .3, 1.),
        .2, None, "field", "test", "test", {}, (0, 0, 0), (1, 1, 1), (3, 4, 5),
        mesh_chunks=chunks, solid_field_store=field)
    loaded = None
    try:
        path = tmp_path / "model.npz"
        save_generated_model_npz(model, path)
        with ZipFile(path) as archive:
            assert all(info.compress_type == ZIP_STORED for info in archive.infolist())
        loaded = load_generated_model_npz(path)
        assert loaded.stats == model.stats
        np.testing.assert_array_equal(loaded.mesh_chunks[0].vertices, mesh.vertices)
        np.testing.assert_array_equal(loaded.mesh_chunks[0].faces, mesh.faces)
        assert loaded.mesh_chunks[0].vertices.dtype == np.float64
        np.testing.assert_array_equal(loaded.solid_field_store.volume.read((slice(None),) * 3), values)
    finally:
        close_model(model)
        if loaded is not None:
            close_model(loaded)


def test_failed_worker_handoff_keeps_previous_output_and_removes_staging(monkeypatch, tmp_path):
    from core.analysis import MeshStats
    from services.disk_mesh_chunks import DiskMeshChunks
    from services.generated_model_npz import save_generated_model_npz
    from services.model_entities import GeneratedModel

    chunks = DiskMeshChunks()
    chunks.append(MeshChunk(np.zeros((3, 3)), np.array([[0, 1, 2]], np.int32)))
    model = GeneratedModel(np.empty((0, 3)), np.empty((0, 3), np.int32), MeshStats(.3, .7, .3, 1.),
        .2, None, "field", "test", "test", {}, (0, 0, 0), (1, 1, 1), (2, 2, 2), mesh_chunks=chunks)
    path = tmp_path / "model.npz"
    path.write_bytes(b"previous model")
    def failed_write(*args, **kwargs):
        raise OSError("handoff disk failure")
    monkeypatch.setattr(np, "save", failed_write)
    try:
        with pytest.raises(OSError, match="handoff disk failure"):
            save_generated_model_npz(model, path)
        assert path.read_bytes() == b"previous model"
        assert list(tmp_path.iterdir()) == [path]
    finally:
        chunks.close()


@pytest.mark.parametrize("degenerate", [False, True])
def test_stl_fast_records_match_original_filter_bytes(degenerate):
    from services.binary_stl_stream_writer import _triangle_records, _records
    from services.binary_stl_constants import BINARY_STL_MIN_NORMAL_LENGTH

    rng = np.random.default_rng(52)
    vertices = rng.normal(size=(300, 3))
    faces = np.arange(300, dtype=np.int32).reshape(-1, 3)
    if degenerate:
        faces[3] = (0, 0, 0)
    points = vertices.astype(np.float32)
    first, second, third = (points[faces[:, i]] for i in range(3))
    normals = np.cross(second - first, third - first)
    lengths = np.linalg.norm(normals, axis=1)
    valid = lengths > BINARY_STL_MIN_NORMAL_LENGTH
    expected = _records(normals[valid] / lengths[valid, None], first[valid], second[valid], third[valid])
    assert _triangle_records(vertices, faces).tobytes() == expected.tobytes()
