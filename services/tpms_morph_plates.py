"""Fuse solid end plates into the Morph signed field after solving the core."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index
from services.sandwich_dimensions import panel_dimension_problem, panel_dimensions
from services.sandwich_rounding import rounded_sandwich_union
from services.sandwich_rounding_constants import SANDWICH_ROUNDING_KEY


PLATE_INTERFACE_TOLERANCE_MM = 1e-5


@dataclass(frozen=True)
class MorphPlates:
    bottom: float
    top: float
    overlap: float
    axis: int = 2
    spans: tuple[float, float, float] | None = None
    rounding: float = 0.

    @classmethod
    def from_values(cls, values, core_dimensions):
        if "sandwich_enabled" in values:
            if not values["sandwich_enabled"]:
                return None
            axis = normalized_sandwich_axis(values)
            if problem := panel_dimension_problem(core_dimensions, values, axis):
                raise ValueError(problem)
            thickness = float(values.get("sandwich_thickness", 0.))
            if not isfinite(thickness) or thickness <= 0:
                raise ValueError("Sandwich panel thickness must be finite and greater than zero.")
            rounding = float(values.get(SANDWICH_ROUNDING_KEY, 0.))
            if not isfinite(rounding) or rounding < 0:
                raise ValueError("Sandwich rounding radius must be finite and nonnegative.")
            plates = cls(thickness, thickness, 0., sandwich_axis_index(axis),
                         panel_dimensions(core_dimensions, values, axis), rounding)
            if not all(map(isfinite, plates.dimensions(core_dimensions))):
                raise ValueError("The overall Morph dimensions must be finite.")
            return plates

        # Keep older generation requests readable, including asymmetric plates.
        height = core_dimensions[2]
        bottom = values.get("morph_plate_bottom", False)
        top = values.get("morph_plate_top", False)
        if not (bottom or top):
            return None
        overlap = float(values.get("morph_plate_overlap", 0.))
        if not isfinite(overlap) or overlap < 0:
            raise ValueError("Plate connection depth must be finite and nonnegative.")
        thicknesses = []
        for side, enabled in (("bottom", bottom), ("top", top)):
            thickness = float(values.get(f"morph_plate_{side}_thickness", 0.)) if enabled else 0.
            if enabled and (not isfinite(thickness) or thickness <= 0):
                raise ValueError(f"The {side} plate thickness must be greater than zero.")
            thicknesses.append(thickness)
        if overlap * (int(bool(bottom)) + int(bool(top))) >= height:
            raise ValueError("Plate connection depth must leave room for the Morph core.")
        if not isfinite(height + sum(thicknesses)):
            raise ValueError("The total Morph height must be finite.")
        return cls(*thicknesses, overlap)

    def dimensions(self, core_dimensions):
        dimensions = list(map(max, zip(core_dimensions, self.spans or core_dimensions)))
        dimensions[self.axis] += self.bottom + self.top
        return tuple(dimensions)

    def offsets(self, core_dimensions):
        return tuple(self.bottom if index == self.axis else max((span - length) / 2, 0.)
                     for index, (length, span) in enumerate(zip(core_dimensions, self.spans or core_dimensions)))

    def core_axes(self, axes, core_dimensions):
        return tuple(coordinate - offset for coordinate, offset in zip(axes, self.offsets(core_dimensions)))

    def union(self, sheet, coordinates, core_dimensions):
        if self.spans is not None:
            return self._sandwich_union(sheet, coordinates, core_dimensions)
        z = coordinates[2]
        core_height = core_dimensions[2]
        if self.bottom:
            sheet = _union_plate(sheet, z - (self.bottom + self.overlap))
        if self.top:
            sheet = _union_plate(sheet, self.bottom + core_height - self.overlap - z)
        return sheet.astype(np.float32, copy=False)

    def _sandwich_union(self, sheet, coordinates, core_dimensions):
        core_coordinates = self.core_axes(coordinates, core_dimensions)
        axial = core_coordinates[self.axis]
        length = core_dimensions[self.axis]
        panel = np.minimum(axial, length - axial)
        footprint = np.full_like(panel, -np.inf)
        for index, (coordinate, span, core_length) in enumerate(zip(core_coordinates, self.spans, core_dimensions)):
            if index == self.axis:
                sheet = np.maximum(sheet, np.maximum(-coordinate, coordinate - core_length))
            elif span > core_length:
                sheet = np.maximum(sheet, np.maximum(-coordinate, coordinate - core_length))
            elif span < core_length or self.rounding:
                footprint = np.maximum(footprint, np.abs(coordinate - core_length / 2) - span / 2)
        panel = np.maximum(panel, footprint)
        if self.rounding:
            return rounded_sandwich_union(sheet, _solid_plate_face(panel), coordinates, self.rounding,
                                          footprint).astype(np.float32, copy=False)
        return _union_plate(sheet, panel).astype(np.float32, copy=False)


def _union_plate(sheet, plate):
    return np.minimum(sheet, _solid_plate_face(plate))


def _solid_plate_face(plate):
    # A grid plane coincident with the connection face must belong to the
    # solid so contouring cannot generate coincident skins at the joint.
    tolerance = PLATE_INTERFACE_TOLERANCE_MM
    return np.where(np.abs(plate) < tolerance, -tolerance, plate)
