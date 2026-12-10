"""Memory mapping and deterministic Windows file-lifetime contracts."""

import gc
from pathlib import Path

import numpy as np
import pytest

from services.disk_mesh_chunks import DiskMeshChunks
from services.mesh_chunk import MeshChunk


def triangle():
    return MeshChunk(np.arange(9, dtype=np.float32).reshape(3, 3),
                     np.array([[0, 1, 2]], dtype=np.int32))


def test_arrays_are_readonly_mapped_and_close_removes_live_views():
    store = DiskMeshChunks()
    store.append(triangle())
    directory = Path(store._directory.name)
    assert len(list(directory.glob("*.npy"))) == 2
    chunk = store[-1]
    assert isinstance(chunk.vertices, np.memmap)
    assert isinstance(chunk.faces, np.memmap)
    assert not chunk.vertices.flags.writeable
    np.testing.assert_array_equal(chunk.vertices, triangle().vertices)
    view = np.asarray(chunk.vertices)[1:]
    mapping = chunk.vertices._mmap
    store.close()
    assert mapping.closed
    assert not directory.exists()
    store.close()
    del view, chunk


def test_sequence_and_mapping_tracking_do_not_accumulate():
    store = DiskMeshChunks()
    for _ in range(4):
        store.append(triangle())
    assert store.face_count == 4
    assert len(store[1:3]) == 2
    with pytest.raises(IndexError):
        store[4]
    for chunk in store:
        assert len(store._mappings) <= 2
        assert chunk.faces.shape == (1, 3)
    del chunk
    gc.collect()
    assert not store._mappings
    directory = Path(store._directory.name)
    del store
    gc.collect()
    assert not directory.exists()


def test_staging_spills_at_the_limit_and_reads_in_original_order():
    source = triangle()
    bytes_per_block = source.vertices.nbytes + source.faces.nbytes + 1024
    store = DiskMeshChunks(staging_bytes=bytes_per_block)
    directory = Path(store._directory.name)
    try:
        store.append(source)
        source.vertices[:] += 1.
        store.append(source)
        assert len(list(directory.glob("*.npy"))) == 2
        assert not isinstance(store[0].vertices, np.memmap)
        assert isinstance(store[1].vertices, np.memmap)
        cached, spilled = store.read_blocks()
        np.testing.assert_array_equal(cached.vertices, triangle().vertices)
        np.testing.assert_array_equal(spilled.vertices, source.vertices)
        assert not cached.vertices.flags.writeable
    finally:
        store.close()
    assert not directory.exists()


def test_owner_collection_releases_borrowed_mappings():
    store = DiskMeshChunks()
    store.append(triangle())
    chunk = store[0]
    directory = Path(store._directory.name)
    mapping = chunk.vertices._mmap
    del store
    gc.collect()
    assert mapping.closed
    assert not directory.exists()


def test_bounded_display_owns_arrays_after_mesh_store_closes():
    from types import SimpleNamespace
    import pyvista as pv
    from services.bounded_mesh_display import iter_display_mesh_parts

    store = DiskMeshChunks()
    store.append(triangle())
    borrowed = store[0]
    parts = tuple(iter_display_mesh_parts(SimpleNamespace(mesh_chunks=store)))
    assert not isinstance(parts[0].vertices, np.memmap)
    assert not isinstance(parts[0].faces, np.memmap)
    assert not np.shares_memory(parts[0].vertices, borrowed.vertices)
    assert not np.shares_memory(parts[0].faces, borrowed.faces)
    mesh = pv.PolyData.from_regular_faces(parts[0].vertices, parts[0].faces, deep=False)
    store.close()
    assert borrowed.vertices._mmap.closed
    np.testing.assert_array_equal(mesh.points, triangle().vertices)
    assert mesh.n_cells == 1
