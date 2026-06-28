from __future__ import annotations

from typing import Any, Sequence, TypeVar


SANDWICH_AXIS_KEY = "sandwich_axis"
DEFAULT_SANDWICH_AXIS = "z"
SANDWICH_AXES = ("x", "y", "z")

T = TypeVar("T")


def normalized_sandwich_axis(values: dict[str, Any]) -> str:
    """Return a supported lowercase sandwich axis, defaulting to Z."""
    axis = str(values.get(SANDWICH_AXIS_KEY, DEFAULT_SANDWICH_AXIS)).lower()
    return axis if axis in SANDWICH_AXES else DEFAULT_SANDWICH_AXIS


def sandwich_axis_index(axis: str) -> int:
    """Return the coordinate index for a normalized sandwich axis."""
    return SANDWICH_AXES.index(axis if axis in SANDWICH_AXES else DEFAULT_SANDWICH_AXIS)


def axis_value(values: Sequence[T], axis: str) -> T:
    """Return the sequence value associated with the selected axis."""
    return values[sandwich_axis_index(axis)]


def with_axis_increment(values: Sequence[float], axis: str, amount: float) -> list[float]:
    """Return a copy with an increment applied only to the selected axis."""
    result = [float(value) for value in values]
    result[sandwich_axis_index(axis)] += float(amount)
    return result


def with_axis_offset(values: Sequence[float], axis: str, amount: float) -> tuple[float, float, float]:
    """Return a three-axis offset with an addition on the selected axis."""
    result = with_axis_increment(values, axis, amount)
    return (result[0], result[1], result[2])

