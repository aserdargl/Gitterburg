"""Global field operations and failure cleanup in the bounded production path."""

import numpy as np
import pytest

from core.surface_extraction_context import use_surface_extractor
from services.model_service import generate_model
from services.progressive_generation import ProgressiveSurfaceExtractor
from services.model_service_fields import GenerationCancelledError


BASE=dict(length=4.,width=4.,height=4.,mesh=.4,boundary="Cuboid",radius=0.,
          cell=2.,density=30.,tpms="Gyroid",lattice_family="tpms")


def close(model):
    for name in ("mesh_chunks","solid_field_store","raw_field_store","threshold_field_store"):
        store=getattr(model,name,None)
        if hasattr(store,"close"):
            store.close()


def test_chunked_standard_tpms_defaults_to_rust_contour_and_falls_back_to_vtk(monkeypatch):
    from core import acceleration_settings
    from services import partition_mesh_extractor

    native = pytest.importorskip("gitterburg_accel")
    rust_contour = getattr(native, "extract_tpms_contour", None)
    if rust_contour is None:
        pytest.skip("Rust extension lacks the TPMS contour")
    monkeypatch.setattr(acceleration_settings, "_settings", acceleration_settings.AccelerationSettings(rust_enabled=True))
    monkeypatch.setattr("services.tiled_model_generation.FIELD_BLOCK_POINTS", 400)
    calls = {"rust": 0, "vtk": 0}
    vtk_contour = partition_mesh_extractor.precise_contour_mesh

    def rust(*args):
        calls["rust"] += 1
        return rust_contour(*args)

    def reject_second_tile(*args):
        if calls["rust"] == 1:
            calls["rust"] += 1
            raise RuntimeError("Rust contour test failure")
        return rust(*args)

    def vtk(*args):
        calls["vtk"] += 1
        return vtk_contour(*args)

    monkeypatch.setattr(native, "extract_tpms_contour", rust)
    monkeypatch.setattr(partition_mesh_extractor, "precise_contour_mesh", vtk)
    fallback_volume = None
    for scenario in ("unchunked", "rust", "retry", "vtk"):
        if scenario == "retry":
            monkeypatch.setattr(native, "extract_tpms_contour", reject_second_tile)
            monkeypatch.setattr(partition_mesh_extractor, "set_rust_acceleration_warning", lambda message: None)
        if scenario == "vtk":
            monkeypatch.delattr(native, "extract_tpms_contour")
        calls.update(rust=0, vtk=0)
        reports = []
        model = generate_model("Normal", {**BASE, "streamed_generation_requested": scenario != "unchunked"},
                               mesh_chunk_reporter=reports.append)
        try:
            if scenario == "unchunked":
                assert calls == {"rust": 0, "vtk": 0}
            else:
                backend = "rust" if scenario == "rust" else "vtk"
                assert calls[backend] == model.profile["generation_blocks"] > 1
                assert model.profile["mesh_topology"]["open_edges"] == 0
                if scenario == "retry":
                    assert calls["rust"] >= 2
                    assert len(reports) == model.profile["generation_blocks"]
                    fallback_volume = model.profile["mesh_volume"]
                else:
                    assert sum(calls.values()) == calls[backend]
                if scenario == "vtk":
                    assert model.profile["mesh_volume"] == fallback_volume
        finally:
            close(model)


@pytest.mark.parametrize("mode,extra", [
    ("Normal", {}),
    ("Normal", {"tpms_morphology": "Solid", "tpms_solid_phase": "Phase A"}),
    ("Normal", {"tpms_morphology": "Solid", "tpms_solid_phase": "Phase B"}),
    ("Gradient", {"grad_x": True, "x_start": 20., "x_end": 45.}),
    ("Gradient", {"grad_x": True, "x_start": 20., "x_middle": 30., "x_end": 45.,
                  "grad_y": True, "y_start": 40., "y_end": 25.,
                  "tpms_morphology": "Solid", "tpms_solid_phase": "Phase B"}),
])
def test_native_tpms_tile_combines_one_call_per_partition(monkeypatch, mode, extra):
    from core import acceleration_settings
    from services import tiled_model_generation

    native = pytest.importorskip("gitterburg_accel")
    generate_tile = getattr(native, "generate_tpms_tile", None)
    if generate_tile is None or (mode == "Gradient" and not getattr(native, "TPMS_TILE_PER_VOXEL_THRESHOLDS", False)):
        pytest.skip("Rust extension lacks the TPMS tile generator")
    monkeypatch.setattr(acceleration_settings, "_settings", acceleration_settings.AccelerationSettings(rust_enabled=True))
    calls = 0

    def fused(*args):
        nonlocal calls
        calls += 1
        if mode == "Gradient":
            assert args[3].ndim == 3
        return generate_tile(*args)

    def generate(backend):
        monkeypatch.setattr(tiled_model_generation._RUST_TPMS, "tpms_tile_generator", lambda *, varying: backend)
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            return generate_model(mode, {**BASE, **extra})

    expected = generate(None)
    actual = None
    try:
        actual = generate(fused)
        assert calls == actual.profile["generation_blocks"] > 1
        assert actual.profile["mesh_topology"] == expected.profile["mesh_topology"]
        assert actual.profile["mesh_volume"] == expected.profile["mesh_volume"]
        np.testing.assert_array_equal(actual.solid_signed_field, expected.solid_signed_field)
        np.testing.assert_array_equal(actual.thickness_field, expected.thickness_field)
        for reference, result in zip(expected.mesh_chunks, actual.mesh_chunks, strict=True):
            np.testing.assert_array_equal(result.vertices.view(np.uint64), reference.vertices.view(np.uint64))
            np.testing.assert_array_equal(result.faces, reference.faces)
    finally:
        close(expected)
        if actual is not None:
            close(actual)


@pytest.mark.parametrize("mode,arrangement,method", [
    ("Fusion", "stacked", "smoothstep"),
    ("Nested", "nested", "periodic"),
])
def test_native_fusion_tile_preserves_fields_and_mesh(monkeypatch, mode, arrangement, method):
    from core import acceleration_settings
    from core.rust_backend import RustGridBackend

    native = pytest.importorskip("gitterburg_accel")
    if not hasattr(native, "finish_fusion_tile"):
        pytest.skip("Rust extension lacks the Fusion tile kernels")
    monkeypatch.setattr(acceleration_settings, "_settings", acceleration_settings.AccelerationSettings(rust_enabled=True))
    calls = []
    kernel = RustGridBackend._call_merge_kernel

    def measure(self, name, *arguments):
        result = kernel(self, name, *arguments)
        if result is not None:
            calls.append(name)
        return result

    def finish(*arguments):
        result = native.finish_fusion_tile(*arguments)
        calls.append("finish_fusion_tile")
        return result

    volume = dict(family="tpms", cell=2., length_x=4., width_y=4., height=2.,
                  center_x=2., center_y=2., center_z=0., volume_shape="Box")
    structures = [dict(volume, name="Gyroid", tpms="Gyroid", density=30.),
                  dict(volume, name="Primitive", tpms="S. Primitive", density=35.)]
    values = dict(BASE, structures=structures, merge_regions=[{"method": method}],
                  lattice_family="fusion", compute_backend="cpu", core_layers_enabled=True,
                  core_layer_coordinates_enabled=False, fusion_arrangement=arrangement)
    monkeypatch.setattr(RustGridBackend, "_call_merge_kernel", measure)

    def generate(backend):
        monkeypatch.setattr(RustGridBackend, "fusion_tile_generator", lambda self: backend)
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            return generate_model(mode, dict(values))

    expected = generate(None)
    actual = None
    try:
        actual = generate(finish)
        blocks = actual.profile["generation_blocks"]
        assert blocks > 1
        for name in ("interpolate_fusion_fields", "mask_fusion_fields", "finish_fusion_tile"):
            assert calls.count(name) == blocks
        assert calls.count("fusion_component_signed") >= 2 * blocks
        assert actual.profile["mesh_topology"] == expected.profile["mesh_topology"]
        assert actual.profile["mesh_volume"] == expected.profile["mesh_volume"]
        np.testing.assert_array_equal(actual.field_view_field, expected.field_view_field)
        np.testing.assert_array_equal(actual.thickness_field, expected.thickness_field)
        np.testing.assert_array_equal(actual.solid_signed_field, expected.solid_signed_field)
        for first, second in zip(expected.mesh_chunks, actual.mesh_chunks, strict=True):
            np.testing.assert_array_equal(first.vertices.view(np.uint64), second.vertices.view(np.uint64))
            np.testing.assert_array_equal(first.faces, second.faces)
    finally:
        close(expected)
        if actual is not None:
            close(actual)


@pytest.mark.parametrize("extra", [
    {},
    dict(thickness_control_mode="thickness", field_thickness=.3),
    dict(sandwich_enabled=True, sandwich_thickness=.4, sandwich_rounding_mm=.2),
])
def test_reduction_passes_reuse_fields_and_extract_each_tile_once(monkeypatch, extra):
    from services import model_service
    from services import tiled_model_generation

    calls = dict(field=0, mesh=0)
    evaluate = model_service.evaluate_model_field
    extract = tiled_model_generation.TiledModelState.extract

    def counted_field(*args, **kwargs):
        calls["field"] += 1
        return evaluate(*args, **kwargs)

    def counted_mesh(*args, **kwargs):
        calls["mesh"] += 1
        return extract(*args, **kwargs)

    monkeypatch.setattr(model_service, "evaluate_model_field", counted_field)
    monkeypatch.setattr(tiled_model_generation.TiledModelState, "__call__", counted_mesh)
    model = None
    try:
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            model = generate_model("Normal", {**BASE, **extra})
        blocks = model.profile["generation_blocks"]
        assert blocks > 1
        assert calls == dict(field=blocks, mesh=blocks)
        assert model.profile["generation_field_cache_misses"] == blocks
        assert model.profile["generation_field_cache_hits"] >= blocks
    finally:
        if model is not None:
            close(model)


@pytest.mark.parametrize("workers", [1, 4])
def test_tiled_progress_describes_one_job_across_all_passes(monkeypatch, workers):
    from services.generation_progress import DEFAULT_GENERATION_PROGRESS
    from services.model_generation_result import generate_model_result

    updates = []
    for name in ("set_stage", "set_progress"):
        setter = getattr(DEFAULT_GENERATION_PROGRESS, name)

        def capture(*args, setter=setter):
            setter(*args)
            updates.append(DEFAULT_GENERATION_PROGRESS.current_progress())

        monkeypatch.setattr(DEFAULT_GENERATION_PROGRESS, name, capture)
    monkeypatch.setattr("services.tiled_model_generation.bounded_parallel_workers", lambda *_: workers)

    reports = []
    with use_surface_extractor(ProgressiveSurfaceExtractor(reports.append, None, 400)):
        result = generate_model_result("Normal", dict(BASE), None, None, None, False, reports.append)
    assert result.is_success, result.error
    try:
        blocks = len(result.value.mesh_chunks)
        stages = [update.stage for update in updates]
        percentages = [update.percent for update in updates]
        assert stages.count("initialization") == 1
        assert f"Pass 1: processing blocks {blocks}/{blocks}" in stages
        assert "Pass 1: resolving global field values" in stages
        assert f"Pass 2: processing blocks 0/{blocks}" in stages
        assert f"Validating mesh blocks {blocks}/{blocks}" in stages
        assert "Finalizing mesh topology" in stages
        assert [report.generation_index for report in reports] == list(range(1, blocks + 1))
        assert percentages == sorted(percentages)
        assert percentages[-1] == 100
    finally:
        close(result.value)


def test_tiled_centered_result_writes_final_blocks_without_second_mesh_copy(monkeypatch):
    from services.model_generation_result import generate_model_result
    from services.z_origin import apply_model_z_origin

    values = {**BASE, "z_origin_mode": "centered", "streamed_generation_requested": True}
    with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
        raw = generate_model("Normal", dict(values))
        legacy = apply_model_z_origin(raw, values)

    def unexpected_copy(*_args):
        raise AssertionError("Centered generation rewrote the validated mesh chunks")

    monkeypatch.setattr("services.z_origin._shift_chunks", unexpected_copy)
    current = None
    try:
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            result = generate_model_result("Normal", values, None, None, None, False)
        assert result.is_success, result.error
        current = result.value
        assert (current.grid_min, current.grid_max, current.description) == (
            legacy.grid_min, legacy.grid_max, legacy.description,
        )
        assert current.profile["mesh_topology"] == legacy.profile["mesh_topology"]
        for actual, expected in zip(current.mesh_chunks, legacy.mesh_chunks, strict=True):
            np.testing.assert_array_equal(actual.vertices.view(np.uint64), expected.vertices.view(np.uint64))
            np.testing.assert_array_equal(actual.faces, expected.faces)
    finally:
        if current is not None:
            close(current)
        legacy.mesh_chunks.close()
        close(raw)


def test_disk_field_cache_preserves_mesh_and_global_fields(monkeypatch):
    from services import tiled_model_generation

    cached = uncached = None
    try:
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            cached = generate_model("Normal", dict(BASE))
        monkeypatch.setattr(tiled_model_generation, "_CACHEABLE_FIELD_MODES", set())
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            uncached = generate_model("Normal", dict(BASE))
        np.testing.assert_array_equal(cached.solid_signed_field, uncached.solid_signed_field)
        np.testing.assert_array_equal(cached.field_view_field, uncached.field_view_field)
        assert cached.stats == uncached.stats
        assert len(cached.mesh_chunks) == len(uncached.mesh_chunks)
        for left, right in zip(cached.mesh_chunks, uncached.mesh_chunks):
            np.testing.assert_array_equal(left.vertices, right.vertices)
            np.testing.assert_array_equal(left.faces, right.faces)
    finally:
        for model in (cached, uncached):
            if model is not None:
                close(model)


@pytest.mark.parametrize("extra",[
    dict(sandwich_enabled=True,sandwich_thickness=.4,sandwich_rounding_mm=.2),
    dict(wall_layers_enabled=True,wall_layer_thickness=.2,wall_layer_gap=.2,wall_layer_count=2),
    dict(thickness_control_mode="thickness",field_thickness=.3),
    dict(boundary_layers_enabled=True,boundary_layer_thickness=.4),
])
def test_global_modifiers_match_unpartitioned_fields(extra):
    values={**BASE,**extra}
    baseline=generate_model("Normal",dict(values))
    model=None
    try:
        with use_surface_extractor(ProgressiveSurfaceExtractor(None,None,400)):
            model=generate_model("Normal",dict(values))
        assert model.profile["generation_peak_field_points"]<=400
        np.testing.assert_allclose(model.solid_signed_field,baseline.solid_signed_field,atol=2e-6)
        assert model.stats.surface_area==pytest.approx(baseline.stats.surface_area,rel=.02)
    finally:
        close(baseline)
        if model is not None:
            close(model)


@pytest.mark.parametrize("failure",["cancel","disk","cache_disk"])
def test_failed_generation_removes_all_temporary_stores(monkeypatch,tmp_path,failure):
    monkeypatch.setenv("GITTERBURG_WORK_DIR",str(tmp_path))
    reports=[]
    if failure in {"disk", "cache_disk"}:
        def reject(*args,**kwargs):
            raise OSError("test disk full")
        target = ("services.disk_mesh_validation.DiskMeshValidator._accept" if failure == "disk"
                  else "services.bounded_array_cache.np.save")
        if failure == "cache_disk":
            monkeypatch.setattr("services.tiled_model_generation.streamed_field_cache_limit_bytes", lambda: 0)
        monkeypatch.setattr(target,reject)
    cancel=lambda:failure=="cancel" and bool(reports)
    with pytest.raises(GenerationCancelledError if failure=="cancel" else OSError):
        with use_surface_extractor(ProgressiveSurfaceExtractor(reports.append,cancel,400)):
            generate_model("Normal",dict(BASE),cancel_check=cancel)
    assert not list(tmp_path.glob("gitterburg-*"))


def test_disk_source_can_be_reused_without_global_field_materialization(monkeypatch,tmp_path):
    from services.existing_hybrid_source import ExistingHybridSource
    from services.disk_scalar_field import DiskScalarField
    from services.generated_model_npz import save_generated_model_npz,load_generated_model_npz

    with use_surface_extractor(ProgressiveSurfaceExtractor(None,None,400)):
        original=generate_model("Normal",dict(BASE))
    loaded=reused=None
    try:
        path=tmp_path/"source.npz"
        save_generated_model_npz(original,path)
        loaded=load_generated_model_npz(path)
        source=ExistingHybridSource.from_model(loaded,BASE,"fixture")
        assert isinstance(source.raw_field,DiskScalarField)
        assert isinstance(source.signed_field,DiskScalarField)
        assert source.raw_field.shape==source.threshold_field.shape==source.signed_field.shape
        from services.existing_hybrid_source_constants import EXISTING_HYBRID_SOURCE_KEY

        values={**BASE,EXISTING_HYBRID_SOURCE_KEY:source,"merge_axis":"X",
                "structures":[{"name":"S1","family":"invalid","tpms":"Missing"},
                              {"name":"S2","family":"tpms","tpms":"Diamond","density":35.,"cell":2.}],
                "merge_regions":[{"method":"nothing"}]}
        with use_surface_extractor(ProgressiveSurfaceExtractor(None,None,400)):
            reused=generate_model("Hybrid",values)
        assert reused.mesh_chunks.face_count>0
        assert reused.profile["generation_peak_field_points"]<=400
        metrics=reused.profile["hybrid_structure_metrics"]
        assert len(metrics)==2
        assert sum(item["surface_area"] for item in metrics)==pytest.approx(reused.stats.surface_area,rel=1e-5)
        assert sum(item["solid_volume"] for item in metrics)==pytest.approx(reused.stats.solid_volume)
    finally:
        close(original)
        if loaded is not None:
            close(loaded)
        if reused is not None:
            close(reused)


def test_multiple_assembles_and_validates_child_disk_blocks(monkeypatch):
    from services.multiple_design_constants import (MULTIPLE_SAMPLE_VALUES_KEY,
        MULTIPLE_SAMPLE_FAMILY_KEY,MULTIPLE_SAMPLE_STRUCTURE_KEY)

    samples=[{**BASE,MULTIPLE_SAMPLE_FAMILY_KEY:"tpms",MULTIPLE_SAMPLE_STRUCTURE_KEY:name}
             for name in ("Gyroid","Diamond")]
    model=None
    try:
        with use_surface_extractor(ProgressiveSurfaceExtractor(None,None,400)):
            model=generate_model("Multiple",{MULTIPLE_SAMPLE_VALUES_KEY:samples})
        assert model.mesh_chunks.face_count>0
        assert not model.vertices.size and not model.faces.size
        assert model.profile["topology_disk_backed"]
        ranges=model.overlay_info["regions"]
        assert len(ranges)==2 and ranges[0]["end"]==ranges[1]["start"]
        assert ranges[1]["end"]==model.mesh_chunks.face_count
    finally:
        if model is not None:
            close(model)
