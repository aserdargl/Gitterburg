from __future__ import annotations

import math

SUBD_MAX_PASSES = 3
SUBD_OUTPUT_FACE_BUDGET = 2_000_000
SUBD_FACE_MULTIPLIER = 4


def subdivision_pass_count(face_count: int) -> int:
    """Return safe Loop subdivision passes for the current face count."""
    if face_count <= 0 or face_count > SUBD_OUTPUT_FACE_BUDGET:
        return 0
    capacity = SUBD_OUTPUT_FACE_BUDGET // face_count
    if capacity < SUBD_FACE_MULTIPLIER:
        return 0
    passes = int(math.log(capacity, SUBD_FACE_MULTIPLIER))
    return min(SUBD_MAX_PASSES, passes)
