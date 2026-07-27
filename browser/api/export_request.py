from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from browser.api.constants import MAX_EXPORT_FACES, MAX_EXPORT_VERTICES, SUPPORTED_SERVER_EXPORT_FORMATS
from services.result import Result


@dataclass(frozen=True)
class ExportRequest:
    """Validated browser mesh export command."""

    export_format: str
    vertices: np.ndarray
    faces: np.ndarray


def parse_export_request(payload: Any) -> Result[ExportRequest]:
    """Validate untrusted browser mesh arrays and export metadata."""
    if not isinstance(payload, dict):
        return Result.fail("Export request must be a JSON object.")
    arrays = _mesh_arrays(payload)
    if not arrays.is_success or arrays.value is None:
        return Result.fail(arrays.error or "Invalid export mesh.")
    vertices, faces = arrays.value
    export_format = str(payload.get("format", "")).lower()
    if export_format not in SUPPORTED_SERVER_EXPORT_FORMATS:
        return Result.fail("Requested export format is not supported by the server.")
    return Result.ok(ExportRequest(export_format, vertices, faces))


def _mesh_arrays(payload: dict[str, Any]) -> Result[tuple[np.ndarray, np.ndarray]]:
    try:
        vertices = np.asarray(payload.get("vertices"), dtype=np.float64).reshape((-1, 3))
        faces = np.asarray(payload.get("indices"), dtype=np.int64).reshape((-1, 3))
    except (TypeError, ValueError):
        return Result.fail("Export vertices and triangle indices must be numeric arrays.")
    error = _mesh_error(vertices, faces)
    return Result.fail(error) if error else Result.ok((vertices, faces))


def _mesh_error(vertices: np.ndarray, faces: np.ndarray) -> str | None:
    if not len(vertices) or not len(faces):
        return "Export mesh cannot be empty."
    if len(vertices) > MAX_EXPORT_VERTICES or len(faces) > MAX_EXPORT_FACES:
        return "Export mesh exceeds the browser safety limit."
    if not np.isfinite(vertices).all():
        return "Export vertices must be finite."
    if int(faces.min()) < 0 or int(faces.max()) >= len(vertices):
        return "Export triangle indices are outside the vertex array."
    return None
