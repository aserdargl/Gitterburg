from __future__ import annotations

from typing import Any

from services.model_generator_protocol import ModelGeneratorProtocol
from services.result import Result
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.compute_backend_policy import is_accelerated_compute_backend
from browser.api.preview_mesh import MeshTopologyAnalyzer, PreviewMesh, preview_mesh_from_model


class BrowserModelGenerationService:
    """Run browser model requests through the injected production engine."""

    def __init__(
        self,
        generator: ModelGeneratorProtocol,
        topology_analyzer: MeshTopologyAnalyzer,
    ) -> None:
        self._generator = generator
        self._topology_analyzer = topology_analyzer

    def generate(
        self,
        mode: str,
        values: dict[str, Any],
        point_budget: int | None,
        is_preview: bool,
    ) -> Result[PreviewMesh]:
        """Generate and serialize one browser model."""
        result = self._generate(mode, values, point_budget, is_preview)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "Model generation failed.")
        preview = preview_mesh_from_model(result.value, self._topology_analyzer)
        if (
            not is_accelerated_compute_backend(preview.compute_backend)
            or preview.is_solid
        ):
            return Result.ok(preview)
        return self._retry_on_cpu(mode, values, point_budget, is_preview)

    def _generate(self, mode, values, point_budget, is_preview) -> Result:
        return self._generator.generate(
            mode, values, None, point_budget, None, is_preview,
        )

    def _retry_on_cpu(self, mode, values, point_budget, is_preview) -> Result[PreviewMesh]:
        cpu_values = {
            **values,
            COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_CPU,
        }
        result = self._generate(mode, cpu_values, point_budget, is_preview)
        if not result.is_success or result.value is None:
            return Result.fail(result.error or "CPU mesh fallback failed.")
        preview = preview_mesh_from_model(result.value, self._topology_analyzer)
        return Result.ok(preview)
