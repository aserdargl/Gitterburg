"""Deterministic rebuild of exact CAD feature history."""

from __future__ import annotations

from services.result import Result

from .cad_boolean_operation import CadBooleanOperation
from .cad_kernel import CadKernel
from .constants import BOOLEAN_CUT, BOOLEAN_INTERSECT, BOOLEAN_NEW_BODY, BOOLEAN_UNION
from .feature_definition import CadFeatureDefinition


class CadRecomputeService:
    """Rebuild the current BRep from ordered feature definitions."""

    def __init__(self, cad_kernel: CadKernel) -> None:
        self.cad_kernel = cad_kernel

    def recompute(self, definitions: tuple[CadFeatureDefinition, ...]) -> Result[object | None]:
        """Evaluate feature definitions in document order."""
        shape: object | None = None
        for definition in definitions:
            result = self._apply(shape, definition)
            if not result.is_success:
                return Result.fail(result.error or f"{definition.feature_type} failed.")
            shape = result.value
        return Result.ok(shape)

    def _apply(self, shape: object | None, definition: CadFeatureDefinition) -> Result[object | None]:
        handlers = {
            "Sketch": lambda: Result.ok(shape),
            "Extrude": lambda: self.cad_kernel.extrude(definition.profile, definition.parameters["depth"], shape),
            "Cut": lambda: self._profile_cut(shape, definition),
            "Fillet": lambda: self._edge_feature(shape, definition, self.cad_kernel.fillet),
            "Chamfer": lambda: self._edge_feature(shape, definition, self.cad_kernel.chamfer),
            "Move": lambda: self._move(shape, definition),
            "Revolve": lambda: self._revolve(definition),
            "Sweep": lambda: self._sweep(definition),
            "Loft": lambda: self._loft(definition),
            "Shell": lambda: self._shell(shape, definition),
            "Pattern": lambda: self._pattern(shape, definition),
        }
        if definition.feature_type in ("Box", "Cylinder", "Sphere"):
            return self._primitive(shape, definition)
        return handlers[definition.feature_type]()

    def _primitive(self, base: object | None, definition: CadFeatureDefinition) -> Result[object]:
        created = self._create_primitive(definition)
        if not created.is_success or created.value is None:
            return created
        positioned = self.cad_kernel.translate(created.value, _offset(definition.parameters))
        if not positioned.is_success or positioned.value is None or definition.result_mode == BOOLEAN_NEW_BODY:
            return positioned
        if base is None:
            return Result.fail("Create a base body before applying a Boolean result.")
        return self.cad_kernel.boolean(base, positioned.value, _boolean_operation(definition.result_mode))

    def _create_primitive(self, definition: CadFeatureDefinition) -> Result[object]:
        values, kind = definition.parameters, definition.feature_type
        if kind == "Box":
            return self.cad_kernel.create_box(values["width"], values["depth"], values["height"])
        if kind == "Cylinder":
            return self.cad_kernel.create_cylinder(values["radius"], values["height"])
        return self.cad_kernel.create_sphere(values["radius"])

    def _profile_cut(self, shape: object | None, definition: CadFeatureDefinition) -> Result[object]:
        if shape is None or definition.profile is None:
            return Result.fail("Cut requires a base body and profile.")
        return self.cad_kernel.cut(shape, definition.profile, definition.parameters["depth"])

    def _edge_feature(self, shape: object | None, definition: CadFeatureDefinition, operation) -> Result[object]:
        if shape is None:
            return Result.fail(f"{definition.feature_type} requires a base body.")
        return operation(shape, next(iter(definition.parameters.values())))

    def _move(self, shape: object | None, definition: CadFeatureDefinition) -> Result[object]:
        if shape is None:
            return Result.fail("Move requires a base body.")
        return self.cad_kernel.translate(shape, _offset(definition.parameters))

    def _revolve(self, definition: CadFeatureDefinition) -> Result[object]:
        if definition.profile is None:
            return Result.fail("Revolve requires a profile.")
        return self.cad_kernel.revolve(definition.profile, definition.parameters["angle"])

    def _sweep(self, definition: CadFeatureDefinition) -> Result[object]:
        if definition.profile is None:
            return Result.fail("Sweep requires a profile.")
        values = definition.parameters
        return self.cad_kernel.sweep(definition.profile, values["length"], values["rise"])

    def _loft(self, definition: CadFeatureDefinition) -> Result[object]:
        if definition.profile is None:
            return Result.fail("Loft requires a profile.")
        values = definition.parameters
        return self.cad_kernel.loft(definition.profile, values["height"], values["scale"])

    def _shell(self, shape: object | None, definition: CadFeatureDefinition) -> Result[object]:
        if shape is None:
            return Result.fail("Shell requires a base body.")
        values = definition.parameters
        return self.cad_kernel.shell(shape, values["thickness"], int(values["face"]))

    def _pattern(self, shape: object | None, definition: CadFeatureDefinition) -> Result[object]:
        if shape is None:
            return Result.fail("Pattern requires a base body.")
        values = definition.parameters
        return self.cad_kernel.linear_pattern(shape, int(values["count"]), _offset(values))


def _offset(values: dict[str, float]) -> tuple[float, float, float]:
    return values.get("x", 0.0), values.get("y", 0.0), values.get("z", 0.0)


def _boolean_operation(mode: str) -> CadBooleanOperation:
    return {
        BOOLEAN_UNION: CadBooleanOperation.UNION,
        BOOLEAN_CUT: CadBooleanOperation.DIFFERENCE,
        BOOLEAN_INTERSECT: CadBooleanOperation.INTERSECTION,
    }[mode]
