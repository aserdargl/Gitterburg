from __future__ import annotations

from dataclasses import dataclass

from services.academic_generation_status_constants import (
    ACADEMIC_STATUS_TEMPLATE,
    ACADEMIC_STATUS_WHITESPACE,
)


@dataclass(frozen=True)
class AcademicGenerationStatusInput:
    """Data required to describe the academic basis of a generation result."""

    operation: str
    descriptor: str
    details: str


def build_academic_generation_status(status_input: AcademicGenerationStatusInput) -> str:
    """Return the applied method and equations as a single status-bar suffix."""
    details = _compact_text(status_input.details)
    if not details:
        return ""
    summary = ACADEMIC_STATUS_TEMPLATE.format(
        operation=_compact_text(status_input.operation),
        descriptor=_compact_text(status_input.descriptor),
        details=details,
    )
    return summary


def _compact_text(value: str) -> str:
    return ACADEMIC_STATUS_WHITESPACE.join(str(value).split())
