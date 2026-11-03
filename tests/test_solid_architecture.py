"""Structured checks for composition roots and module responsibilities."""
import ast
from pathlib import Path
from typing import get_type_hints

ROOT = Path(__file__).resolve().parents[1]

def _tree(relative):
    return ast.parse((ROOT / relative).read_text(encoding="utf-8"))

def _calls(tree):
    return {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}

def _definitions(tree):
    return {node.name for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))}

def test_main_ui_delegates_concrete_dependency_composition():
    calls = _calls(_tree("main_ui.py"))
    assert "build_default_main_window_dependencies" in calls
    assert not {"GenerationLifecycle", "GenerationDispatcher", "GenerationRequestBuilder", "ModelCache", "ProductActionQueue"}.intersection(calls)

def test_main_window_core_dependencies_use_ports():
    from ui_components.main_window_dependencies import GenerationDependencies
    annotations = {value.__name__ for value in get_type_hints(GenerationDependencies).values()}
    assert {"GenerationDispatcherProtocol", "GenerationLifecycleProtocol", "GenerationRequestBuilderProtocol", "GenerationStatusFormatterProtocol", "ModelCacheProtocol", "ProductActionQueueProtocol"} <= annotations

def test_main_window_dependencies_are_segregated_by_workflow():
    from ui_components.main_window_dependencies import MainWindowDependencies, GenerationDependencies, RegionDependencies, WorkspaceStateDependencies
    assert get_type_hints(MainWindowDependencies) == {"generation": GenerationDependencies, "region": RegionDependencies, "state": WorkspaceStateDependencies}

def test_concrete_dependencies_have_one_composition_owner():
    assert {"GenerationLifecycle", "GenerationDispatcher", "ModelCache"} <= _calls(_tree("application_composition.py"))

def test_streamed_pipeline_delegates_partition_geometry():
    path = ROOT / "services/model_slab_pipeline.py"
    source = path.read_text(encoding="utf-8")
    assert "_partition_view_indices" not in _definitions(ast.parse(source))
    assert "partition_view_indices" in _definitions(_tree("services/streamed_partition_geometry.py"))
    assert len(source.splitlines()) < 1500

def test_streamed_pipeline_delegates_mesh_models_and_geometry():
    assert "_ChunkAccumulator" not in _definitions(_tree("services/model_slab_pipeline.py"))
    assert "ChunkAccumulator" in _definitions(_tree("services/streamed_pipeline_models.py"))
    assert "surface_area" in _definitions(_tree("services/streamed_mesh_geometry.py"))

def test_model_service_delegates_specialized_generation_dispatch():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from services.model_service import generate_model
    model = object()
    registry = SimpleNamespace(resolve=Mock(return_value=SimpleNamespace(matched=True, model=model)))
    values = {"tpms": "BCC"}
    assert generate_model("Multiple", values, mesh_pts_override=12, is_preview=True, route_registry=registry) is model
    command = registry.resolve.call_args.args[0]
    assert command.mode == "Multiple" and command.values is values
    assert command.mesh_pts_override == 12 and command.is_preview
