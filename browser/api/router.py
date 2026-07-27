from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from services.result import Result
from browser.api.application import WebApplication
from browser.api.constants import (
    BINARY_MESH_CONTENT_TYPE,
    CAPABILITIES_PATH,
    EXPORTS_PATH,
    FUSION_MODELS_PATH,
    FUSION_PREVIEWS_PATH,
    HIGH_RESOLUTION_DOWNLOADS_PATH,
    HIGH_RESOLUTION_EXPORTS_PATH,
    JSON_CONTENT_TYPE,
    MODELS_PATH,
    PREVIEWS_PATH,
    PROGRESS_PATH,
)
from browser.api.binary_mesh import encode_preview_mesh
from browser.api.export_request import parse_export_request
from browser.api.fusion_preview_request import parse_fusion_preview_request
from browser.api.preview_request import parse_preview_request
from browser.api.high_resolution_export_request import (
    parse_high_resolution_export_request,
)


@dataclass(frozen=True)
class ApiResponse:
    """Transport-neutral HTTP response data."""

    status: int
    payload: dict[str, Any] | bytes
    content_type: str = JSON_CONTENT_TYPE
    filename: str | None = None
    file_path: Path | None = None
    remove_file_after_send: bool = False


class WebApiRouter:
    """Routes HTTP-shaped requests to web application use cases."""

    def __init__(self, application: WebApplication) -> None:
        self._application = application

    def get(self, path: str) -> ApiResponse:
        """Handle a supported read request."""
        if path == CAPABILITIES_PATH:
            return ApiResponse(200, self._application.capabilities.get())
        if path == PROGRESS_PATH:
            return ApiResponse(200, self._application.generation_progress.get())
        if path.startswith(f"{HIGH_RESOLUTION_DOWNLOADS_PATH}/"):
            return self._download(path)
        return ApiResponse(404, {"error": "API route not found."})

    def post(self, path: str, payload: Any) -> ApiResponse:
        """Handle a supported command request."""
        if path == EXPORTS_PATH:
            return self._export(payload)
        if path == HIGH_RESOLUTION_EXPORTS_PATH:
            return self._high_resolution_export(payload)
        if path == FUSION_PREVIEWS_PATH:
            return self._fusion(payload, False)
        if path == FUSION_MODELS_PATH:
            return self._fusion(payload, True)
        if path == PREVIEWS_PATH:
            return self._preview(payload, False)
        if path == MODELS_PATH:
            return self._preview(payload, True)
        return ApiResponse(404, {"error": "API route not found."})

    def _preview(self, payload: Any, full: bool) -> ApiResponse:
        parsed = self._parse_preview(payload)
        if not parsed.is_success or parsed.value is None:
            return ApiResponse(400, {"error": parsed.error})
        handler = self._application.previews.generate_full if full else self._application.previews.generate
        return _preview_response(handler(parsed.value))

    def _export(self, payload: Any) -> ApiResponse:
        parsed = parse_export_request(payload)
        if not parsed.is_success or parsed.value is None:
            return ApiResponse(400, {"error": parsed.error})
        result = self._application.exports.export(parsed.value)
        if not result.is_success or result.value is None:
            return ApiResponse(422, {"error": result.error})
        artifact = result.value
        return ApiResponse(200, artifact.content, artifact.content_type, artifact.filename)

    def _high_resolution_export(self, payload: Any) -> ApiResponse:
        service = self._application.high_resolution_exports
        if service is None:
            return ApiResponse(503, {"error": "High-resolution export is unavailable."})
        parsed = parse_high_resolution_export_request(
            payload, self._application.previews.family_catalog,
        )
        if not parsed.is_success or parsed.value is None:
            return ApiResponse(400, {"error": parsed.error})
        result = service.export(parsed.value)
        if not result.is_success or result.value is None:
            return ApiResponse(422, {"error": result.error})
        artifact = result.value
        downloads = self._application.export_downloads
        if downloads is None:
            artifact.path.unlink(missing_ok=True)
            return ApiResponse(503, {"error": "Export download storage is unavailable."})
        token = downloads.add(artifact)
        return ApiResponse(200, {"downloadUrl": f"{HIGH_RESOLUTION_DOWNLOADS_PATH}/{token}"})

    def _download(self, path: str) -> ApiResponse:
        downloads = self._application.export_downloads
        token = path.rsplit("/", maxsplit=1)[-1]
        artifact = None if downloads is None else downloads.take(token)
        if artifact is None:
            return ApiResponse(404, {"error": "Export download was not found."})
        return ApiResponse(
            200, b"", artifact.content_type, artifact.filename,
            artifact.path, artifact.remove_after_send,
        )

    def _parse_preview(self, payload: Any):
        return parse_preview_request(payload, self._application.previews.family_catalog)

    def _fusion(self, payload: Any, full: bool) -> ApiResponse:
        capabilities = self._application.capabilities.get()
        methods = tuple(capabilities["fusion"]["mergeMethods"])
        parsed = parse_fusion_preview_request(payload, self._application.previews.family_catalog, methods)
        if not parsed.is_success or parsed.value is None:
            return ApiResponse(400, {"error": parsed.error})
        service = self._application.fusion_previews
        handler = service.generate_full if full else service.generate
        return _preview_response(handler(parsed.value))


def _preview_response(result: Result) -> ApiResponse:
    if not result.is_success or result.value is None:
        return ApiResponse(422, {"error": result.error or "Preview generation failed."})
    return ApiResponse(200, encode_preview_mesh(result.value), BINARY_MESH_CONTENT_TYPE)
