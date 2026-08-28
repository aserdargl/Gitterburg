from services.feature_render_memory import FeatureRenderMemory, FeatureRenderSnapshot


def test_memory_recalls_the_latest_route_snapshot() -> None:
    """A route must recover the exact model and mesh objects it generated."""
    memory = FeatureRenderMemory()
    snapshot = _snapshot(object(), object())
    memory.remember("lattice:Normal", snapshot)
    assert memory.recall("lattice:Normal") is snapshot


def test_memory_evicts_the_old_route_when_budget_is_exceeded() -> None:
    """Feature retention must remain bounded by the shared model-cache budget."""
    import numpy as np

    memory = FeatureRenderMemory(byte_limit=12)
    memory.remember("lattice:Normal", _snapshot(np.zeros(2), None))
    memory.remember("tpms:Normal", _snapshot(np.zeros(2), None))
    assert memory.recall("lattice:Normal") is None
    assert memory.recall("tpms:Normal") is not None


def _snapshot(model, mesh) -> FeatureRenderSnapshot:
    return FeatureRenderSnapshot(model, mesh, (), None, False, False, "cache-key")

