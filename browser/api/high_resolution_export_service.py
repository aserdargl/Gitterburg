from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile

from browser.api.export_file_artifact import ExportFileArtifact
from browser.api.high_resolution_export_request import HighResolutionExportRequest
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_generation_values import generation_mode, generation_values
from services.result import Result


StreamedExporter = Callable[[str, dict, Path], Result[int]]
STL_CONTENT_TYPE = "model/stl"
STL_FILENAME = "gitterburg-high-resolution.stl"
STL_SUFFIX = ".stl"


class HighResolutionExportService:
    """Generate file-backed exports without returning a full viewport mesh."""

    def __init__(
        self,
        family_catalog: PreviewFamilyCatalog,
        streamed_exporter: StreamedExporter,
    ) -> None:
        self._family_catalog = family_catalog
        self._streamed_exporter = streamed_exporter

    def export(
        self,
        request: HighResolutionExportRequest,
    ) -> Result[ExportFileArtifact]:
        """Generate one exact STL directly into a temporary streamed file."""
        family = self._family_catalog.find(request.model_request.family)
        if family is None:
            return Result.fail("Preview family is not supported.")
        path = _temporary_stl_path()
        mode = generation_mode(request.model_request, family)
        result = self._streamed_exporter(
            mode, generation_values(request.model_request), path,
        )
        if not result.is_success:
            path.unlink(missing_ok=True)
            return Result.fail(result.error or "High-resolution STL export failed.")
        return Result.ok(ExportFileArtifact(path, STL_CONTENT_TYPE, STL_FILENAME))


def _temporary_stl_path() -> Path:
    file = NamedTemporaryFile(prefix="gitterburg-", suffix=STL_SUFFIX, delete=False)
    file.close()
    return Path(file.name)

