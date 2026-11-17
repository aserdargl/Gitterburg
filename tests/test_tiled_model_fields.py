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
