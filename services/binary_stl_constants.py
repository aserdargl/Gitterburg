"""Constants for incremental binary STL output."""

import numpy as np


BINARY_STL_HEADER_BYTES = 80
BINARY_STL_COUNT_BYTES = 4
BINARY_STL_MIN_NORMAL_LENGTH = 1.0e-12
BINARY_STL_TRIANGLE_DTYPE = np.dtype(
    [
        ("normal", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("v3", "<f4", (3,)),
        ("attr", "<u2"),
    ]
)

