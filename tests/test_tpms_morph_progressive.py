"""Morph publishes accepted surface blocks through the shared generation path."""

from dataclasses import replace

import numpy as np
import pytest

from core.surface_extraction_context import active_surface_extractor, use_surface_extractor
from services.model_service import generate_model
from services.model_mesh_parts import iter_model_mesh_parts
from services.model_service_fields import GenerationCancelledError
from services.progressive_generation import ProgressiveSurfaceExtractor
from services.tpms_morph_field import MORPH_MODE, VARIANTS, MorphParameters
from services.tpms_morph_mesh import generate_morph


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("axis", ["X", "Y", "Z"])
@pytest.mark.parametrize("match_density", [False, True])
def test_morph_blocks_preserve_final_geometry(variant, axis, match_density):
    parameters = MorphParameters(dimensions=(6., 6., 6.), cell=3., start=2., end=4.,
                                 spacing=.4, variant=variant, axis=axis,
                                 match_density=match_density)
    baseline = generate_morph(parameters)
    reports = []
    extractor = ProgressiveSurfaceExtractor(reports.append, None, 2_000)
    with use_surface_extractor(extractor):
        model = generate_morph(parameters)
    assert len(reports) > 1
    # A single published extraction, regardless of density-solver iterations.
    assert [item.generation_index for item in reports] == list(range(1, len(reports) + 1))
    assert all(item.generation_total == len(reports) for item in reports)
    assert model.profile["morph_quality"]["valid"]
    assert model.stats.relative_density == pytest.approx(baseline.stats.relative_density, abs=1e-6)
    assert model.stats.surface_area == pytest.approx(baseline.stats.surface_area, rel=1e-5)
    np.testing.assert_allclose(model.solid_signed_field, baseline.solid_signed_field, atol=2e-7)
    parts = [part for part in iter_model_mesh_parts(model) if len(part.vertices)]
    np.testing.assert_allclose(np.min([part.vertices.min(axis=0) for part in parts], axis=0),
                               baseline.vertices.min(axis=0), atol=1e-5)
    np.testing.assert_allclose(np.max([part.vertices.max(axis=0) for part in parts], axis=0),
                               baseline.vertices.max(axis=0), atol=1e-5)


def test_morph_application_route_uses_chunked_toggle(monkeypatch):
    monkeypatch.setattr("services.performance_runtime.current_generation_target_voxels", lambda: 400)
    monkeypatch.setattr("services.streamed_generation_settings._enabled", True)
    values = dict(length=6., width=6., height=6., cell=3., mesh=.4, density=30.,
                  morph_start=2., morph_end=4., morph_amplitude=.6, morph_variant="Normal")
    reports = []
    model = generate_model(MORPH_MODE, values, mesh_chunk_reporter=reports.append)
    assert len(reports) > 1
    assert model.profile["generation_blocks"] == len(reports)
    assert model.profile["generation_stream_scope"] == "field"
    assert model.profile["morph_quality"]["valid"]


def test_morph_disabled_request_keeps_snapshot_if_live_toggle_changes(monkeypatch):
    from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY

    monkeypatch.setattr("services.streamed_generation_settings._enabled", True)
    values = dict(length=6., width=6., height=6., cell=3., mesh=.4, density=30.,
                  morph_start=2., morph_end=4., morph_amplitude=.6, morph_variant="Normal")
    values[STREAMED_GENERATION_REQUESTED_KEY] = False
    reports = []
    model = generate_model(MORPH_MODE, values, mesh_chunk_reporter=reports.append)
    assert not reports and not model.mesh_chunks
    assert len(model.faces) > 0
    assert model.profile["morph_quality"]["valid"]


def test_morph_cancellation_between_final_blocks_restores_context():
    reports = []
    cancelled = lambda: bool(reports)
    parameters = replace(MorphParameters(), dimensions=(6., 6., 6.), cell=3.,
                         start=2., end=4., spacing=.4)
    with pytest.raises(GenerationCancelledError):
        with use_surface_extractor(ProgressiveSurfaceExtractor(reports.append, cancelled, 400)):
            generate_morph(parameters, cancelled)
    assert len(reports) == 1
    assert active_surface_extractor() is None
