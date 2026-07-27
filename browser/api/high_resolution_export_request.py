from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_request import PreviewRequest, parse_preview_request
from services.result import Result


HIGH_RESOLUTION_STL_FORMAT = "stl"


@dataclass(frozen=True)
class HighResolutionExportRequest:
    """Validated high-resolution export command and source model request."""

    export_format: str
    model_request: PreviewRequest


def parse_high_resolution_export_request(
    payload: Any,
    family_catalog: PreviewFamilyCatalog,
) -> Result[HighResolutionExportRequest]:
    """Validate a server-generated high-resolution export request."""
    if not isinstance(payload, dict):
        return Result.fail("High-resolution export request must be a JSON object.")
    if str(payload.get("format", "")).lower() != HIGH_RESOLUTION_STL_FORMAT:
        return Result.fail("Only RAM-bounded high-resolution STL export is supported.")
    parsed = parse_preview_request(payload.get("request"), family_catalog)
    if not parsed.is_success or parsed.value is None:
        return Result.fail(parsed.error or "Invalid high-resolution model request.")
    return Result.ok(HighResolutionExportRequest(HIGH_RESOLUTION_STL_FORMAT, parsed.value))

