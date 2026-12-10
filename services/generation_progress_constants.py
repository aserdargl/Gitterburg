from __future__ import annotations

GENERATION_PROGRESS_START_PERCENT = 0
GENERATION_PROGRESS_COMPLETE_PERCENT = 100
GENERATION_PROGRESS_FINAL_MODEL_PERCENT = 92
GENERATION_PROGRESS_VIEWPORT_BUILD_PERCENT = 97
GENERATION_PROGRESS_RENDER_PERCENT = 99
GENERATION_PREVIEW_VERIFICATION_STAGE = "verifying preview"

GENERATION_STAGE_PERCENTAGES = {
    "initialization": 2,
    "input validation": 5,
    "advanced porous generator": 12,
    "streamed generation": 8,
    "grid creation": 12,
    "imported boundary mask": 18,
    "scalar field evaluation": 30,
    "thickness field calculation": 55,
    "mesh extraction": 72,
    "mesh statistics": 88,
    "multiple assembly": 90,
    "final model assembly": GENERATION_PROGRESS_FINAL_MODEL_PERCENT,
    "surface mesh finalization": 94,
    GENERATION_PREVIEW_VERIFICATION_STAGE: 93,
    "ready for viewport": 96,
    "completed": GENERATION_PROGRESS_COMPLETE_PERCENT,
}

STREAM_GRADIENT_PROGRESS_RANGE = (10, 24)
STREAM_THRESHOLD_PROGRESS_RANGE = (10, 27)
STREAM_THRESHOLD_REDUCTION_PERCENT = 28
STREAM_THICKNESS_ESTIMATE_PERCENT = 29
STREAM_MESH_PROGRESS_RANGE = (30, 90)
STREAM_EXPORT_PROGRESS_RANGE = (10, 94)
STREAM_FINALIZATION_PERCENT = GENERATION_PROGRESS_FINAL_MODEL_PERCENT
TILED_FIELD_PROGRESS_RANGE = (12, 72)
TILED_VALIDATION_PROGRESS_RANGE = (73, 88)

# User-facing wording for the internal streamed (block-by-block) stage names.
# Internal names stay unchanged because progress percentages are keyed on them.
STREAM_STAGE_DISPLAY_NAMES = {
    "streamed generation": "Block generation",
    "stream gradient brick": "Gradient field, block",
    "stream threshold brick": "Lattice field, block",
    "stream threshold reduction": "Merging field ranges",
    "stream thickness estimate": "Estimating wall thickness",
    "stream mesh brick": "Meshing block",
    "stream export brick": "Exporting block",
    "stream finalization": "Assembling blocks",
}
