"""In-memory seam vertex and edge indexes: lookups, release, and equivalence with SQLite."""

import numpy as np
import pytest
import trimesh

from services import seam_vertex_index
from services.disk_mesh_validation import DiskMeshValidator, mesh_block_bounds
from services.mesh_chunk import MeshChunk
from services.seam_vertex_index import SeamVertexIndex


def _keys(points):
    return np.ascontiguousarray(np.asarray(points, dtype=np.float64)[:, ::-1]).astype(">f8").view(
        np.dtype((np.void, 24))).ravel()


def _sorted(points, ids):
    keys = _keys(points)
    order = np.argsort(keys)
    return keys[order], np.asarray(ids)[order], np.asarray(points, dtype=np.float64)[order]


def test_lookup_returns_stored_records_and_misses_unknown_keys():
    bounds = np.array([[[0, 0, 0], [1, 1, 1]], [[1, 0, 0], [2, 1, 1]]], dtype=np.float64)
    index = SeamVertexIndex(bounds, 1 << 20)
    points = [[1., 0.5, 0.5], [1., 0.25, 0.75], [1., 0., 0.]]
    index.add(0, *_sorted(points, [7, 8, 9]))
    query = np.array([[1., 0.25, 0.75], [1., 0.9, 0.9], [1., 0., 0.]])
    found, ids, found_points = index.lookup(_keys(query), query)
    assert found.tolist() == [True, False, True]
    assert ids[found].tolist() == [8, 9]
    np.testing.assert_array_equal(found_points[found], query[found])


def test_segments_are_released_after_their_last_overlapping_block():
    bounds = np.array([[[0, 0, 0], [1, 1, 1]], [[1, 0, 0], [2, 1, 1]], [[5, 5, 5], [6, 6, 6]]], dtype=np.float64)
    index = SeamVertexIndex(bounds, 1 << 20)
    index.add(0, *_sorted([[1., 0.5, 0.5]], [3]))
    index.release_before(1)
    assert 0 in index.segments
    index.release_before(2)
    assert index.segments == {}
    assert index.stored_bytes == 0


def _blocks():
    # Four touching boxes along X share seam vertices with each neighbor.
    chunks = []
    for offset in range(4):
        mesh = trimesh.creation.box(bounds=[[offset, 0, 0], [offset + 1, 1, 1]])
        mesh = mesh.subdivide().subdivide()
        chunks.append(MeshChunk(np.asarray(mesh.vertices), np.asarray(mesh.faces, dtype=np.int32)))
    return chunks


def _validate(folder, chunks, native):
    folder.mkdir()
    with DiskMeshValidator(folder, (4., 1., 1.), block_bounds=mesh_block_bounds(chunks),
                           exact_block_bounds=True, native_blocks=native) as validator:
        output = list(validator.validated_chunks(iter(chunks), 2))
        return output, validator.finish(), validator.area, validator.volume, validator._seam_index.spilled


@pytest.mark.parametrize("native", [False, True])
def test_spilled_index_matches_in_memory_index(tmp_path, monkeypatch, native):
    if native:
        pytest.importorskip("gitterburg_accel")
    chunks = _blocks()
    hits = []
    lookup = seam_vertex_index.SeamVertexIndex.lookup

    def counted_lookup(self, keys, rounded):
        result = lookup(self, keys, rounded)
        hits.append(int(result[0].sum()))
        return result

    monkeypatch.setattr(seam_vertex_index.SeamVertexIndex, "lookup", counted_lookup)
    in_memory = _validate(tmp_path / "memory", chunks, native)
    # Each later box welds its 5x5 shared face against the previous box.
    assert sum(hits) == 3 * 25
    original = seam_vertex_index.SeamVertexIndex.__init__
    monkeypatch.setattr(seam_vertex_index.SeamVertexIndex, "__init__",
                        lambda self, key_bounds, byte_budget: original(self, key_bounds, 0))
    spilled = _validate(tmp_path / "spilled", chunks, native)
    assert not in_memory[4] and spilled[4]
    assert in_memory[1:4] == spilled[1:4]
    for memory_chunk, spilled_chunk in zip(in_memory[0], spilled[0], strict=True):
        np.testing.assert_array_equal(memory_chunk.vertices.view(np.uint64), spilled_chunk.vertices.view(np.uint64))
        np.testing.assert_array_equal(memory_chunk.faces, spilled_chunk.faces)


def _defective_blocks():
    chunks = _blocks()
    # Open a seam face, duplicate a seam triangle and reverse another, so the
    # spatial edge counts see open, non-manifold and inconsistent incidences.
    first, second, third = chunks[0], chunks[1], chunks[2]
    on_seam = np.flatnonzero(np.all(np.isclose(first.vertices[first.faces][:, :, 0], 1.), axis=1))
    chunks[0] = MeshChunk(first.vertices, np.delete(first.faces, on_seam[:2], axis=0))
    on_seam = np.flatnonzero(np.all(np.isclose(second.vertices[second.faces][:, :, 0], 2.), axis=1))
    chunks[1] = MeshChunk(second.vertices, np.vstack((second.faces, second.faces[on_seam[:1]])))
    faces = third.faces.copy()
    on_seam = np.flatnonzero(np.all(np.isclose(third.vertices[third.faces][:, :, 0], 2.), axis=1))
    faces[on_seam[0]] = faces[on_seam[0]][::-1]
    chunks[2] = MeshChunk(third.vertices, faces)
    return chunks


def _report(folder, chunks, exact):
    folder.mkdir()
    with DiskMeshValidator(folder, (4., 1., 1.), block_bounds=mesh_block_bounds(chunks),
                           exact_block_bounds=exact) as validator:
        for chunk in chunks:
            validator.append(chunk)
        return validator.finish()


def test_seam_edge_counts_match_sql_and_spill(tmp_path, monkeypatch):
    from services import seam_edge_index

    chunks = _defective_blocks()
    reference = _report(tmp_path / "sql", chunks, False)
    in_memory = _report(tmp_path / "memory", chunks, True)
    original = seam_edge_index.SeamEdgeIndex.__init__
    monkeypatch.setattr(seam_edge_index.SeamEdgeIndex, "__init__",
                        lambda self, key_bounds, byte_budget: original(self, key_bounds, 0))
    spilled = _report(tmp_path / "spilled", chunks, True)
    assert reference["open_edges"] and reference["non_manifold_edges"]
    assert in_memory == reference == spilled


def _largest_component(folder, chunks, spatial):
    folder.mkdir()
    with DiskMeshValidator(folder, (4., 1., 1.), block_bounds=mesh_block_bounds(chunks), track_components=True,
                           exact_block_bounds=spatial, native_blocks=spatial) as validator:
        validated = list(validator.validated_chunks(iter(chunks), 2))
        report = validator.finish()
        kept = list(validator.largest_component_chunks(validated))
        return report, validator._forest is not None, kept


def test_component_tracking_in_memory_matches_sql(tmp_path):
    pytest.importorskip("gitterburg_accel")
    # Three chained boxes form one body across seams; a separate island is the
    # fourth block and must be dropped by the largest-component selection.
    island = trimesh.creation.box(bounds=[[3.5, .2, .2], [3.8, .5, .5]])
    chunks = _blocks()[:3] + [MeshChunk(np.asarray(island.vertices), np.asarray(island.faces, dtype=np.int32))]
    reference, reference_forest, reference_kept = _largest_component(tmp_path / "sql", chunks, False)
    report, forest, kept = _largest_component(tmp_path / "memory", chunks, True)
    assert not reference_forest and forest
    assert report == reference
    assert report["connected_components"] == 2
    assert [len(chunk.faces) for chunk in kept] == [len(chunk.faces) for chunk in reference_kept]
    assert len(kept[-1].faces) == 0
    for actual, expected in zip(kept, reference_kept, strict=True):
        np.testing.assert_array_equal(actual.vertices, expected.vertices)
        np.testing.assert_array_equal(actual.faces, expected.faces)


def test_native_face_topology_handles_edge_uses_beyond_one_word():
    pytest.importorskip("gitterburg_accel")
    from services.mesh_block_topology import _RUST_MESH, _local_topology

    # Directed edge uses pack two vertex indices, the face index and a
    # direction bit. Vertex indices near 2**31 overflow one 64-bit word even for
    # a small grid (blocks above about 2.5M faces do the same), so the two-word
    # path must run and still match the NumPy reference.
    n = 40
    index = (np.arange((n + 1) * (n + 1), dtype=np.int64).reshape(n + 1, n + 1) + 2**31 - 2000).astype(np.int32)
    a, b, c, d = index[:-1, :-1].ravel(), index[:-1, 1:].ravel(), index[1:, 1:].ravel(), index[1:, :-1].ravel()
    faces = np.ascontiguousarray(np.concatenate((np.column_stack((a, b, c)), np.column_stack((a, c, d)))))
    # One detached triangle is a second component; one duplicate face makes an
    # edge with more than two uses and a nonzero direction balance.
    faces[0] = (index[-1, -1], index[0, 0], index[0, 1])
    faces = np.ascontiguousarray(np.vstack((faces, faces[5:6])))
    native = _RUST_MESH.mesh_block_face_topology(faces)
    assert native is not None
    reference = _local_topology(faces, native=False)
    for actual, expected in zip(native[:4], reference[:4], strict=True):
        np.testing.assert_array_equal(np.asarray(actual), np.asarray(expected))
    assert native[4] == reference[4]
