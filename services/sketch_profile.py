from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SketchProfile:
    """Closed 2D sketch profile stored in millimeters."""

    name: str
    points: tuple[tuple[float, float], ...]

    def normalized(self) -> "SketchProfile":
        """Return the profile with counter-clockwise point order."""
        if _signed_area(self.points) >= 0.0:
            return self
        return SketchProfile(self.name, tuple(reversed(self.points)))


def profile_area(points: tuple[tuple[float, float], ...]) -> float:
    """Return the absolute area of a closed 2D point loop."""
    return abs(_signed_area(points))


def _signed_area(points: tuple[tuple[float, float], ...]) -> float:
    pairs = zip(points, points[1:] + points[:1])
    return sum((x1 * y2) - (x2 * y1) for (x1, y1), (x2, y2) in pairs) / 2.0

