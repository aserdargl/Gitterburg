"""Command metadata used by the CAD prototype ribbon."""

from dataclasses import dataclass

from .constants import (
    BOOLEAN_RESULT_MODES, COMMAND_BOX,
    COMMAND_CHAMFER, COMMAND_CIRCLE, COMMAND_CUT, COMMAND_EXTRUDE,
    COMMAND_CYLINDER,
    COMMAND_FILLET, COMMAND_FINISH_SKETCH, COMMAND_FIT_VIEW,
    COMMAND_MOVE, COMMAND_RECTANGLE, COMMAND_SPHERE, COMMAND_START_SKETCH,
    COMMAND_RECOMPUTE, COMMAND_REDO, COMMAND_UNDO,
    COMMAND_LOFT, COMMAND_PATTERN, COMMAND_REVOLVE, COMMAND_SHELL, COMMAND_SWEEP,
    DEFAULT_BOX_DEPTH_MM, DEFAULT_BOX_HEIGHT_MM, DEFAULT_BOX_WIDTH_MM,
    DEFAULT_CUT_DEPTH_MM, DEFAULT_EXTRUDE_DEPTH_MM, DEFAULT_FILLET_RADIUS_MM,
    DEFAULT_CHAMFER_DISTANCE_MM, DEFAULT_CYLINDER_HEIGHT_MM,
    DEFAULT_CYLINDER_RADIUS_MM, DEFAULT_SPHERE_RADIUS_MM, DEFAULT_TRANSLATION_MM,
    DEFAULT_LOFT_HEIGHT_MM, DEFAULT_LOFT_SCALE, DEFAULT_PATTERN_COUNT,
    DEFAULT_PATTERN_SPACING_MM, DEFAULT_REVOLVE_ANGLE_DEG,
    DEFAULT_SHELL_THICKNESS_MM, DEFAULT_SWEEP_LENGTH_MM, DEFAULT_SWEEP_RISE_MM,
)


@dataclass(frozen=True)
class CommandDefinition:
    """Describe one visible command in the prototype ribbon."""

    identifier: str
    label: str
    tooltip: str


@dataclass(frozen=True)
class ParameterField:
    """Describe one numeric PropertyManager input."""

    identifier: str
    label: str
    default_value: float


@dataclass(frozen=True)
class ParameterDefinition:
    """Describe one parameterized command shown in PropertyManager."""

    title: str
    message: str
    fields: tuple[ParameterField, ...]
    result_modes: tuple[str, ...] = ()


def _field(identifier: str, label: str, default_value: float) -> ParameterField:
    return ParameterField(identifier, label, default_value)


def _position_fields() -> tuple[ParameterField, ...]:
    return tuple(_field(axis.lower(), axis, DEFAULT_TRANSLATION_MM) for axis in ("X", "Y", "Z"))


COMMAND_TABS = {
    "Sketch": (
        CommandDefinition(COMMAND_START_SKETCH, "Start Sketch", "Create a sketch on the selected XY plane"),
        CommandDefinition(COMMAND_RECTANGLE, "Rectangle", "Draw a rectangle with two mouse clicks"),
        CommandDefinition(COMMAND_CIRCLE, "Circle", "Draw a circle with center and radius clicks"),
        CommandDefinition(COMMAND_FINISH_SKETCH, "Finish Sketch", "Finish the active sketch"),
    ),
    "3D Features": (
        CommandDefinition(COMMAND_EXTRUDE, "Extrude", "Extrude the closed sketch profile"),
        CommandDefinition(COMMAND_CUT, "Cut", "Cut the selected sketch profile from the current body"),
        CommandDefinition(COMMAND_FILLET, "Fillet", "Round the current body's edges"),
        CommandDefinition(COMMAND_CHAMFER, "Chamfer", "Chamfer the current body's edges"),
        CommandDefinition(COMMAND_MOVE, "Move", "Translate the current exact CAD body"),
        CommandDefinition(COMMAND_REVOLVE, "Revolve", "Revolve a selected sketch around its Y axis"),
        CommandDefinition(COMMAND_SWEEP, "Sweep", "Sweep a selected sketch along an arc"),
        CommandDefinition(COMMAND_LOFT, "Loft", "Loft a selected sketch to a scaled section"),
        CommandDefinition(COMMAND_SHELL, "Shell", "Shell the body through the selected BRep face"),
        CommandDefinition(COMMAND_PATTERN, "Pattern", "Create a fused linear body pattern"),
    ),
    "Primitives": (
        CommandDefinition(COMMAND_BOX, "Box", "Create or combine an exact CAD box"),
        CommandDefinition(COMMAND_CYLINDER, "Cylinder", "Create or combine an exact CAD cylinder"),
        CommandDefinition(COMMAND_SPHERE, "Sphere", "Create or combine an exact CAD sphere"),
    ),
    "View": (
        CommandDefinition(COMMAND_FIT_VIEW, "Fit", "Fit the model in the viewport"),
    ),
    "Edit": (
        CommandDefinition(COMMAND_UNDO, "Undo", "Undo the last document change"),
        CommandDefinition(COMMAND_REDO, "Redo", "Redo the last undone document change"),
        CommandDefinition(COMMAND_RECOMPUTE, "Recompute", "Rebuild exact CAD history"),
    ),
}

PARAMETER_COMMANDS = {
    COMMAND_EXTRUDE: ParameterDefinition("Extrude", "Select a sketch and set the additive depth.", (_field("depth", "Depth", DEFAULT_EXTRUDE_DEPTH_MM),)),
    COMMAND_CUT: ParameterDefinition("Cut", "Select a sketch and set the removal depth.", (_field("depth", "Depth", DEFAULT_CUT_DEPTH_MM),)),
    COMMAND_FILLET: ParameterDefinition("Fillet", "Round all current solid edges.", (_field("radius", "Radius", DEFAULT_FILLET_RADIUS_MM),)),
    COMMAND_CHAMFER: ParameterDefinition("Chamfer", "Chamfer all current solid edges.", (_field("distance", "Distance", DEFAULT_CHAMFER_DISTANCE_MM),)),
    COMMAND_BOX: ParameterDefinition("Box", "Create an exact rectangular BRep solid.", (
        _field("width", "Width", DEFAULT_BOX_WIDTH_MM), _field("depth", "Depth", DEFAULT_BOX_DEPTH_MM),
        _field("height", "Height", DEFAULT_BOX_HEIGHT_MM), *_position_fields(),
    ), BOOLEAN_RESULT_MODES),
    COMMAND_CYLINDER: ParameterDefinition("Cylinder", "Create an exact cylindrical BRep solid.", (
        _field("radius", "Radius", DEFAULT_CYLINDER_RADIUS_MM),
        _field("height", "Height", DEFAULT_CYLINDER_HEIGHT_MM), *_position_fields(),
    ), BOOLEAN_RESULT_MODES),
    COMMAND_SPHERE: ParameterDefinition("Sphere", "Create an exact spherical BRep solid.", (
        _field("radius", "Radius", DEFAULT_SPHERE_RADIUS_MM), *_position_fields(),
    ), BOOLEAN_RESULT_MODES),
    COMMAND_MOVE: ParameterDefinition("Move", "Translate the current exact CAD body.", _position_fields()),
    COMMAND_REVOLVE: ParameterDefinition("Revolve", "Select a sketch and set the revolution angle.", (
        _field("angle", "Angle", DEFAULT_REVOLVE_ANGLE_DEG),
    )),
    COMMAND_SWEEP: ParameterDefinition("Sweep", "Select a sketch and define the arc path.", (
        _field("length", "Length", DEFAULT_SWEEP_LENGTH_MM),
        _field("rise", "Rise", DEFAULT_SWEEP_RISE_MM),
    )),
    COMMAND_LOFT: ParameterDefinition("Loft", "Select a sketch and define its offset section.", (
        _field("height", "Height", DEFAULT_LOFT_HEIGHT_MM),
        _field("scale", "Scale", DEFAULT_LOFT_SCALE),
    )),
    COMMAND_SHELL: ParameterDefinition("Shell", "Select a BRep face, then set inward thickness.", (
        _field("thickness", "Thickness", DEFAULT_SHELL_THICKNESS_MM),
    )),
    COMMAND_PATTERN: ParameterDefinition("Pattern", "Fuse translated copies of the current body.", (
        _field("count", "Count", DEFAULT_PATTERN_COUNT),
        _field("x", "X Spacing", DEFAULT_PATTERN_SPACING_MM),
        _field("y", "Y Spacing", 0.0), _field("z", "Z Spacing", 0.0),
    )),
}

FEATURE_TYPE_COMMANDS = {
    "Extrude": COMMAND_EXTRUDE,
    "Cut": COMMAND_CUT,
    "Fillet": COMMAND_FILLET,
    "Chamfer": COMMAND_CHAMFER,
    "Box": COMMAND_BOX,
    "Cylinder": COMMAND_CYLINDER,
    "Sphere": COMMAND_SPHERE,
    "Move": COMMAND_MOVE,
    "Revolve": COMMAND_REVOLVE,
    "Sweep": COMMAND_SWEEP,
    "Loft": COMMAND_LOFT,
    "Shell": COMMAND_SHELL,
    "Pattern": COMMAND_PATTERN,
}
