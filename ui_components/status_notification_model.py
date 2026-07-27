from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class StatusSeverity(str, Enum):
    """Describe the visual importance of a status notification."""

    INFORMATION = "information"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class StatusNotification:
    """Store one status message and its semantic severity."""

    message: str
    severity: StatusSeverity

