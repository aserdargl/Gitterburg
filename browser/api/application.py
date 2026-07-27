from __future__ import annotations

from constants import CUSTOM_STRUT_ITEM, POROUS_ITEMS, TRUSS_LATTICE_LABEL
from services.model_generator_service import ModelGeneratorService
from services.merge_methods import merge_method_key_from_display, merge_method_options
from services.structure_item_catalog import structure_items_for_family
from services.tpms_morphology import TPMS_MORPHOLOGIES
from services.lattice_variant_constants import LATTICE_VARIANTS
from browser.api.capabilities_service import CapabilitiesService
from browser.api.constants import (
    DEFAULT_MODE,
    LATTICE_FAMILY,
    POROUS_FAMILY,
    POROUS_LABEL,
    TPMS_FAMILY,
    TPMS_LABEL,
)
from browser.api.preview_family import PreviewFamily
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_mode_constants import SHARED_STRUCTURE_MODES
from browser.api.fusion_preview_service import FusionPreviewService
from browser.api.generation_progress_service import GenerationProgressService
from browser.api.export_service import ExportService
from browser.api.export_download_store import ExportDownloadStore
from browser.api.navigation_capabilities import navigation_capabilities
from browser.api.mesh_topology import analyze_mesh_topology
from browser.api.model_generation_service import BrowserModelGenerationService
from browser.api.preview_service import PreviewService
from browser.api.high_resolution_export_service import HighResolutionExportService
from browser.api.texture_capabilities import texture_capabilities
from browser.api.three_mf_export_adapter import export_3mf_artifact
from browser.api.step_export_adapter import export_step_artifact


class WebApplication:
    """Composition root for browser-facing Gitterburg use cases."""

    def __init__(
        self,
        capabilities: CapabilitiesService,
        previews: PreviewService,
        fusion_previews: FusionPreviewService,
        exports: ExportService,
        generation_progress: GenerationProgressService,
        high_resolution_exports: HighResolutionExportService | None = None,
        export_downloads: ExportDownloadStore | None = None,
    ) -> None:
        self.capabilities = capabilities
        self.previews = previews
        self.fusion_previews = fusion_previews
        self.exports = exports
        self.generation_progress = generation_progress
        self.high_resolution_exports = high_resolution_exports
        self.export_downloads = export_downloads


def create_web_application() -> WebApplication:
    """Compose web use cases with the existing production model engine."""
    family_catalog = PreviewFamilyCatalog(_preview_families())
    generator = ModelGeneratorService()
    generation_service = BrowserModelGenerationService(generator, analyze_mesh_topology)
    capabilities = CapabilitiesService(
        family_catalog,
        _merge_methods,
        texture_capabilities,
        navigation_capabilities,
    )
    previews = PreviewService(generation_service, family_catalog)
    fusion = FusionPreviewService(generation_service, merge_method_key_from_display)
    exports = ExportService(export_step_artifact, export_3mf_artifact, analyze_mesh_topology)
    high_resolution_exports = HighResolutionExportService(
        family_catalog,
        _streamed_stl_exporter,
    )
    export_downloads = ExportDownloadStore()
    progress = GenerationProgressService(generator.current_stage)
    return WebApplication(
        capabilities, previews, fusion, exports, progress,
        high_resolution_exports, export_downloads,
    )


def _streamed_stl_exporter(mode: str, values: dict, path) -> object:
    from services.generation_progress import DEFAULT_GENERATION_PROGRESS
    from services.streamed_stl_export import export_streamed_stl

    return export_streamed_stl(
        mode, values, path, DEFAULT_GENERATION_PROGRESS.set_stage,
    )


def _preview_families() -> tuple[PreviewFamily, ...]:
    return (
        PreviewFamily(LATTICE_FAMILY, TRUSS_LATTICE_LABEL, DEFAULT_MODE, _lattice_structures(), LATTICE_VARIANTS, SHARED_STRUCTURE_MODES),
        PreviewFamily(TPMS_FAMILY, TPMS_LABEL, DEFAULT_MODE, _structures(TPMS_FAMILY), tuple(TPMS_MORPHOLOGIES), SHARED_STRUCTURE_MODES),
        PreviewFamily(POROUS_FAMILY, POROUS_LABEL, "", tuple(POROUS_ITEMS)),
    )


def _structures(family: str) -> tuple[str, ...]:
    return tuple(str(item) for item in structure_items_for_family(family))


def _lattice_structures() -> tuple[str, ...]:
    return tuple(item for item in _structures(LATTICE_FAMILY) if item != CUSTOM_STRUT_ITEM)


def _merge_methods() -> tuple[str, ...]:
    return tuple(merge_method_options())
