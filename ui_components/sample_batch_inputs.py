"""GUI-only adapters from form fields to immutable batch generation inputs."""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QDoubleValidator, QIntValidator
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox

from services.sample_batch import parse_values
from ui_components.sample_naming import form_fields


def batch_fields(owner, rule):
    fields = form_fields(owner, include_widgets=True)
    structural_counts = {id(state.count_input) for state in getattr(owner, "sequential_pages", {}).values()
                         if state.count_input is not None}
    fields = [field for field in fields if not field[0].endswith(("_live_preview", "_mesh"))
              and id(field[3]) not in structural_counts]
    order = {field["key"]: index for index, field in enumerate(rule.get("fields", []))}
    labels = {field["key"]: field.get("label") for field in rule.get("fields", [])}
    fields = [(key, labels.get(key) or label, value, widget) for key, label, value, widget in fields]
    return sorted(fields, key=lambda field: order.get(field[0], len(order)))


def values_for_widget(widget, text, varying):
    kind, choices, minimum, maximum = "text", (), None, None
    if isinstance(widget, QComboBox):
        choices = tuple(widget.itemText(index) for index in range(widget.count()))
    elif isinstance(widget, QCheckBox):
        kind = "bool"
    elif isinstance(widget, (QDoubleSpinBox, QSpinBox)):
        kind = "int" if isinstance(widget, QSpinBox) else "float"
        minimum, maximum = widget.minimum(), widget.maximum()
    elif isinstance(widget, QLineEdit):
        validator = widget.validator()
        if isinstance(validator, (QDoubleValidator, QIntValidator)):
            kind = "int" if isinstance(validator, QIntValidator) else "float"
            minimum, maximum = validator.bottom(), validator.top()
    return parse_values(text, varying, kind, choices, minimum, maximum)


@contextmanager
def temporary_form_values(owner, fields, values, output_format):
    """Read canonical values without dispatching previews or changing saved inputs."""
    originals = [(widget, owner._serialize_widget_value(widget)) for _, _, _, widget in fields]
    blockers = [QSignalBlocker(widget) for widget, _ in originals]
    original_format = owner.generation_format
    try:
        owner.generation_format = output_format
        for key, _, _, widget in fields:
            owner._apply_widget_value(widget, values[key])
        yield
    finally:
        for widget, value in originals:
            owner._apply_widget_value(widget, value)
        owner.generation_format = original_format
        for blocker in blockers:
            blocker.unblock()


def prepare_sample(owner, fields, values, mesh_mm, output_format):
    from services.generation_request import GenerationRequest
    from services.mesh_representation import MESH_REPRESENTATION_KEY
    from services.model_value_validator import validate_model_values
    from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
    from services.advanced_assembly_constants import generation_mode
    from services.tetra_interior_policy import ADAPTIVE_TETRA_INTERIOR_KEY, DEFAULT_ADAPTIVE_TETRA_INTERIOR

    with temporary_form_values(owner, fields, values, output_format):
        if owner.current_mode in {"Region Studio", "Contacts"}:
            original = owner.region_studio_project
            owner.region_studio_project = deepcopy(original)
            try:
                owner.page_builder._region_studio_sync_project()
                project = deepcopy(owner.region_studio_project)
            finally:
                owner.region_studio_project = original
            if not project.regions:
                raise ValueError("Import geometry and configure regions first.")
            for recipe in project.regions:
                recipe.mesh = mesh_mm
            request = GenerationRequest(0, owner.current_mode, {}, False, None, None,
                                        owner.performance_profile, "batch-region")
            return request, project
        collected = owner._collect_mode_values(owner.current_mode)
        collected = owner._apply_new_way_source(owner.current_mode, collected)
        collected["mesh"] = mesh_mm
        collected[MESH_REPRESENTATION_KEY] = owner.mesh_representation
        checkbox = getattr(owner, "adaptive_tetra_interior_checkbox", None)
        collected[ADAPTIVE_TETRA_INTERIOR_KEY] = checkbox.isChecked() if checkbox else DEFAULT_ADAPTIVE_TETRA_INTERIOR
        if owner._negative_generation_enabled(owner.current_mode):
            collected[NEGATIVE_GEOMETRY_KEY] = True
        validate_model_values(owner.current_mode, collected)
        request = owner.generation_request_builder.build(owner._generation_request_build_input(
            generation_mode(owner.current_mode, collected), False, collected))
        snapshot = {"context": f"{owner.current_main_tab}/{owner.current_mode}", "values": dict(values)}
        return replace(request, naming_snapshot=snapshot), None
