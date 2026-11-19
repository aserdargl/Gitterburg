"""Regression coverage for complete, portable, independent object transfers."""

from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pyvista as pv

from services.geometry_export_source import export_geometry_sources
from services.mesh_chunk import MeshChunk
from services.workspace_objects import (
    WorkspaceObjectLibrary, capture_product_surface, freeze_product_source, object_surface, snapshot_surface,
)


def test_application_store_roundtrip_retains_geometry_arrays_and_independent_copies(tmp_path: Path):
    mesh = pv.Cube(center=(12, 4, 8)).triangulate()
    mesh.cell_data["regions"] = np.arange(mesh.n_cells)
    path = tmp_path / "objects.sqlite3"
    library = WorkspaceObjectLibrary(path)
    record = snapshot_surface(mesh, "Box", "Normal", {"length": 1}).value
    library.add(record)
    restored = WorkspaceObjectLibrary(path)
    assert restored.entries() == [(record.identifier, "Box")]
    opened = object_surface(restored.get(record.identifier)).value
    np.testing.assert_array_equal(opened.points, mesh.points)
    np.testing.assert_array_equal(opened.cell_data["regions"], mesh.cell_data["regions"])
    opened.points += 20
    np.testing.assert_array_equal(object_surface(restored.get(record.identifier)).value.points, mesh.points)


def test_all_chunks_are_transferred_without_mutating_generator():
    first = pv.Cube().triangulate()
    second = pv.Cube(center=(5, 0, 0)).triangulate()
    chunks = tuple(MeshChunk(m.points.copy(), m.faces.reshape(-1, 4)[:, 1:].copy()) for m in (first, second))
    model = SimpleNamespace(mesh_chunks=chunks, vertices=np.empty((0, 3)), faces=np.empty((0, 3)), profile={})
    surface = capture_product_surface(model, first)
    assert surface.n_cells == first.n_cells + second.n_cells
    assert model.mesh_chunks is chunks
    assert model.vertices.shape == (0, 3)
    assert surface.bounds[1] == second.bounds[1]


def test_texture_preview_is_excluded_and_applied_mesh_is_used():
    committed = pv.Cube().triangulate()
    preview = pv.Sphere()
    model, mesh = export_geometry_sources(object(), preview, "Texture Studio", committed)
    np.testing.assert_array_equal(capture_product_surface(model, mesh).points, committed.points)
    model, mesh = export_geometry_sources(object(), committed, "Texture Studio")
    assert model is None
    assert mesh is committed


def test_legacy_projects_merge_once_and_do_not_resurrect_deleted_objects(tmp_path):
    path = tmp_path / "objects.sqlite3"
    library = WorkspaceObjectLibrary(path)
    mesh = pv.Cube().triangulate()
    saved = library.add(snapshot_surface(mesh, "Box", "Normal", {}).value)
    legacy = snapshot_surface(mesh, "Box", "Normal", {}).value
    state = [asdict(legacy)]
    assert not library.merge_legacy([*state, {"name": "broken"}]).is_success
    assert library.entries() == [(saved.identifier, "Box")]
    assert library.merge_legacy(state).is_success
    assert library.merge_legacy(state).is_success
    assert library.merge_legacy([]).is_success
    assert library.entries() == [(saved.identifier, "Box"), (legacy.identifier, "Box-02")]
    assert library.remove(legacy.identifier) == "Box-02"
    reopened = WorkspaceObjectLibrary(path)
    assert reopened.merge_legacy(state).is_success
    assert reopened.get(legacy.identifier) is None
    assert reopened.entries() == [(saved.identifier, "Box")]


def test_empty_surface_and_unsupported_target_report_failure():
    assert not snapshot_surface(pv.PolyData(), "Empty", "Normal", {}).is_success
    record = snapshot_surface(pv.Cube().triangulate(), "Box", "Normal", {}).value
    assert not object_surface(record, "CAD solid").is_success


def test_worker_input_is_detached_from_source_arrays_and_native_handles():
    mesh = pv.Cube().triangulate()
    source = SimpleNamespace(vertices=mesh.points.copy(), faces=mesh.faces.reshape(-1, 4)[:, 1:].copy(),
                             profile={}, step_native_source=object())
    frozen, _ = freeze_product_source(source, None)
    source.vertices += 5
    np.testing.assert_array_equal(frozen.vertices, mesh.points)
    assert not hasattr(frozen, "step_native_source")
