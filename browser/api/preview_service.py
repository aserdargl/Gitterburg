from __future__ import annotations

from services.result import Result
from browser.api.full_generation_values import with_full_generation
from browser.api.model_generation_service import BrowserModelGenerationService
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_generation_values import generation_mode, generation_values
from browser.api.preview_mesh import PreviewMesh
from browser.api.preview_request import PreviewRequest
from browser.api.preview_generation_values import point_budget


class PreviewService:
    """Runs browser preview requests through the shared model generator port."""

    def __init__(
        self,
        generation_service: BrowserModelGenerationService,
        family_catalog: PreviewFamilyCatalog,
    ) -> None:
        self._generation_service = generation_service
        self._family_catalog = family_catalog

    @property
    def family_catalog(self) -> PreviewFamilyCatalog:
        """Return the injected family catalog used for request validation."""
        return self._family_catalog

    def generate(self, request: PreviewRequest) -> Result[PreviewMesh]:
        """Generate a preview mesh without coupling the browser to desktop UI."""
        return self._generate(request, False)

    def generate_full(self, request: PreviewRequest) -> Result[PreviewMesh]:
        """Generate a full-resolution mesh through the shared engine."""
        return self._generate(request, True)

    def _generate(self, request: PreviewRequest, full: bool) -> Result[PreviewMesh]:
        family = self._family_catalog.find(request.family)
        if family is None:
            return Result.fail("Preview family is not supported.")
        values = generation_values(request)
        return self._generation_service.generate(
            generation_mode(request, family),
            with_full_generation(values) if full else values,
            None if full else point_budget(),
            not full,
        )
