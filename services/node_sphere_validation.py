"""Explicit support boundary for selectable millimeter junction geometry."""

from math import isfinite

from services.lattice_node_catalog import lattice_junction_nodes
from services.node_sphere_constants import (
    NODE_JUNCTION_DEFAULT_SHAPE, NODE_JUNCTION_NONE, NODE_JUNCTION_SHAPE_KEY,
    NODE_JUNCTION_SHAPES, NODE_SPHERE_DIAMETER_KEY, NODE_SPHERE_MODES,
)
from services.result import Result


def validate_node_spheres(mode: str, values: dict) -> Result:
    """Reject invalid junction sizes, shapes, or unsupported transformations."""
    size = float(values.get(NODE_SPHERE_DIAMETER_KEY, 0.0))
    shape = values.get(NODE_JUNCTION_SHAPE_KEY, NODE_JUNCTION_DEFAULT_SHAPE)
    error = _basic_error(shape, size)
    if error:
        return Result.fail(error)
    if size == 0 or shape == NODE_JUNCTION_NONE:
        return Result.ok(None)
    error = _support_error(mode, values)
    return Result.fail(error) if error else Result.ok(None)


def _basic_error(shape: str, size: float) -> str | None:
    if shape not in NODE_JUNCTION_SHAPES:
        return "Unsupported node junction shape."
    if not isfinite(size) or size < 0:
        return "Node junction size must be a finite non-negative number in mm."
    return None


def _support_error(mode: str, values: dict) -> str | None:
    if values.get("lattice_family") != "lattice" or values.get("lattice_variant", "Strut") != "Strut":
        return "Node junction geometry requires a solid Truss Lattice (Strut)."
    transformed = values.get("twist_enabled") or values.get("twist_after_generated")
    if mode not in NODE_SPHERE_MODES or transformed or values.get("gradient_mode") == "cell_pitch":
        return "Node junction geometry supports Normal, Anisotropic and density Gradient without twist."
    if values.get("custom_enabled") or not lattice_junction_nodes(str(values.get("tpms", ""))):
        return "Node junction geometry requires a defined node and beam graph."
    return None

