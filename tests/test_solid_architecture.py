from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_main_ui_delegates_concrete_dependency_composition() -> None:
    """Main UI must not rebuild concrete application services."""
    source = _source("main_ui.py")
    assert "build_default_main_window_dependencies" in source
    for concrete in (
        "GenerationLifecycle()",
        "GenerationDispatcher()",
        "GenerationRequestBuilder(",
        "ModelCache()",
        "ProductActionQueue()",
    ):
        assert concrete not in source


def test_main_window_core_dependencies_use_ports() -> None:
    """Core generation dependencies must be typed against protocols."""
    source = _source("ui_components/main_window_dependencies.py")
    for protocol in (
        "GenerationDispatcherProtocol",
        "GenerationLifecycleProtocol",
        "GenerationRequestBuilderProtocol",
        "GenerationStatusFormatterProtocol",
        "ModelCacheProtocol",
        "ProductActionQueueProtocol",
    ):
        assert protocol in source


def test_main_window_dependencies_are_segregated_by_workflow() -> None:
    """The main window must receive narrow generation, region, and state contexts."""
    source = _source("ui_components/main_window_dependencies.py")
    assert "class GenerationDependencies" in source
    assert "class RegionDependencies" in source
    assert "class WorkspaceStateDependencies" in source
    main_window_block = source.split("class MainWindowDependencies", 1)[1]
    assert "generation: GenerationDependencies" in main_window_block
    assert "region: RegionDependencies" in main_window_block
    assert "state: WorkspaceStateDependencies" in main_window_block


def test_concrete_dependencies_have_one_composition_owner() -> None:
    """Desktop dependency construction must stay in the composition root."""
    source = _source("application_composition.py")
    assert "GenerationLifecycle()" in source
    assert "GenerationDispatcher()" in source
    assert "ModelCache()" in source


def test_streamed_pipeline_delegates_partition_geometry() -> None:
    """The streamed orchestrator must not regain partition-view helpers."""
    source = _source("services/model_slab_pipeline.py")
    partition_source = _source("services/streamed_partition_geometry.py")
    assert "def _partition_view_indices" not in source
    assert "def partition_view_indices" in partition_source
    assert len(source.splitlines()) < 1500


def test_streamed_pipeline_delegates_mesh_models_and_geometry() -> None:
    """The streamed orchestrator must keep mesh data and math separated."""
    source = _source("services/model_slab_pipeline.py")
    model_source = _source("services/streamed_pipeline_models.py")
    geometry_source = _source("services/streamed_mesh_geometry.py")
    assert "class _ChunkAccumulator" not in source
    assert "class ChunkAccumulator" in model_source
    assert "def surface_area" in geometry_source


def test_model_service_delegates_specialized_generation_dispatch() -> None:
    """Specialized families must not return to hard-coded top-level branches."""
    service_source = _source("services/model_service.py")
    registry_source = _source("services/model_generation_registry.py")
    generate_block = service_source.split("def generate_model", 1)[1]
    assert "route_registry.resolve(command)" in generate_block
    assert "if mode == MULTIPLE_MODE" not in generate_block
    assert "class ModelGenerationRegistry" in registry_source


def _source(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")
