from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from services.app_data_paths import app_data_file
from services.generation_dispatcher import GenerationDispatcher
from services.feature_render_memory import FeatureRenderMemory
from services.generation_lifecycle import GenerationLifecycle
from services.generation_request_builder import GenerationRequestBuilder
from services.left_panel_state_repository import LeftPanelStateRepository
from services.model_cache import ModelCache
from services.product_action_queue import ProductActionQueue
from services.json_render_preset_repository import JsonRenderPresetRepository
from services.render_preset_constants import RENDER_PRESET_STATE_FILE
from services.region_model_cache_loader import RegionModelCacheLoader
from services.region_single_model_builder import RegionSingleModelBuilder
from services.texture.history_factory import build_texture_geometry_history
from services.texture.operation_tree_factory import build_texture_operation_tree
from services.surface_interaction_constants import SURFACE_PICKER_TOLERANCE
from services.virtual_bounding_surface import build_virtual_box_surface
from services.worker_composition import build_default_worker_factory
from ui_components.generation_status_formatter import GenerationStatusFormatter
from ui_components.live_preview_policy import LivePreviewPolicy
from ui_components.live_preview_signal_binder import LivePreviewSignalBinder
from ui_components.inline_live_slider_controller import InlineLiveSliderController
from ui_components.live_input_validation_controller import LiveInputValidationController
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
        inline_live_slider_controller=InlineLiveSliderController(),
        live_input_validation_controller=LiveInputValidationController(),
        scalar_overlay_policy=ScalarOverlayPolicy(),
        feature_render_memory=FeatureRenderMemory(),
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
        selection_controller_factory=_selection_controller_factory(),
    )


def _selection_controller_factory() -> SelectionControllerFactory:
    return SelectionControllerFactory(
        _build_texture_selection_controller,
        _build_multiple_selection_controller,
        _build_surface_interaction_controller,
    )


def _build_texture_selection_controller(*args, **kwargs):
    from services.texture.selection import SelectionController

    return SelectionController(*args, **kwargs)


def _build_multiple_selection_controller(*args, **kwargs):
    from services.multiple_viewport_selection import MultipleViewportSelectionController

    return MultipleViewportSelectionController(*args, **kwargs)


def _build_surface_interaction_controller(plotter, interactor, overlay_renderer, callback):
    import pyvista
    import vtk

    from services.surface_interaction_controller import SurfaceInteractionController

    picker = vtk.vtkCellPicker()
    picker.SetTolerance(SURFACE_PICKER_TOLERANCE)
    return SurfaceInteractionController(
        vtk, picker, plotter, interactor, overlay_renderer,
        partial(build_virtual_box_surface, pyvista), callback,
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
    from services.workspace_objects import WORKSPACE_OBJECTS_DB, WorkspaceObjectLibrary

    return WorkspaceStateDependencies(
        left_panel_state_repository=LeftPanelStateRepository(),
        render_preset_repository=JsonRenderPresetRepository(
            app_data_file(RENDER_PRESET_STATE_FILE),
        ),
        texture_history=build_texture_geometry_history(),
        texture_operation_tree=build_texture_operation_tree(),
        workspace_objects=WorkspaceObjectLibrary(app_data_file(WORKSPACE_OBJECTS_DB, create_parent=False)),
    )
