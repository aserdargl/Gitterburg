"""Bounded Morph field evaluation, exact surfaces, and temporary-file lifecycle."""

from dataclasses import replace
from math import prod
from pathlib import Path

import numpy as np
import pytest

from constants import SCHWARZ_PRIMITIVE_NAME
import services.tpms_morph_streamed as streamed
from services.model_service_fields import GenerationCancelledError
from services.tpms_morph_field import MorphParameters
from services.tpms_morph_mesh import generate_morph


BASE = MorphParameters(dimensions=(4.7, 3.1, 5.2), cell=2., start=1., end=4., spacing=.3)


@pytest.mark.parametrize("shape,target", [((483, 483, 483), 250_000),
                                        ((1003, 7, 11), 2_000), ((8, 9, 10), 64)])
def test_balanced_bricks_bound_halos_without_thin_slab_explosion(shape, target):
    partitions = streamed._partitions(shape, target)
    for partition in partitions:
        sizes = [min(n, stop + 2) - max(0, start - 1)
                 for n, start, stop in zip(shape, partition.bounds[::2], partition.bounds[1::2])]
        assert prod(sizes) <= target
    if shape == (483, 483, 483):
        assert len(partitions) < 1_000


@pytest.mark.parametrize("variant", ["Normal", "Phased", "TransitionPhase"])
def test_final_mesh_reuses_prepared_phase_without_field_reevaluation(monkeypatch, variant):
    parameters = replace(BASE, variant=variant, match_density=False, thickness=.4)
    evaluate = streamed.evaluate_morph
    calls = []

    def track(*args):
        calls.append(1)
        return evaluate(*args)

    monkeypatch.setattr(streamed, "evaluate_morph", track)
    model = generate_morph(parameters, block_target_points=2_000)
    try:
        assert len(calls) == model.profile["generation_blocks"]
        axes = [(np.arange(n + 3) - 1) * length / n
                for n, length in zip((int(np.ceil(d / parameters.spacing))
                                      for d in parameters.dimensions), parameters.dimensions)]
        xyz = np.meshgrid(*axes, indexing="ij", sparse=True)
        expected = evaluate(*xyz, parameters)[3]
        actual = model.raw_field_store.volume.read(tuple(slice(None) for _ in range(3)))
        np.testing.assert_allclose(actual, np.broadcast_to(expected, actual.shape), atol=1e-7)
    finally:
        model.mesh_chunks.close()
        model.solid_field_store.close()
        model.raw_field_store.close()


@pytest.mark.parametrize("extra", [
    dict(fixed_blend=True, blend_ratio=.3, variant="Phased"),
    dict(full_transition=True, axis="X", variant="TransitionPhase", cell_2=2.7),
    dict(material_1=SCHWARZ_PRIMITIVE_NAME, phase_target=1, phase_shift=(.1, -.2, .3)),
    dict(material_1="Neovius", variant="Phased", phase_target=1),
])
def test_streamed_fields_match_full_morph_for_material_and_blend_settings(extra):
    parameters = replace(BASE, **extra, match_density=False, thickness=.4)
    full = generate_morph(parameters)
    model = generate_morph(parameters, block_target_points=2_000)
    assert model.profile["morph_quality"]["valid"]
    assert model.stats.relative_density == pytest.approx(full.stats.relative_density, abs=1e-6)
    assert model.stats.surface_area == pytest.approx(full.stats.surface_area, rel=1e-5)
    np.testing.assert_allclose(model.solid_signed_field, full.solid_signed_field, atol=2e-7)
    np.testing.assert_allclose(model.visualization_field, full.visualization_field, atol=1e-7)
    np.testing.assert_allclose(model.field_view_field, full.field_view_field, atol=1e-7)


def test_large_grid_never_evaluates_a_full_field_and_stores_only_bounded_view(monkeypatch, tmp_path):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    parameters = replace(BASE, dimensions=(20., 16., 12.), cell=4., spacing=.2,
                         match_density=False, thickness=.5)
    calls = []
    evaluate = streamed.evaluate_morph

    def bounded_evaluate(x, y, z, p):
        points = prod(np.broadcast_shapes(x.shape, y.shape, z.shape))
        assert points <= 8_000
        calls.append(points)
        return evaluate(x, y, z, p)

    monkeypatch.setattr(streamed, "evaluate_morph", bounded_evaluate)
    model = generate_morph(parameters, block_target_points=8_000)
    assert model.profile["generation_grid_points"] > 500_000
    assert len(calls) > 1
    assert model.profile["morph_peak_field_points"] == max(calls)
    assert model.profile["generation_disk_backed"]
    assert model.profile["morph_field_prepared_bytes"] > 0
    assert model.profile["morph_field_disk_bytes"] == model.profile["morph_cache_spilled_bytes"]
    assert model.solid_signed_field.size <= streamed.MORPH_FIELD_VIEW_POINT_BUDGET
    assert model.solid_signed_field.shape == model.visualization_field.shape == model.field_view_field.shape
    assert model.grid_shape == model.solid_signed_field.shape
    assert model.profile["morph_quality"]["valid"]
    assert model.vertices.size == model.faces.size == 0
    assert model.mesh_chunks.face_count > 0
    assert model.profile["morph_mesh_disk_backed"]
    assert model.profile["morph_topology_disk_backed"]
    assert all(path.name.startswith(("gitterburg-mesh-","gitterburg-scalar-field-"))
               for path in tmp_path.glob("gitterburg-*"))
    model.mesh_chunks.close()
    model.solid_field_store.close()
    model.raw_field_store.close()
    assert not list(tmp_path.glob("gitterburg-*"))


@pytest.mark.parametrize("phase", ["field", "density"])
def test_cancellation_releases_cached_fields(monkeypatch, tmp_path, phase):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    calls = []
    name = "evaluate_morph" if phase == "field" else "extract_morph_sheet"
    original = getattr(streamed, name)

    def cancel_after_two_blocks(*args, **kwargs):
        result = original(*args, **kwargs)
        calls.append(1)
        return result

    monkeypatch.setattr(streamed, name, cancel_after_two_blocks)
    with pytest.raises(GenerationCancelledError):
        generate_morph(BASE, lambda: len(calls) >= 2, block_target_points=2_000)
    assert len(calls) == 2
    assert not list(tmp_path.glob("gitterburg-*"))


@pytest.mark.parametrize("folder", ["gitterburg-morph-fields-", "gitterburg-mesh-"])
def test_disk_failure_cleans_fields_and_final_chunks(monkeypatch, tmp_path, folder):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    monkeypatch.setattr(streamed, "streamed_field_cache_limit_bytes", lambda: 0)
    save = np.save

    def fail_selected_write(path, *args, **kwargs):
        if Path(path).parent.name.startswith(folder):
            raise OSError("Morph test disk failure")
        return save(path, *args, **kwargs)

    monkeypatch.setattr(np, "save", fail_selected_write)
    with pytest.raises(OSError, match="Morph test disk failure"):
        generate_morph(BASE, block_target_points=2_000)
    assert not list(tmp_path.glob("gitterburg-*"))


def test_grid_size_does_not_enable_streaming_without_toggle(monkeypatch):
    monkeypatch.setattr("services.performance_runtime.current_generation_target_voxels", lambda: 2_000)
    monkeypatch.setattr("services.streamed_generation_settings._enabled", False)
    model = generate_morph(BASE)
    assert not model.mesh_chunks
    assert "generation_stream_scope" not in model.profile
    assert len(model.faces) > 0
    assert abs(model.stats.relative_density - BASE.target) <= .001


def test_streaming_follows_toggle_without_reporter(monkeypatch):
    monkeypatch.setattr("services.performance_runtime.current_generation_target_voxels", lambda: 2_000)
    monkeypatch.setattr("services.streamed_generation_settings._enabled", True)
    model = generate_morph(BASE)
    assert model.profile["generation_stream_scope"] == "field"
    assert model.profile["generation_blocks"] > 1
    assert abs(model.stats.relative_density - BASE.target) <= .001
    model.mesh_chunks.close()


def test_final_mesh_never_calls_global_array_weld_or_materialized_validator(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("The complete mesh must stay on disk")

    monkeypatch.setattr("core.analysis.weld_vertices", reject)
    monkeypatch.setattr("services.tpms_morph_mesh.validate_morph_mesh", reject)
    monkeypatch.setattr("services.model_mesh_parts.materialize_model_mesh", reject)
    model = generate_morph(BASE, block_target_points=2_000)
    try:
        assert not model.vertices.size and not model.faces.size
        assert model.mesh_chunks.face_count == model.profile["morph_triangle_count"] > 0
        assert model.profile["morph_quality"]["valid"]
    finally:
        model.mesh_chunks.close()


def test_failed_global_validation_closes_final_mesh_store(monkeypatch, tmp_path):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))
    monkeypatch.setattr(streamed.DiskMeshValidator, "finish", lambda self: {"valid": False})
    with pytest.raises(ValueError, match="Morph mesh validation failed"):
        generate_morph(BASE, block_target_points=2_000)
    assert not list(tmp_path.glob("gitterburg-*"))


def test_topology_disk_error_closes_all_temporary_stores(monkeypatch, tmp_path):
    monkeypatch.setenv("GITTERBURG_WORK_DIR", str(tmp_path))

    def failed_guard(*args, **kwargs):
        raise OSError("Topology test disk failure")

    monkeypatch.setattr("services.disk_mesh_validation.disk_write_guard", failed_guard)
    with pytest.raises(OSError, match="Topology test disk failure"):
        generate_morph(BASE, block_target_points=2_000)
    assert not list(tmp_path.glob("gitterburg-*"))


def test_disk_backed_model_streams_to_verified_stl(tmp_path):
    import trimesh
    from services.export_stl import export_model_stl
    from services.tpms_morph_export import _verify_export

    model = generate_morph(BASE, block_target_points=2_000)
    try:
        path = tmp_path / "morph.stl"
        export_model_stl(str(path), model)
        _verify_export(path, BASE.dimensions, model.stats.solid_volume, None)
        # An independent reload is safe for this deliberately small fixture.
        loaded = trimesh.load_mesh(path)
        assert loaded.is_watertight and loaded.is_winding_consistent
        assert loaded.volume == pytest.approx(model.stats.solid_volume, rel=1e-5)
        assert model.mesh_chunks.face_count > 0
        assert model.vertices.size == model.faces.size == 0
        path.write_bytes(path.read_bytes()[:-1])
        with pytest.raises(ValueError, match="Export verification failed"):
            _verify_export(path, BASE.dimensions, model.stats.solid_volume, None)
    finally:
        model.mesh_chunks.close()
