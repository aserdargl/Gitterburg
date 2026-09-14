"""Central command availability rules for the CAD prototype."""

from .constants import (
    COMMAND_BOX,
    COMMAND_CHAMFER, COMMAND_CIRCLE, COMMAND_CUT, COMMAND_EXTRUDE,
    COMMAND_CYLINDER,
    COMMAND_FILLET, COMMAND_FINISH_SKETCH, COMMAND_FIT_VIEW,
    COMMAND_MOVE, COMMAND_RECTANGLE, COMMAND_SPHERE, COMMAND_START_SKETCH,
    COMMAND_RECOMPUTE, COMMAND_REDO, COMMAND_UNDO,
    COMMAND_LOFT, COMMAND_PATTERN, COMMAND_REVOLVE, COMMAND_SHELL, COMMAND_SWEEP,
)
from .models import CommandContext, DocumentMode


def command_availability(context: CommandContext) -> dict[str, bool]:
    """Return enabled state for every prototype command."""
    sketch_edit = context.mode is DocumentMode.SKETCH_EDIT
    feature_ready = not sketch_edit
    return {
        COMMAND_START_SKETCH: context.plane_selected and not sketch_edit,
        COMMAND_RECTANGLE: sketch_edit,
        COMMAND_CIRCLE: sketch_edit,
        COMMAND_FINISH_SKETCH: sketch_edit and context.has_profile,
        COMMAND_EXTRUDE: feature_ready,
        COMMAND_CUT: feature_ready,
        COMMAND_FILLET: feature_ready,
        COMMAND_CHAMFER: feature_ready,
        COMMAND_BOX: not sketch_edit,
        COMMAND_CYLINDER: not sketch_edit,
        COMMAND_SPHERE: not sketch_edit,
        COMMAND_MOVE: feature_ready,
        COMMAND_UNDO: context.can_undo,
        COMMAND_REDO: context.can_redo,
        COMMAND_RECOMPUTE: context.has_solid,
        COMMAND_REVOLVE: feature_ready,
        COMMAND_SWEEP: feature_ready,
        COMMAND_LOFT: feature_ready,
        COMMAND_SHELL: feature_ready,
        COMMAND_PATTERN: feature_ready,
        COMMAND_FIT_VIEW: True,
    }
