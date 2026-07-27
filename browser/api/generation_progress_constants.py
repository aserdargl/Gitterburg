"""Constants for truthful browser generation progress."""

STAGE_PROGRESS: dict[str, tuple[int, str]] = {
    "initialization": (5, "Initializing the generation pipeline"),
    "input validation": (10, "Validating dimensions and generation settings"),
    "advanced porous generator": (18, "Preparing the advanced porous solver"),
    "grid creation": (22, "Creating the numerical grid"),
    "imported boundary mask": (30, "Applying the imported boundary mask"),
    "scalar field evaluation": (42, "Evaluating the structure field"),
    "thickness field calculation": (60, "Calculating the physical thickness field"),
    "mesh extraction": (76, "Extracting the surface mesh"),
    "spinodal print connectivity": (84, "Checking printable Spinodal connectivity"),
    "mesh statistics": (92, "Calculating mesh statistics"),
    "stream finalization": (94, "Finalizing the streamed mesh"),
    "completed": (100, "Generation completed"),
}

STREAM_THRESHOLD_PREFIX = "stream threshold brick"
STREAM_MESH_PREFIX = "stream mesh brick"
SPINODAL_ITERATION_PREFIX = "cahn-hilliard iteration"
STREAM_THRESHOLD_BASE = 12
STREAM_THRESHOLD_SPAN = 28
STREAM_MESH_BASE = 40
STREAM_MESH_SPAN = 50
SPINODAL_BASE = 18
SPINODAL_SPAN = 60
UNKNOWN_STAGE_PERCENT = 3
UNKNOWN_STAGE_DESCRIPTION = "Starting the requested operation"
