from __future__ import annotations

from collections.abc import Callable

from services.result import Result
from browser.api.constants import FUSION_MODE
from browser.api.full_generation_values import with_full_generation
from browser.api.fusion_generation_values import fusion_generation_values
from browser.api.fusion_preview_request import FusionPreviewRequest
from browser.api.model_generation_service import BrowserModelGenerationService
from browser.api.preview_mesh import PreviewMesh
from browser.api.preview_generation_values import point_budget


class FusionPreviewService:
    """Runs browser Fusion requests through the shared model generator."""

    def __init__(
        self,
        generation_service: BrowserModelGenerationService,
        merge_method_resolver: Callable[[str], str],
    ) -> None:
        self._generation_service = generation_service
        self._merge_method_resolver = merge_method_resolver

    def generate(self, request: FusionPreviewRequest) -> Result[PreviewMesh]:
        """Generate a two-structure Fusion preview."""
        return self._generate(request, False)

    def generate_full(self, request: FusionPreviewRequest) -> Result[PreviewMesh]:
        """Generate a full-resolution two-structure Fusion mesh."""
        return self._generate(request, True)

    def _generate(self, request: FusionPreviewRequest, full: bool) -> Result[PreviewMesh]:
        method_key = self._merge_method_resolver(request.merge_method)
        values = fusion_generation_values(request, method_key)
        return self._generation_service.generate(
            FUSION_MODE,
            with_full_generation(values) if full else values,
            None if full else point_budget(),
            not full,
        )
