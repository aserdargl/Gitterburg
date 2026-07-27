from __future__ import annotations

from typing import Protocol

from services.generation_request import GenerationRequest
from services.generation_request_builder import GenerationRequestBuildInput


class GenerationRequestBuilderProtocol(Protocol):
    """Contract for building typed generation requests."""

    def build(
        self,
        input_data: GenerationRequestBuildInput,
    ) -> GenerationRequest:
        """Build one typed generation request."""
        ...

