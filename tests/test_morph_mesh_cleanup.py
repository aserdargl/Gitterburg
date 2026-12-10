"""Regression coverage for STL pinholes and disconnected Morph surfaces."""

import numpy as np
import pytest
import trimesh

from services.disk_mesh_validation import DiskMeshValidator
from services.export_stl import export_binary_stl, export_model_stl
from services.mesh_chunk import MeshChunk
from services.tpms_morph_field import MorphParameters
from services.tpms_morph_mesh import generate_morph, retain_morph_body


def test_stl_keeps_small_positive_area_faces_of_closed_solid(tmp_path):
    # Only the end caps are tiny: dropping them turns a closed solid into an open tube.
    mesh = trimesh.creation.box(extents=(1., 1e-6, 1e-6))
    path = tmp_path / "small-closed.stl"
    export_binary_stl(str(path), mesh.vertices, mesh.faces)
    loaded = trimesh.load_mesh(path)
    assert len(loaded.faces) == 12
    assert loaded.is_watertight and loaded.is_winding_consistent


def test_main_body_selection_uses_volume_not_triangle_count():
    main = trimesh.creation.box(bounds=[[0, 0, 0], [2, 2, 2]])
    island = trimesh.creation.icosphere(subdivisions=2, radius=.1)
    island.apply_translation([3, 1, 1])
    kept, removed = retain_morph_body(trimesh.util.concatenate((main, island)))
    assert removed == 1
    assert kept.is_watertight and kept.volume == pytest.approx(8)


def test_main_body_selection_handles_shells_touching_at_an_edge():
    main = trimesh.creation.box(bounds=[[0, 0, 0], [2, 2, 2]])
    island = trimesh.creation.box(bounds=[[2, 2, 0], [3, 3, 2]])
    mesh = trimesh.util.concatenate((main, island))
    mesh.merge_vertices()
    kept, removed = retain_morph_body(mesh)
    assert removed == 1
    assert kept.is_watertight and kept.volume == pytest.approx(8)


def test_disk_component_selection_joins_across_blocks_before_filtering(tmp_path):
    main = trimesh.creation.box(bounds=[[0, 0, 0], [2, 2, 2]])
    island = trimesh.creation.icosphere(subdivisions=1, radius=.1)
    island.apply_translation([3, 1, 1])
    chunks = []
    with DiskMeshValidator(tmp_path, (4, 3, 3), track_components=True) as validator:
        # The main body is spread across every block and locally has zero volume on some faces.
        chunks.append(validator.append(MeshChunk(island.vertices, island.faces)))
        chunks.append(validator.append(MeshChunk(np.empty((0, 3)), np.empty((0, 3), dtype=np.int32))))
        for face in main.faces:
            chunks.append(validator.append(MeshChunk(main.vertices[face], np.array([[0, 1, 2]], np.int32))))
        assert validator.finish()["connected_components"] == 2
        retained = list(validator.largest_component_chunks(chunks))
    mesh = trimesh.util.concatenate([trimesh.Trimesh(c.vertices, c.faces, process=False) for c in retained])
    mesh.merge_vertices()
    assert mesh.is_watertight and mesh.volume == pytest.approx(8)
    assert len(mesh.split()) == 1


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("density,phase", [(.2, .6), (.4, .9)])
def test_fixed_blend_retains_one_body_and_target_density_after_stl_reload(tmp_path, chunked, density, phase):
    p = MorphParameters(dimensions=(6., 6., 6.), cell=3., fixed_blend=True,
                        phase_shift=(0., 0., phase), target=density, spacing=.15)
    model = generate_morph(p, chunked_enabled=chunked,
                           block_target_points=4_000 if chunked else None)
    try:
        assert model.profile["morph_removed_components"] > 0
        path = tmp_path / "morph.stl"
        export_model_stl(str(path), model)
        mesh = trimesh.load_mesh(path)
        assert mesh.is_watertight and mesh.is_winding_consistent
        assert len(mesh.split(only_watertight=False)) == 1
        assert abs(mesh.volume / 216 - density) <= .001
        assert model.stats.solid_volume == pytest.approx(mesh.volume, rel=1e-5)
        assert model.profile["morph_quality"]["connected_components"] == 1
    finally:
        for name in ("mesh_chunks", "solid_field_store", "raw_field_store"):
            resource = getattr(model, name, None)
            if resource is not None and hasattr(resource, "close"):
                resource.close()


def test_streamed_density_is_rechecked_after_main_body_selection(monkeypatch, tmp_path):
    import services.tpms_morph_mesh as generation

    original = generation.solve_morph_thickness
    calls = []

    def initially_overestimate_target(p, sample, estimate):
        from dataclasses import replace

        calls.append(1)
        if len(calls) == 1:
            return original(replace(p, target=p.target + .02), sample, estimate)
        return original(p, sample, estimate)

    monkeypatch.setattr(generation, "solve_morph_thickness", initially_overestimate_target)
    p = MorphParameters(dimensions=(6., 6., 6.), cell=3., fixed_blend=True,
                        phase_shift=(0., 0., .6), target=.2, spacing=.2)
    model = generate_morph(p, block_target_points=4_000)
    try:
        assert len(calls) >= 2
        path = tmp_path / "density-refined.stl"
        export_model_stl(str(path), model)
        mesh = trimesh.load_mesh(path)
        assert mesh.is_watertight and len(mesh.split()) == 1
        assert abs(mesh.volume / 216 - p.target) <= .001
    finally:
        for resource in (model.mesh_chunks, model.solid_field_store, model.raw_field_store):
            resource.close()
