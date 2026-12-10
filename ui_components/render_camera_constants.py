"""Constants for the main preview camera projection policy."""

ISO_CAMERA_VIEW = "Iso"
ORTHO_CAMERA_VIEW = "Ortho"
RENDER_PRESENTATION_CAMERA_VIEW = "iso"
RENDER_VIEW_BUTTON_TOOLTIP = "Open advanced render preview"
CAMERA_VIEW_BUTTON_NAMES = (
    "Front", "Back", "R-Side", "L-Side", "Top", "Bottom",
    ISO_CAMERA_VIEW, ORTHO_CAMERA_VIEW,
)
CAMERA_VIEW_BUTTON_LABELS = {
    "Front": "Front",
    "Back": "Back",
    "R-Side": "Right",
    "L-Side": "Left",
    "Top": "Top",
    "Bottom": "Bottom",
    ISO_CAMERA_VIEW: "ISO",
    ORTHO_CAMERA_VIEW: "ORTHO",
}
CAMERA_VIEW_BUTTON_ICONS = {
    "Front": "camera_front.svg",
    "Back": "camera_back.svg",
    "R-Side": "camera_right.svg",
    "L-Side": "camera_left.svg",
    "Top": "camera_top.svg",
    "Bottom": "camera_bottom.svg",
    ISO_CAMERA_VIEW: "camera_iso.svg",
    ORTHO_CAMERA_VIEW: "camera_ortho.svg",
}
CAMERA_VIEW_PAIR_SPACING = 5
CAMERA_VIEW_PAIR_BUTTON_WIDTH = 34
CAMERA_VIEW_CONTROL_WIDTH = 2 * CAMERA_VIEW_PAIR_BUTTON_WIDTH + CAMERA_VIEW_PAIR_SPACING
CAMERA_VIEW_ROW_SPACING = 2
CAMERA_VIEW_BUTTON_HEIGHT = 25
CAMERA_VIEW_ICON_SIZE = 18
CURSOR_ZOOM_WHEEL_DELTA = 120
CURSOR_ZOOM_STEP_FACTOR = 1.1
CURSOR_ZOOM_MIN_PARALLEL_SCALE = 1e-6
CAMERA_VIEW_AXIS_NAMES = {
    "Front": "Y",
    "Back": "Y'",
    "R-Side": "X",
    "L-Side": "X'",
    "Top": "Z",
    "Bottom": "Z'",
}
CAMERA_AXIS_DIRECTIONS = {
    (1, 0, 0): "X", (-1, 0, 0): "X'",
    (0, 1, 0): "Y", (0, -1, 0): "Y'",
    (0, 0, 1): "Z", (0, 0, -1): "Z'",
}
