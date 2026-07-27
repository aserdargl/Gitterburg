from __future__ import annotations

from collections.abc import Callable
from typing import Any

from services.generation_dispatcher import GenerationDispatcher
from services.generation_lifecycle import GenerationLifecycle
from services.generation_request_builder import GenerationRequestBuilder
from services.left_panel_state_repository import LeftPanelStateRepository
from services.model_cache import ModelCache
from services.product_action_queue import ProductActionQueue
from services.region_model_cache_loader import RegionModelCacheLoader
from services.region_single_model_builder import RegionSingleModelBuilder
from services.texture.history_factory import build_texture_geometry_history
from services.worker_composition import build_default_worker_factory
from ui_components.generation_status_formatter import GenerationStatusFormatter
from ui_components.live_preview_policy import LivePreviewPolicy
from ui_components.live_preview_signal_binder import LivePreviewSignalBinder
from ui_components.main_window_dependencies import (
    GenerationDependencies,
    MainWindowDependencies,
    RegionDependencies,
    WorkspaceStateDependencies,
)
from ui_components.region_generation_cleanup import RegionGenerationCleanup
from ui_components.region_live_preview_scheduler import RegionLivePreviewScheduler
from ui_components.region_studio_status_formatter import RegionStudioStatusFormatter
from ui_components.scalar_overlay_policy import ScalarOverlayPolicy
from ui_components.selection_controller_factory import SelectionControllerFactory

RegionHandler = Callable[..., Any]


def build_default_main_window_dependencies(
    generate_region_model: RegionHandler,
    generate_region_project: RegionHandler,
    replace_region_model: RegionHandler,
) -> MainWindowDependencies:
    """Build the concrete dependency graph for the desktop main window."""
    model_cache = ModelCache()
    generation = _generation_dependencies(model_cache)
    region = _region_dependencies(
        generate_region_model,
        generate_region_project,
        replace_region_model,
    )
    return MainWindowDependencies(
        generation=generation,
        region=region,
        state=_state_dependencies(),
    )


def _generation_dependencies(model_cache: ModelCache) -> GenerationDependencies:
    return GenerationDependencies(
        worker_factory=build_default_worker_factory(),
        model_cache=model_cache,
        product_action_queue=ProductActionQueue(),
        generation_lifecycle=GenerationLifecycle(),
        generation_dispatcher=GenerationDispatcher(),
        generation_status_formatter=GenerationStatusFormatter(),
        generation_request_builder=GenerationRequestBuilder(model_cache.build_key),
        live_preview_policy=LivePreviewPolicy(),
        live_preview_signal_binder=LivePreviewSignalBinder(),
        scalar_overlay_policy=ScalarOverlayPolicy(),
    )


def _region_dependencies(
    generate_region_model: RegionHandler,
    generate_region_project: RegionHandler,
    replace_region_model: RegionHandler,
) -> RegionDependencies:
    region_builder = _region_builder(
        generate_region_model,
        generate_region_project,
        replace_region_model,
    )
    return _region_services(region_builder)


def _region_services(
    region_builder: RegionSingleModelBuilder,
) -> RegionDependencies:
    return RegionDependencies(
        region_generation_cleanup=RegionGenerationCleanup(),
        region_live_preview_scheduler=RegionLivePreviewScheduler(),
        region_model_cache_loader=RegionModelCacheLoader(),
        region_single_model_builder=region_builder,
        region_studio_status_formatter=RegionStudioStatusFormatter(),
        selection_controller_factory=SelectionControllerFactory(),
    )


def _region_builder(
    generate_region_model: RegionHandler,
    generate_region_project: RegionHandler,
    replace_region_model: RegionHandler,
) -> RegionSingleModelBuilder:
    return RegionSingleModelBuilder(
        generate_region_model,
        generate_region_project,
        replace_region_model,
    )


def _state_dependencies() -> WorkspaceStateDependencies:
    return WorkspaceStateDependencies(
        left_panel_state_repository=LeftPanelStateRepository(),
        texture_history=build_texture_geometry_history(),
    )
