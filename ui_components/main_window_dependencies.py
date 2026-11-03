from __future__ import annotations

from dataclasses import dataclass

from services.generation_dispatcher_protocol import GenerationDispatcherProtocol
from services.generation_lifecycle_protocol import GenerationLifecycleProtocol
from services.generation_request_builder_protocol import (
    GenerationRequestBuilderProtocol,
)
from services.feature_render_memory import FeatureRenderMemory
from services.left_panel_state_repository import LeftPanelStateRepository
from services.model_cache_protocol import ModelCacheProtocol
from services.product_action_queue_protocol import ProductActionQueueProtocol
from services.render_preset_repository import RenderPresetRepository
from services.region_model_cache_loader import RegionModelCacheLoader
from services.region_single_model_builder import RegionSingleModelBuilder
from services.texture.history import TextureGeometryHistory
from services.texture.operation_tree import TextureOperationTree
from services.workspace_objects import WorkspaceObjectLibrary
from services.worker_factory_protocol import WorkerFactoryProtocol
from ui_components.generation_status_formatter_protocol import (
    GenerationStatusFormatterProtocol,
)
from ui_components.live_preview_policy import LivePreviewPolicy
from ui_components.live_preview_signal_binder import LivePreviewSignalBinder
from ui_components.inline_live_slider_controller import InlineLiveSliderController
from ui_components.live_input_validation_controller import LiveInputValidationController
from ui_components.region_generation_cleanup import RegionGenerationCleanup
from ui_components.region_live_preview_scheduler import RegionLivePreviewScheduler
from ui_components.region_studio_status_formatter import RegionStudioStatusFormatter
from ui_components.scalar_overlay_policy import ScalarOverlayPolicy
from ui_components.selection_controller_factory import SelectionControllerFactoryProtocol


@dataclass(frozen=True)
class GenerationDependencies:
    """Dependencies required by model generation and preview flows."""

    worker_factory: WorkerFactoryProtocol
    model_cache: ModelCacheProtocol
    product_action_queue: ProductActionQueueProtocol
    generation_lifecycle: GenerationLifecycleProtocol
    generation_dispatcher: GenerationDispatcherProtocol
    generation_status_formatter: GenerationStatusFormatterProtocol
    generation_request_builder: GenerationRequestBuilderProtocol
    live_preview_policy: LivePreviewPolicy
    live_preview_signal_binder: LivePreviewSignalBinder
    inline_live_slider_controller: InlineLiveSliderController
    live_input_validation_controller: LiveInputValidationController
    scalar_overlay_policy: ScalarOverlayPolicy
    feature_render_memory: FeatureRenderMemory


@dataclass(frozen=True)
class RegionDependencies:
    """Dependencies required by Region Studio workflows."""

    region_generation_cleanup: RegionGenerationCleanup
    region_live_preview_scheduler: RegionLivePreviewScheduler
    region_model_cache_loader: RegionModelCacheLoader
    region_single_model_builder: RegionSingleModelBuilder
    region_studio_status_formatter: RegionStudioStatusFormatter
    selection_controller_factory: SelectionControllerFactoryProtocol


@dataclass(frozen=True)
class WorkspaceStateDependencies:
    """Dependencies required by persistent workspace state."""

    left_panel_state_repository: LeftPanelStateRepository
    render_preset_repository: RenderPresetRepository
    texture_history: TextureGeometryHistory
    texture_operation_tree: TextureOperationTree
    workspace_objects: WorkspaceObjectLibrary


@dataclass(frozen=True)
class MainWindowDependencies:
    """Narrow dependency contexts required by the main window."""

    generation: GenerationDependencies
    region: RegionDependencies
    state: WorkspaceStateDependencies
