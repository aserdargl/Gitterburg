"""Global seam and topology checks agree with independently materialized meshes."""

from pathlib import Path
import sqlite3

import numpy as np
import pytest
import trimesh

from services.disk_mesh_validation import DiskMeshValidator, mesh_block_bounds
from services import disk_mesh_validation, mesh_block_topology
from services.mesh_chunk import MeshChunk
from services.mesh_block_topology import measure_block
from services.model_service_fields import GenerationCancelledError
from services.tpms_morph_mesh import validate_morph_mesh


def box(offset=0.):
    mesh = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    mesh.apply_translation([offset, 0, 0])
    return mesh


@pytest.mark.parametrize("case", ["closed", "open", "reversed_face", "duplicate_face",
                                  "disconnected", "negative_volume", "outside_bounds", "small_closed"])
@pytest.mark.parametrize("exact_block_bounds", [False, True])
def test_disk_topology_matches_materialized_report(tmp_path, case, exact_block_bounds):
    mesh = box()
    dimensions = (4., 2., 2.)
    if case == "open":
        mesh.update_faces(np.arange(len(mesh.faces) - 1))
    elif case == "reversed_face":
        mesh.faces[0] = mesh.faces[0][::-1]
    elif case == "duplicate_face":
        mesh = trimesh.Trimesh(mesh.vertices, np.vstack((mesh.faces, mesh.faces[:1])), process=False)
    elif case == "disconnected":
        mesh = trimesh.util.concatenate((mesh, box(2.)))
    elif case == "negative_volume":
        mesh.invert()
    elif case == "outside_bounds":
        dimensions = (.5, .5, .5)
    elif case == "small_closed":
        mesh.apply_scale(1e-8)
    expected = validate_morph_mesh(mesh, dimensions)
    if case == "duplicate_face":
        # Count physical edge-connected components, including invalid edges.
        # Trimesh's face_adjacency deliberately excludes non-manifold edges.
        expected["connected_components"] = 1
    # Every face is a separate block: all edge sharing crosses blocks.
    chunks = [MeshChunk(mesh.vertices[face], np.array([[0, 1, 2]], np.int32)) for face in mesh.faces]
    bounds = mesh_block_bounds(chunks) if exact_block_bounds else None
    with DiskMeshValidator(tmp_path, dimensions, block_bounds=bounds,
                           exact_block_bounds=exact_block_bounds) as validator:
        for chunk in chunks:
            validator.append(chunk)
        report = validator.finish()
        assert validator.volume == pytest.approx(mesh.volume, abs=1e-12)
        assert validator.area == pytest.approx(mesh.area, abs=1e-12)
        assert validator.triangle_count == len(mesh.faces)
    assert report == expected
    if case == "small_closed":
        assert report["valid"]
        assert report["degenerate_triangles"] == 0


def test_topology_counts_collinear_faces_but_preserves_tiny_positive_areas():
    vertices = np.array([[0., 0., 0.], [1e-8, 0., 0.], [0., 1e-8, 0.], [2e-8, 0., 0.]])
    faces = np.array([[0, 1, 2], [0, 1, 3]], dtype=np.int32)
    data = vertices, faces, np.arange(len(vertices)), np.ones(len(vertices), dtype=bool)

    _, areas, degenerate, _ = measure_block(data, None, 1)
    mesh = trimesh.Trimesh(vertices, faces, process=False)

    assert 0 < areas[0] < 1e-14
    assert areas[1] == 0
    assert degenerate == validate_morph_mesh(mesh, (1., 1., 1.))["degenerate_triangles"] == 1


def test_welded_blocks_use_identical_original_seam_coordinates(tmp_path):
    mesh = box()
    output = []
    with DiskMeshValidator(tmp_path, (1., 1., 1.)) as validator:
        for index, face in enumerate(mesh.faces):
            vertices = mesh.vertices[face].copy()
            if index:
                vertices += 1e-14
            output.append(validator.append(MeshChunk(vertices, np.array([[0, 1, 2]], np.int32))))
        assert validator.finish()["valid"]
    # Exact coordinate equality is sufficient to stitch the independent blocks.
    vertices = np.concatenate([chunk.vertices for chunk in output])
    faces = np.concatenate([chunk.faces + 3 * i for i, chunk in enumerate(output)])
    welded = trimesh.Trimesh(vertices, faces, process=True)
    assert welded.is_watertight and welded.is_winding_consistent


@pytest.mark.parametrize("case", ["closed", "open", "nonmanifold", "reversed_face"])
def test_directional_weld_preserves_first_coordinate_and_global_topology(tmp_path, case):
    mesh = box()
    faces = mesh.faces.copy()
    if case == "open":
        faces = faces[:-1]
    elif case == "nonmanifold":
        faces = np.vstack((faces, faces[:1]))
    elif case == "reversed_face":
        faces[0] = faces[0, ::-1]
    chunks = []
    for index, face in enumerate(faces):
        vertices = mesh.vertices[face].copy()
        vertices[vertices == 0.] = -0.
        if index:
            vertices += 2e-14
        chunks.append(MeshChunk(vertices, np.array([[0, 1, 2]], np.int32)))
    chunks.insert(4, MeshChunk(np.empty((0, 3)), np.empty((0, 3), dtype=np.int32)))
    bounds = mesh_block_bounds(chunks)
    results = []
    for exact in (False, True):
        folder = tmp_path / str(exact)
        folder.mkdir()
        with DiskMeshValidator(folder, (1., 1., 1.), block_bounds=bounds, exact_block_bounds=exact) as validator:
            welded = [validator.append(chunk) for chunk in chunks]
            results.append((welded, validator.finish(), validator.area, validator.volume))

    assert results[0][1:] == results[1][1:]
    assert results[1][1]["valid"] == (case == "closed")
    for reference, actual in zip(results[0][0], results[1][0], strict=True):
        np.testing.assert_array_equal(actual.vertices.view(np.uint64), reference.vertices.view(np.uint64))
        np.testing.assert_array_equal(actual.faces, reference.faces)


def test_native_block_weld_and_topology_match_fallback(tmp_path, monkeypatch):
    from core import acceleration_settings
    import core.rust_backend as rust_backend

    native = pytest.importorskip("gitterburg_accel")
    kernels = (
        "group_mesh_block_vertices", "compact_welded_mesh_block", "mesh_block_face_topology",
        "mesh_block_seam_edge_routes",
    )
    if not all(hasattr(native, name) for name in kernels):
        pytest.skip("Rust extension lacks the block mesh kernels")
    monkeypatch.setattr(acceleration_settings, "_settings", acceleration_settings.AccelerationSettings(rust_enabled=True))
    calls = set()

    class MeasuredBackend(rust_backend.RustGridBackend):
        def _call_merge_kernel(self, name, *arguments):
            result = super()._call_merge_kernel(name, *arguments)
            if result is not None:
                calls.add(name)
            return result

    monkeypatch.setattr(disk_mesh_validation, "_RUST_MESH", MeasuredBackend())
    monkeypatch.setattr(mesh_block_topology, "_RUST_MESH", MeasuredBackend())
    mesh = box()
    # A repeated rounded key collapses a face. A repeated face exposes the
    # non-manifold edge and component handling across separate blocks.
    vertices = np.vstack((mesh.vertices, mesh.vertices[0] + 1e-14))
    faces = np.vstack((mesh.faces[:6], [0, 1, len(vertices) - 1])).astype(np.int32)
    chunks = [MeshChunk(vertices, faces),
              MeshChunk(mesh.vertices + 1e-14, mesh.faces[6:]),
              MeshChunk(mesh.vertices, mesh.faces[:1])]
    bounds = mesh_block_bounds(chunks)

    def validate(use_native):
        folder = tmp_path / str(use_native)
        folder.mkdir()
        with DiskMeshValidator(folder, (1., 1., 1.), block_bounds=bounds,
                               exact_block_bounds=True, native_blocks=use_native) as validator:
            output = [validator.append(chunk) for chunk in chunks]
            return output, validator.finish(), validator.area, validator.volume

    expected = validate(False)
    actual = validate(True)
    assert set(kernels) <= calls
    assert actual[1:] == expected[1:]
    assert actual[1]["non_manifold_edges"] == 3
    for welded, reference in zip(actual[0], expected[0], strict=True):
        np.testing.assert_array_equal(welded.vertices.view(np.uint64), reference.vertices.view(np.uint64))
        np.testing.assert_array_equal(welded.faces, reference.faces)


def test_edges_with_endpoints_in_different_neighbor_boxes_stay_local(tmp_path):
    triangles = (
        [[0., 0., 0.], [0., -1., 0.], [0., -1., 1.]],
        [[0., 0., 0.], [2., 0., 0.], [1., 2., 0.]],
        [[2., 0., 0.], [2., -1., 0.], [2., -1., 1.]],
    )
    chunks = [MeshChunk(np.asarray(triangle), np.array([[0, 1, 2]], np.int32)) for triangle in triangles]
    with DiskMeshValidator(tmp_path, (2., 2., 1.), bounds_min=(0., -1., 0.), block_bounds=mesh_block_bounds(chunks),
                           exact_block_bounds=True) as validator:
        for chunk in chunks:
            validator.append(chunk)
        assert validator.connection.execute("SELECT count(*) FROM edges").fetchone() == (0,)
        topology = validator.finish()
    assert topology["open_edges"] == 9
    assert topology["connected_components"] == 3


def test_sql_edge_counts_support_cancellation_and_clear_handler(tmp_path):
    checks = 0

    def cancel():
        nonlocal checks
        checks += 1
        return checks >= 2

    with DiskMeshValidator(tmp_path, (1., 1., 1.), cancel) as validator:
        validator.connection.executemany("INSERT INTO edges VALUES (?,0,1,0,0)", ((i,) for i in range(12_000)))
        with pytest.raises(GenerationCancelledError):
            validator.finish()
        validator.cancel_check = None
        assert validator.finish()["open_edges"] == 12_000


@pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 35, 0), reason="SQLite RETURNING unavailable")
def test_batched_weld_matches_staged_weld_bit_for_bit(tmp_path, monkeypatch):
    mesh = box()
    # Repeated seam keys have distinct original coordinates within weld precision.
    vertices = mesh.vertices.copy()
    vertices[vertices == 0.] = -0.
    adjacent = box(1.)
    chunks = [MeshChunk(vertices, mesh.faces[:6]),
              MeshChunk(vertices + 1e-14, mesh.faces[6:]),
              # A single SQL batch includes both existing seam keys and new vertices.
              MeshChunk(adjacent.vertices + 1e-14, adjacent.faces)]

    def validate(path, parameter_limit=None):
        path.mkdir()
        with DiskMeshValidator(path, (2., 1., 1.), block_bounds=mesh_block_bounds(chunks)) as validator:
            if parameter_limit is not None:
                validator.connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, parameter_limit)
            output = [validator.append(chunk) for chunk in chunks]
            return output, validator.finish(), validator.area, validator.volume

    batched = validate(tmp_path / "batched", parameter_limit=15)
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 34, 0))
    staged = validate(tmp_path / "staged")

    assert batched[1:] == staged[1:]
    for actual, expected in zip(batched[0], staged[0], strict=True):
        np.testing.assert_array_equal(actual.vertices.view(np.uint64), expected.vertices.view(np.uint64))
        np.testing.assert_array_equal(actual.faces, expected.faces)


def test_close_distinct_surfaces_are_not_collapsed(tmp_path):
    with DiskMeshValidator(tmp_path, (3., 1., 1.)) as validator:
        for mesh in (box(), box(1. + 1e-8)):
            validator.append(MeshChunk(mesh.vertices, mesh.faces))
        quality = validator.finish()
        assert quality["valid"]
        assert quality["connected_components"] == 2


def test_component_forest_and_edge_tables_stay_on_disk(tmp_path):
    with DiskMeshValidator(tmp_path, (1000., 1., 1.)) as validator:
        for offset in range(100):
            mesh = box(2. * offset)
            validator.append(MeshChunk(mesh.vertices, mesh.faces))
        assert validator.finish()["connected_components"] == 100
        assert validator.connection.execute("PRAGMA mmap_size").fetchone()[0] == 0
        assert validator.connection.execute("PRAGMA temp_store").fetchone()[0] == 1
        assert validator.connection.execute("PRAGMA cache_size").fetchone()[0] == -8192
        assert validator.connection.execute("SELECT count(*) FROM parents").fetchone()[0] == 100
    assert (Path(tmp_path) / "topology.sqlite").stat().st_size > 0
