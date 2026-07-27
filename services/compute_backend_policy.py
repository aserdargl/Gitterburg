from services.compute_backend_constants import (
    ACCELERATED_COMPUTE_BACKEND_MARKERS,
)


def is_accelerated_compute_backend(label: str) -> bool:
    """Return whether a single or mixed backend label includes acceleration."""
    return any(marker in label for marker in ACCELERATED_COMPUTE_BACKEND_MARKERS)

