"""CAD prototype document state and feature history."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from services.result import Result

from .document_snapshot import CadDocumentSnapshot
from .feature_definition import CadFeatureDefinition
from .models import CommandContext, DocumentMode, FeatureRecord, SketchProfile


class CadDocument:
    """Own the isolated prototype document and its ordered features."""

    def __init__(self) -> None:
        self.mode = DocumentMode.IDLE
        self.plane_selected = True
        self.selected_identifier: str | None = "plane:xy"
        self.profile: SketchProfile | None = None
        self.solid_shape: object | None = None
        self.features: list[FeatureRecord] = []
        self.feature_definitions: dict[str, CadFeatureDefinition] = {}
        self._undo_stack: list[CadDocumentSnapshot] = []
        self._redo_stack: list[CadDocumentSnapshot] = []

    def command_context(self) -> CommandContext:
        """Return the current command availability context."""
        has_profile = self.profile is not None if self.mode is DocumentMode.SKETCH_EDIT else bool(self.sketch_options())
        return CommandContext(
            self.mode, self.plane_selected, has_profile, self.solid_shape is not None,
            self.selected_identifier == self.active_sketch_identifier(),
            bool(self._undo_stack), bool(self._redo_stack),
        )

    def sketch_options(self) -> tuple[tuple[str, str], ...]:
        """Return every finished sketch available to profile commands."""
        return tuple(
            (item.identifier, item.name)
            for item in self.features
            if self.profile_for_sketch(item.identifier) is not None
        )

    def profile_for_sketch(self, identifier: str | None) -> SketchProfile | None:
        """Return the closed profile owned by one sketch feature."""
        definition = self.feature_definitions.get(identifier or "")
        return definition.profile if definition and definition.feature_type == "Sketch" else None

    def ordered_definitions(self) -> tuple[CadFeatureDefinition, ...]:
        """Return rebuild definitions in visible feature order."""
        return tuple(self.feature_definitions[item.identifier] for item in self.features)

    def active_sketch_name(self) -> str:
        """Return the latest sketch feature name."""
        sketches = [item.name for item in self.features if item.feature_type == "Sketch"]
        return sketches[-1] if sketches else "Sketch"

    def active_sketch_identifier(self) -> str | None:
        """Return the stable identifier of the latest sketch feature."""
        sketches = [item.identifier for item in self.features if item.feature_type == "Sketch"]
        return sketches[-1] if sketches else None

    def select_feature(self, identifier: str | None) -> None:
        """Apply one Feature Tree or viewport selection to document context."""
        self.selected_identifier = identifier
        self.plane_selected = bool(identifier and identifier.startswith("plane:"))

    def start_sketch(self) -> Result[None]:
        """Start a new sketch on the selected XY plane."""
        if not self.plane_selected:
            return Result.fail("Select a plane before starting a sketch.")
        self._record_undo()
        self.profile = None
        number = self._next_feature_number("Sketch")
        identifier = f"sketch:{number}"
        self.features.append(FeatureRecord(identifier, f"Sketch{number}", "Sketch"))
        self.feature_definitions[identifier] = CadFeatureDefinition(identifier, "Sketch", {})
        self.selected_identifier = identifier
        self.mode = DocumentMode.SKETCH_EDIT
        return Result.ok(None)

    def set_profile(self, profile: SketchProfile) -> Result[None]:
        """Store the current sketch profile."""
        if self.mode is not DocumentMode.SKETCH_EDIT:
            return Result.fail("A sketch must be active before drawing.")
        self.profile = profile
        return Result.ok(None)

    def finish_sketch(self) -> Result[None]:
        """Finish the active sketch when it contains a profile."""
        if self.profile is None:
            return Result.fail("Draw a rectangle or circle before finishing the sketch.")
        identifier = self.active_sketch_identifier()
        self.feature_definitions[identifier] = CadFeatureDefinition(identifier, "Sketch", {}, self.profile)
        self.mode = DocumentMode.SKETCH_READY
        return Result.ok(None)

    def commit_extrude(
        self, shape: object, depth_mm: float, profile: SketchProfile | None = None,
    ) -> Result[None]:
        """Commit a generated solid as the next feature."""
        selected_profile = profile or self.profile
        if self.mode is DocumentMode.SKETCH_EDIT or selected_profile is None:
            return Result.fail("Finish a sketch before extruding it.")
        return self._commit_solid_feature(shape, "Extrude", depth_mm, selected_profile)

    def commit_cut(
        self, shape: object, depth_mm: float, profile: SketchProfile | None = None,
    ) -> Result[None]:
        """Commit a subtractive profile feature."""
        if self.solid_shape is None:
            return Result.fail("Create a solid before applying Cut.")
        return self._commit_solid_feature(shape, "Cut", depth_mm, profile or self.profile)

    def commit_edge_feature(self, shape: object, feature_type: str, size_mm: float) -> Result[None]:
        """Commit a Fillet or Chamfer feature."""
        if self.solid_shape is None:
            return Result.fail(f"Create a solid before applying {feature_type}.")
        return self._commit_solid_feature(shape, feature_type, size_mm)

    def commit_primitive(
        self, shape: object, feature_type: str, operation: str, parameters: dict[str, float],
    ) -> Result[None]:
        """Commit a created or Boolean-combined exact primitive."""
        number = self._next_feature_number(feature_type)
        name = f"{feature_type}{number} [{operation}]"
        return self._commit_named_solid(shape, feature_type, name, parameters, result_mode=operation)

    def commit_translation(self, shape: object, offset_mm: tuple[float, float, float]) -> Result[None]:
        """Commit a translated version of the current exact body."""
        if self.solid_shape is None:
            return Result.fail("Create a solid before applying Move.")
        values = ", ".join(f"{value:g}" for value in offset_mm)
        parameters = dict(zip(("x", "y", "z"), offset_mm, strict=True))
        return self._commit_named_solid(shape, "Move", f"Move{self._next_feature_number('Move')} ({values} mm)", parameters)

    def commit_advanced_feature(
        self, shape: object, feature_type: str, parameters: dict[str, float],
        profile: SketchProfile | None = None,
    ) -> Result[None]:
        """Commit a rebuildable Revolve, Sweep, Loft, Shell, or Pattern feature."""
        number = self._next_feature_number(feature_type)
        return self._commit_named_solid(
            shape, feature_type, f"{feature_type}{number}", parameters, profile,
        )

    def _commit_solid_feature(
        self, shape: object, feature_type: str, size_mm: float, profile: SketchProfile | None = None,
    ) -> Result[None]:
        number = self._next_feature_number(feature_type)
        name = f"{feature_type}{number} ({size_mm:g} mm)"
        key = {"Fillet": "radius", "Chamfer": "distance"}.get(feature_type, "depth")
        return self._commit_named_solid(shape, feature_type, name, {key: size_mm}, profile)

    def _commit_named_solid(
        self, shape: object, feature_type: str, name: str, parameters: dict[str, float],
        profile: SketchProfile | None = None, result_mode: str = "",
    ) -> Result[None]:
        self._record_undo()
        number = self._next_feature_number(feature_type)
        identifier = f"{feature_type.lower()}:{number}"
        self.features.append(FeatureRecord(identifier, name, feature_type))
        self.feature_definitions[identifier] = CadFeatureDefinition(
            identifier, feature_type, dict(parameters), profile, result_mode,
        )
        self.solid_shape = shape
        self.selected_identifier = identifier
        self.mode = DocumentMode.SOLID
        return Result.ok(None)

    def update_feature_parameters(
        self,
        identifier: str,
        parameters: dict[str, float],
        result_mode: str | None = None,
        *,
        recompute: Callable[[tuple[CadFeatureDefinition, ...]], Result[object | None]],
    ) -> Result[None]:
        """Rebuild the candidate history before committing a feature edit."""
        definition = self.feature_definitions.get(identifier)
        if definition is None:
            return Result.fail("Select a parameterized feature first.")
        candidate = replace(
            definition,
            parameters=dict(parameters),
            result_mode=definition.result_mode if result_mode is None else result_mode,
        )
        definitions = tuple(
            candidate if item.identifier == identifier else item
            for item in self.ordered_definitions()
        )
        result = recompute(definitions)
        if not result.is_success:
            return Result.fail(result.error or "Feature recompute failed.")

        self._record_undo()
        self.feature_definitions[identifier] = candidate
        self.apply_recomputed_shape(result.value)
        return Result.ok(None)

    def apply_recomputed_shape(self, shape: object | None) -> None:
        """Store the shape produced from the current feature definitions."""
        self.solid_shape = shape
        self.mode = DocumentMode.SOLID if shape is not None else DocumentMode.IDLE

    def undo(self) -> Result[None]:
        """Restore the previous document snapshot."""
        if not self._undo_stack:
            return Result.fail("Nothing to undo.")
        self._redo_stack.append(self._snapshot())
        self._restore(self._undo_stack.pop())
        return Result.ok(None)

    def redo(self) -> Result[None]:
        """Restore the next document snapshot."""
        if not self._redo_stack:
            return Result.fail("Nothing to redo.")
        self._undo_stack.append(self._snapshot())
        self._restore(self._redo_stack.pop())
        return Result.ok(None)

    def _record_undo(self) -> None:
        self._undo_stack.append(self._snapshot())
        self._redo_stack.clear()

    def _snapshot(self) -> CadDocumentSnapshot:
        return CadDocumentSnapshot(
            self.mode, self.profile, self.solid_shape, self.selected_identifier,
            tuple(self.features), self.ordered_definitions(),
        )

    def _restore(self, snapshot: CadDocumentSnapshot) -> None:
        self.mode, self.profile = snapshot.mode, snapshot.profile
        self.solid_shape, self.selected_identifier = snapshot.solid_shape, snapshot.selected_identifier
        self.features = list(snapshot.features)
        self.feature_definitions = {item.identifier: item for item in snapshot.definitions}
        self.plane_selected = bool(self.selected_identifier and self.selected_identifier.startswith("plane:"))

    def _next_feature_number(self, feature_type: str) -> int:
        return 1 + sum(item.feature_type == feature_type for item in self.features)
