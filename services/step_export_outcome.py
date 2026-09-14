"""Completed STEP destination and verified geometry report."""

from dataclasses import dataclass

from services.step_geometry_constants import STEP_SURFACE_NOTICE
from services.step_quad_constants import QUAD_SURFACE_NOTICE


@dataclass(frozen=True)
class StepExportOutcome:
    """Carry the actual representation to the UI without losing the file path."""

    path: str
    report: dict

    def __str__(self) -> str:
        """Return the destination for file notifications."""
        return self.path

    @property
    def summary(self) -> str:
        """Describe the verified topology rather than promising a solid."""
        if self.report["representation"] == "native":
            return f"Native STEP: {self.report['solids']} solids, {self.report['faces']} faces."
        if self.report["representation"] == "spline":
            return QUAD_SURFACE_NOTICE.format(**self.report)
        return STEP_SURFACE_NOTICE.format(**self.report)

