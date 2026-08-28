from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from services.existing_hybrid_grid import build_existing_hybrid_grid
from services.existing_hybrid_source import ExistingHybridSource
from services.existing_hybrid_source_constants import (
    EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY,
    EXISTING_HYBRID_SOURCE_KEY,
)
from services.model_cache import ModelCache
from services.model_service_fields import _build_sequential_merge


def test_existing_source_keeps_density_and_gradient_fields() -> None:
    """Hybrid must use the generated source fields instead of rebuilding S1."""
    source = _source()
    grids = build_existing_hybrid_grid(source, 1.0, [2.0, 2.0, 2.0], "Cuboid", 0.0)
    result = _build_sequential_merge(
        "Hybrid", _structures(), [{"method": "nothing"}], "X",
        *grids[:6], [2.0, 2.0, 2.0], grids[6], existing_source=source,
    )
    np.testing.assert_array_equal(result[2][0], source.signed_field[0])
    assert float(np.ptp(result[1][0])) > 0.0


def test_new_way_source_rejects_models_without_reusable_fields() -> None:
    """A New Way conversion source must contain reusable implicit fields."""
    model = SimpleNamespace(title="Mesh only", field_view_field=None)
    try:
        ExistingHybridSource.from_model(model, _base_values(), "mesh-only")
    except ValueError as exc:
        assert "implicit field" in str(exc)
    else:
        raise AssertionError("A mesh-only model cannot be a Hybrid conversion source.")


def test_runtime_source_is_excluded_but_fingerprint_changes_cache_key() -> None:
    """Large source arrays stay runtime-only while source identity remains cache-safe."""
    source = _source()
    values = {
        EXISTING_HYBRID_SOURCE_KEY: source,
        EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY: source.fingerprint,
    }
    cache = ModelCache()
    first = cache.build_key("Hybrid", values, None, None)
    values[EXISTING_HYBRID_SOURCE_FINGERPRINT_KEY] = "gradient-2"
    assert first != cache.build_key("Hybrid", values, None, None)


def test_gradient_inherits_predecessor_architecture_only() -> None:
    """New Way Gradient keeps its ramp while inheriting Normal architecture."""
    source = _source()
    result = source.apply_gradient_to({"cell": 9.0, "x_start": 15.0, "x_end": 75.0})
    assert result["cell"] == 0.8
    assert result["tpms"] == "Gyroid"
    assert result["x_start"] == 15.0
    assert result["x_end"] == 75.0


def _source() -> ExistingHybridSource:
    shape = (9, 9, 9)
    raw = np.broadcast_to(np.linspace(-2.0, 2.0, 9)[:, None, None], shape).copy()
    threshold = np.broadcast_to(np.linspace(0.2, 0.8, 9)[None, :, None], shape).copy()
    signed = raw - threshold
    model = SimpleNamespace(
        title="Generated Gradient", field_view_field=raw,
        thickness_field=threshold, solid_signed_field=signed,
        stats=SimpleNamespace(relative_density=0.42),
    )
    return ExistingHybridSource.from_model(model, _base_values(), "gradient-1")


def _base_values() -> dict[str, object]:
    return {
        "length": 2.0, "width": 2.0, "height": 2.0,
        "mesh": 0.25, "boundary": "Cuboid", "radius": 0.0,
        "cell": 0.8, "tpms": "Gyroid", "lattice_family": "tpms",
    }


def _structures() -> list[dict[str, object]]:
    return [
        {"name": "Must Not Rebuild", "family": "invalid", "tpms": "Missing"},
        {"name": "S2", "family": "tpms", "tpms": "Gyroid", "density": 35.0, "cell": 1.0},
    ]
