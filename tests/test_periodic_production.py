"""Periodic production reuses work without changing the exported mesh."""

import numpy as np
import pytest

from core.analysis import _partition_image
from core.precise_surface_contour import precise_contour_mesh
from services import periodic_contour_cache
from services.model_generation_result import generate_model_result
from services.periodic_contour_cache import PeriodicContourCache, build_periodic_contour_cache


BASE = dict(length=12., width=12., height=12., mesh=12. / 49, cell=2., boundary="Cuboid",
            radius=0., density=31.7, streamed_generation_requested=True,
            thickness_control_mode="thickness", field_thickness=.23)


@pytest.mark.parametrize("family,structure", [
    ("tpms", "Gyroid"), ("tpms", "S. Primitive"), ("tpms", "S. Diamond"),
    ("lattice", "Cubic"), ("lattice", "BCC"), ("lattice", "FCC"), ("lattice", "Octet Truss"),
])
def test_generate_reuses_contours_and_topology_with_exact_mesh(monkeypatch, family, structure):
    monkeypatch.setattr("services.tiled_model_generation.FIELD_BLOCK_POINTS", 30_000)
    monkeypatch.setattr("core.rust_backend.RustGridBackend.tpms_contour", lambda self: None)
    values = {**BASE, "lattice_family": family, "tpms": structure}

    def generate():
        result = generate_model_result("Normal", values, None, None, None, False)
        assert result.is_success, result.error
        return result.value

    models = []
    try:
        with monkeypatch.context() as disabled:
            disabled.setattr(periodic_contour_cache, "cell_aligned_grid", lambda *_: False)
            models.append(generate())
        models.append(generate())
        baseline, reused = models
        assert reused.profile["generation_periodic_contour_hits"] > 0
        assert reused.profile["generation_periodic_topology_hits"] > 0
        assert reused.profile["mesh_topology"] == baseline.profile["mesh_topology"]
        assert reused.stats == baseline.stats
        assert reused.profile["mesh_volume"] == baseline.profile["mesh_volume"]
        for expected, actual in zip(baseline.mesh_chunks, reused.mesh_chunks, strict=True):
            np.testing.assert_array_equal(actual.vertices.view(np.uint64), expected.vertices.view(np.uint64))
            np.testing.assert_array_equal(actual.faces, expected.faces)
    finally:
        for model in models:
            for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
                store = getattr(model, name, None)
                if hasattr(store, "close"):
                    store.close()


@pytest.mark.parametrize("extra,points", [
    ({}, (48, 49, 49)), ({"length": 12.4}, (49, 49, 49)),
    ({"streamed_generation_requested": False}, (49, 49, 49)),
    ({"boundary": "Cylindrical"}, (49, 49, 49)),
    ({"twist_enabled": True}, (49, 49, 49)),
])
def test_production_cache_leaves_unsupported_requests_on_existing_path(extra, points):
    values = {**BASE, **extra}
    lengths = tuple(values[key] for key in ("length", "width", "height"))
    assert build_periodic_contour_cache("Normal", values, lengths, (2.,) * 3, points, preview=False) is None


def test_reused_contour_interpolates_new_values_and_falls_back_at_exact_zero():
    rng = np.random.default_rng(203)
    field = rng.normal(size=(11, 7, 9)).astype(np.float32)
    spacing = (.117, .1, .12)
    padding = ((0, 0),) * 3
    cache = PeriodicContourCache()

    origins = ((0., 0., 0.), (32.7, -12.573, 13.234), (-5., 32., 53.), (.32, 2.4, 1.32))
    for index, origin in enumerate(origins):
        field *= rng.uniform(.5, 1.25, size=field.shape).astype(np.float32)
        if index == 3:
            field[0, 0, 0] = 0.
        coordinates = tuple(np.array([[[value]]]) for value in origin)

        def image():
            return _partition_image(field, coordinates, padding, spacing)

        actual = cache.extract(field, image, origin, spacing, padding)
        expected = precise_contour_mesh(image())
        np.testing.assert_array_equal(actual[0].view(np.uint64), expected[0].view(np.uint64))
        np.testing.assert_array_equal(actual[1], expected[1])
    assert cache.hits == 1
