"""Constants for axis-aligned Region Studio attachments."""

ATTACHMENT_DIRECTIONS = ("X-", "X+", "Y-", "Y+", "Z-", "Z+")
ATTACHMENT_DIRECTION_LABELS = {
    "X-": "X- Left",
    "X+": "X+ Right",
    "Y-": "Y- Front",
    "Y+": "Y+ Back",
    "Z-": "Z- Bottom",
    "Z+": "Z+ Top",
}
ATTACHMENT_AXIS_AND_SIGN = {
    "X-": (0, -1),
    "X+": (0, 1),
    "Y-": (1, -1),
    "Y+": (1, 1),
    "Z-": (2, -1),
    "Z+": (2, 1),
}
ATTACHMENT_TOUCH = "touch"
ATTACHMENT_GAP = "gap"
ATTACHMENT_OVERLAP = "overlap"
ATTACHMENT_PLACEMENTS = (ATTACHMENT_TOUCH, ATTACHMENT_GAP, ATTACHMENT_OVERLAP)
ATTACHMENT_PLACEMENT_LABELS = {
    ATTACHMENT_TOUCH: "Touch",
    ATTACHMENT_GAP: "Gap",
    ATTACHMENT_OVERLAP: "Overlap",
}
ATTACHMENT_MIN_LENGTH_MM = 0.01
ATTACHMENT_MAX_LENGTH_MM = 10_000.0
ATTACHMENT_MIN_DISTANCE_MM = 0.01
ATTACHMENT_MAX_DISTANCE_MM = 1_000.0
ATTACHMENT_OVERLAP_LIMIT_RATIO = 0.95
ATTACHMENT_STRUCTURED_MESH_CELL_RATIO = 0.10
