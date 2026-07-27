from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from OCP.Standard import Standard_Failure

from browser.api.constants import STEP_EXPORT_CONTENT_TYPE, STEP_EXPORT_FILENAME
from browser.api.export_artifact import ExportArtifact
from services.result import Result
from services.step_mesh_exporter import export_step_solid


def export_step_artifact(vertices: np.ndarray, faces: np.ndarray) -> Result[ExportArtifact]:
    """Adapt the shared Open CASCADE STEP writer to an in-memory HTTP file."""
    try:
        return Result.ok(_write_step(vertices, faces))
    except (OSError, RuntimeError, Standard_Failure, ValueError) as error:
        return Result.fail(str(error))


def _write_step(vertices: np.ndarray, faces: np.ndarray) -> ExportArtifact:
    with TemporaryDirectory(prefix="gitterburg-step-") as directory:
        path = Path(directory) / STEP_EXPORT_FILENAME
        export_step_solid(path, vertices, faces)
        content = path.read_bytes()
    return ExportArtifact(content, STEP_EXPORT_CONTENT_TYPE, STEP_EXPORT_FILENAME)
