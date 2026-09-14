"""Constants for validated STEP solid exports."""

from __future__ import annotations

from branding import active_brand

STEP_SOLID_EXPORT_DEFAULT_FILENAME = f"{active_brand().export_prefix}_solid.step"
STEP_SOLID_EXPORT_FILTER = "STEP Geometry (*.step *.stp)"
STEP_SOLID_EXPORT_PRODUCT_NAME = f"{active_brand().display_name} Solid"
STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM = 1.0e-6
STEP_SOLID_EXPORT_TITLE = "STEP Export"

STEP_WORKER_FLAG = "--step-export-worker"
STEP_WORKER_MODULE = "services.step_export_worker"
STEP_WORKER_TEMP_PREFIX = "gitterburg-step-"
STEP_WORKER_POLL_SECONDS = 0.1
STEP_WORKER_PROGRESS_INTERVAL = 500
STEP_WORKER_VERTICES = "vertices.npy"
STEP_WORKER_FACES = "faces.npy"
STEP_WORKER_OUTPUT = "solid.step"
STEP_WORKER_STATUS = "status.jsonl"
STEP_WORKER_LOG = "worker.log"
STEP_WORKER_LOG_TAIL_BYTES = 2000
STEP_STAGE_PREPARING = "STEP: preparing mesh"
STEP_STAGE_CHECKING = "STEP: checking closed surfaces"
STEP_STAGE_FACES = "STEP: creating faces {current}/{total}"
STEP_STAGE_SEWING = "STEP: joining surfaces"
STEP_STAGE_TRANSFORMING = "STEP: restoring physical coordinates"
STEP_STAGE_ORIENTING = "STEP: orienting solid"
STEP_STAGE_COMPARING = "STEP: comparing optimized geometry"
STEP_STAGE_OPTIMIZING = "STEP: merging coplanar faces"
STEP_STAGE_VALIDATING = "STEP: validating solid"
STEP_STAGE_TRANSFER = "STEP: transferring geometry"
STEP_STAGE_WRITING = "STEP: writing file"
STEP_STAGE_COMPLETE = "STEP: complete"
STEP_WORKER_FAILURE = "STEP export process failed (exit {code}). {detail}"
STEP_OPEN_MESH_ERROR = "STEP requires a closed surface: {boundary} open edges, {nonmanifold} non-manifold edges."
