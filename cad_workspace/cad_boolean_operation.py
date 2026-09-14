"""Exact Boolean operation identifiers for CAD solids."""

from enum import Enum


class CadBooleanOperation(str, Enum):
    """Identify an exact BRep Boolean operation."""

    UNION = "union"
    INTERSECTION = "intersection"
    DIFFERENCE = "difference"

