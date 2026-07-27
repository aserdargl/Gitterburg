from __future__ import annotations

from collections.abc import Callable

import numpy as np

from browser.api.constants import STEP_EXPORT_FORMAT
from browser.api.export_artifact import ExportArtifact
from browser.api.export_request import ExportRequest
from browser.api.preview_mesh import MeshTopologyAnalyzer
from services.result import Result


ExportHandler = Callable[[np.ndarray, np.ndarray], Result[ExportArtifact]]


class ExportService:
    """Dispatch validated browser exports through injected format adapters."""

    def __init__(
        self,
        step_handler: ExportHandler,
        three_mf_handler: ExportHandler,
        topology_analyzer: MeshTopologyAnalyzer,
    ) -> None:
        self._step_handler = step_handler
        self._three_mf_handler = three_mf_handler
        self._topology_analyzer = topology_analyzer

    def export(self, request: ExportRequest) -> Result[ExportArtifact]:
        """Export a browser mesh through its configured format adapter."""
        if request.export_format != STEP_EXPORT_FORMAT:
            return self._three_mf_handler(request.vertices, request.faces)
        topology = self._topology_analyzer(request.vertices, request.faces)
        if not topology.is_solid:
            return Result.fail("STEP export requires a closed, manifold volume mesh.")
        return self._step_handler(request.vertices, request.faces)
