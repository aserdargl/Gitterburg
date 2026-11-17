"""Global seam and topology checks agree with independently materialized meshes."""

from pathlib import Path

import numpy as np
import pytest
import trimesh

from services.disk_mesh_validation import DiskMeshValidator
from services.mesh_chunk import MeshChunk
from services.tpms_morph_mesh import validate_morph_mesh


def box(offset=0.):
    mesh = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    mesh.apply_translation([offset, 0, 0])
    return mesh


@pytest.mark.parametrize("case", ["closed", "open", "reversed_face", "duplicate_face",
                                  "disconnected", "negative_volume", "outside_bounds"])
def test_disk_topology_matches_materialized_report(tmp_path, case):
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
    expected = validate_morph_mesh(mesh, dimensions)
    if case == "duplicate_face":
        # Count physical edge-connected components, including invalid edges.
        # Trimesh's face_adjacency deliberately excludes non-manifold edges.
        expected["connected_components"] = 1
    with DiskMeshValidator(tmp_path, dimensions) as validator:
        # Every face is a separate block: all edge sharing crosses blocks.
        for face in mesh.faces:
            validator.append(MeshChunk(mesh.vertices[face], np.array([[0, 1, 2]], np.int32)))
        report = validator.finish()
        assert validator.volume == pytest.approx(mesh.volume, abs=1e-12)
        assert validator.area == pytest.approx(mesh.area, abs=1e-12)
        assert validator.triangle_count == len(mesh.faces)
    assert report == expected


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
