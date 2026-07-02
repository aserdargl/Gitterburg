COSINE_MERGE_KEY = "cosine"
COSINE_MERGE_DISPLAY_NAME = "Raised Cosine Transition"
COSINE_MERGE_DESCRIPTION = "Monotonic cosine-based transition between adjacent structures."
COSINE_MERGE_EQUATION = "F(x) = (1-w)F1 + wF2, where w = (1 - cos(pi t)) / 2."
COSINE_MERGE_ACADEMIC_NOTE = (
    "Uses a raised-cosine weight with zero endpoint slope to create a smooth, "
    "non-oscillatory transition between neighboring implicit fields."
)
COSINE_BLEND_WIDTH_DEFAULT = 0.18
COSINE_BLEND_WIDTH_MINIMUM = 0.001
COSINE_BLEND_WIDTH_MAXIMUM = 2.0
COSINE_CENTER_SHIFT_DEFAULT = 0.0
COSINE_CENTER_SHIFT_MINIMUM = -1.0
COSINE_CENTER_SHIFT_MAXIMUM = 1.0

