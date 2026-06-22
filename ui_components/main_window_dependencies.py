from __future__ import annotations

from dataclasses import dataclass

from services.generation_dispatcher import GenerationDispatcher
from services.generation_lifecycle import GenerationLifecycle
from services.generation_request_builder import GenerationRequestBuilder
from services.model_cache import ModelCache
from services.region_model_cache_loader import RegionModelCacheLoader
from services.region_single_model_builder import RegionSingleModelBuilder
from services.worker_factory_protocol import WorkerFactoryProtocol
from ui_components.generation_status_formatter import GenerationStatusFormatter
from ui_components.live_preview_policy import LivePreviewPolicy
from ui_components.live_preview_signal_binder import LivePreviewSignalBinder
from ui_components.region_generation_cleanup import RegionGenerationCleanup
from ui_components.region_live_preview_scheduler import RegionLivePreviewScheduler
from ui_components.region_studio_status_formatter import RegionStudioStatusFormatter
from ui_components.scalar_overlay_policy import ScalarOverlayPolicy


@dataclass(frozen=True)
class MainWindowDependencies:
    """Dependencies required by the main window."""

    worker_factory: WorkerFactoryProtocol
    model_cache: ModelCache
    generation_lifecycle: GenerationLifecycle
    generation_dispatcher: GenerationDispatcher
    generation_status_formatter: GenerationStatusFormatter
    generation_request_builder: GenerationRequestBuilder
    live_preview_policy: LivePreviewPolicy
    live_preview_signal_binder: LivePreviewSignalBinder
    region_generation_cleanup: RegionGenerationCleanup
    region_live_preview_scheduler: RegionLivePreviewScheduler
    region_model_cache_loader: RegionModelCacheLoader
    region_single_model_builder: RegionSingleModelBuilder
    region_studio_status_formatter: RegionStudioStatusFormatter
    scalar_overlay_policy: ScalarOverlayPolicy
