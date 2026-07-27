from __future__ import annotations

from .status_notification_constants import STATUS_ERROR_MARKERS, STATUS_WARNING_MARKERS
from .status_notification_model import StatusSeverity


def classify_status_message(message: str) -> StatusSeverity:
    """Infer severity for legacy status writers that do not declare it."""
    normalized = f" {message.strip().lower()}"
    if any(marker in normalized for marker in STATUS_ERROR_MARKERS):
        return StatusSeverity.ERROR
    if any(marker in normalized for marker in STATUS_WARNING_MARKERS):
        return StatusSeverity.WARNING
    return StatusSeverity.INFORMATION

