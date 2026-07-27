from __future__ import annotations

import numpy as np

from browser.api.constants import THREE_MF_EXPORT_CONTENT_TYPE, THREE_MF_EXPORT_FILENAME
from browser.api.export_artifact import ExportArtifact
from services.result import Result
from services.three_mf_package import build_3mf_package


def export_3mf_artifact(vertices: np.ndarray, faces: np.ndarray) -> Result[ExportArtifact]:
    """Export a triangle mesh as a standards-compliant 3MF package."""
    content = build_3mf_package(vertices, faces)
    return Result.ok(ExportArtifact(content, THREE_MF_EXPORT_CONTENT_TYPE, THREE_MF_EXPORT_FILENAME))

