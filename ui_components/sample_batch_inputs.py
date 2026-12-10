"""GUI-only adapters from form fields to immutable batch generation inputs."""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QDoubleValidator, QIntValidator
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox

from constants import MESH_UNIT_COMBO_COMPACT_PROPERTY
from services.mesh_auto_spacing import auto_mesh_resolution
from services.mesh_auto_spacing_constants import AUTO_MESH_ACTIVE_KEY, AUTO_MESH_QUALITY_KEY
from services.multiple_design_constants import MULTIPLE_MODE
from services.sample_batch import parse_values
from services.tpms_morph_field import MORPH_MODE
from services.tpms_morphology import (
    TPMS_ADDITIVE_SOLID_KEYS, TPMS_MORPHOLOGY_KEY, TPMS_PRESERVED_SHELL_KEY, TPMS_SHEET, TPMS_SURFACE,
)
from ui_components.form_controls import OPTIONAL_NUMERIC_TEXT
from ui_components.density_thickness_pair_constants import DENSITY_THICKNESS_SOURCE_PROPERTY, THICKNESS_SOURCE
from ui_components.sample_naming import form_fields
from ui_components.tpms_morphology_selector import MORPHOLOGY_OPTIONS

MORPH_MESH_KEY = f"{MORPH_MODE}_mesh"
_REGION_MODES = {"Region Studio", "Contacts"}
_MORPH_LABELS_TR = {
    f"{MORPH_MODE}_lz": "Çekirdek yüksekliği Z",
}


def sample_auto_mesh_spacing(owner, fields, values, output_format, quality, *, density_control=None):
    mode = owner.current_mode
    if mode == MORPH_MODE:
        dimensions = tuple(values[f"{mode}_{axis}"] for axis in ("lx", "ly", "lz"))
        return auto_mesh_resolution({"cell": values[f"{mode}_cell"]}, dimensions, quality).spacing_mm
    with temporary_form_values(owner, fields, values, output_format, density_control=density_control):
        if mode in _REGION_MODES:
            return _region_auto_mesh_spacing(_sample_region_project(owner), quality)
        collected = _collect_sample_values(owner, values)
        if mode == MULTIPLE_MODE:
            from services.multiple_design_model import multiple_auto_mesh_spacing

            return multiple_auto_mesh_spacing(collected, quality)
        return auto_mesh_resolution(collected, quality=quality).spacing_mm


def _region_auto_mesh_spacing(project, quality):
    from services.region_geometry_loader import region_geometry_bounds

    spacings = []
    for recipe in project.regions:
        lower, upper = region_geometry_bounds(recipe)
        features = {}
        if recipe.family != "solid":
            features["cell"] = recipe.cell
        if recipe.feature_mode == "Hybrid":
            features["secondary_cell"] = recipe.hybrid_cell
        if recipe.thickness_control_mode == THICKNESS_SOURCE:
            features["field_thickness"] = recipe.field_thickness
        spacings.append(auto_mesh_resolution(features, upper - lower, quality).spacing_mm)
    # Region generation uses one requested spacing for the whole project.
    return min(spacings)


def batch_fields(owner, rule):
    mode = owner.current_mode
    is_morph = mode == MORPH_MODE
    fields = form_fields(owner, include_widgets=True, include_inactive=is_morph)
    if is_morph:
        # The batch can choose different modes from the inspector. Keep its registered
        # inputs even when inactive, and leave inspector helpers out of the matrix.
        fields = [field for field in fields if field[0].startswith(("morph_", f"{MORPH_MODE}_"))
                  and field[0] not in {"morph_mesh_auto", "morph_match_density"}]
    fields = _batch_sandwich_fields(owner, mode, fields)
    selector = getattr(owner, "tpms_morphology_selectors", {}).get(owner.current_mode)
    combo = selector.combo if selector is not None else None
    if owner.current_main_tab == "tpms" and owner.current_mode == MORPH_MODE:
        # The Morph generator offers the original sheet and the unthickened blend.
        combo = QComboBox()
        for label, morphology, phase in MORPHOLOGY_OPTIONS:
            if morphology in (TPMS_SHEET, TPMS_SURFACE):
                combo.addItem(label, (morphology, phase))
                if morphology == owner.tpms_morphology:
                    combo.setCurrentIndex(combo.count() - 1)
    if combo is not None:
        fields = [field for field in fields if field[3] is not combo]
        if owner.current_main_tab == "tpms":
            label = "Morfoloji" if owner.current_language == "TR" else "Morphology"
            fields.append((TPMS_MORPHOLOGY_KEY, label, combo.currentText(), combo))
    structural_counts = {id(state.count_input) for state in getattr(owner, "sequential_pages", {}).values()
                         if state.count_input is not None}
    fields = [field for field in fields if not field[0].endswith(("_live_preview", "_mesh"))
              and not field[3].property(MESH_UNIT_COMBO_COMPACT_PROPERTY)
              and id(field[3]) not in structural_counts]
    order = {field["key"]: index for index, field in enumerate(rule.get("fields", []))}
    labels = {field["key"]: field.get("label") for field in rule.get("fields", [])}
    translated = _MORPH_LABELS_TR if owner.current_language == "TR" else {}
    fields = [(key, labels.get(key) or translated.get(key, label), value, widget)
              for key, label, value, widget in fields]
    return sorted(fields, key=lambda field: order.get(field[0], len(order)))


def _batch_sandwich_fields(owner, mode, fields):
    enabled_key = f"{mode}_sandwich_en"
    toggle = owner.inputs.get(enabled_key)
    if toggle is None or not toggle.isCheckable():
        return fields
    fields = [field for field in fields if not field[0].startswith(f"{mode}_sandwich_")]
    turkish = owner.current_language == "TR"
    panel_labels = {f"{mode}_sandwich_size_{axis}": f"{'Plaka' if turkish else 'Panel'} {axis.upper()}"
                    for axis in "xyz"}
    for key, label, value, widget in form_fields(owner, include_widgets=True, include_inactive=True):
        if key.startswith(f"{mode}_sandwich_"):
            fields.append((key, panel_labels.get(key, label), value, widget))
    enabled = QCheckBox()
    enabled.setChecked(toggle.isChecked())
    axis = QComboBox()
    axis.addItems(["X", "Y", "Z"])
    axis.setCurrentText(owner._sandwich_values(mode)["sandwich_axis"].upper())
    controls = [(enabled_key, "Alt / üst plaka" if turkish else "End plates", enabled.isChecked(), enabled),
                (f"{mode}_sandwich_axis", "Plaka ekseni" if turkish else "Plate axis", axis.currentText(), axis)]
    first = next((index for index, field in enumerate(fields) if field[0].startswith(f"{mode}_sandwich_")), len(fields))
    fields[first:first] = controls
    return fields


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
            if not varying and not text.strip() and widget.property(OPTIONAL_NUMERIC_TEXT):
                return ("",)
            kind = "int" if isinstance(validator, QIntValidator) else "float"
            minimum, maximum = validator.bottom(), validator.top()
    return parse_values(text, varying, kind, choices, minimum, maximum)


@contextmanager
def temporary_form_values(owner, fields, values, output_format, *, density_control=None):
    """Read canonical values without dispatching previews or changing saved inputs."""
    originals = [(widget, widget.currentIndex() if isinstance(widget, QComboBox)
                  else owner._serialize_widget_value(widget)) for _, _, _, widget in fields]
    blockers = [QSignalBlocker(widget) for widget, _ in originals]
    original_format = owner.generation_format
    original_morphology = None
    density_widget, original_source = None, None
    if density_control is not None:
        density_key, by_density = density_control
        if owner.current_mode == MORPH_MODE:
            density_widget = owner.inputs["morph_match_density"]
            blockers.append(QSignalBlocker(density_widget))
            original_source = density_widget.isChecked()
            density_widget.setChecked(by_density)
        else:
            density_widget = owner.inputs[density_key]
            original_source = density_widget.property(DENSITY_THICKNESS_SOURCE_PROPERTY)
            density_widget.setProperty(DENSITY_THICKNESS_SOURCE_PROPERTY, None if by_density else THICKNESS_SOURCE)
    try:
        owner.generation_format = output_format
        for key, _, _, widget in fields:
            owner._apply_widget_value(widget, values[key])
            if key == TPMS_MORPHOLOGY_KEY:
                # The collector reads the shared state, and the combo signal is blocked.
                original_morphology = (owner.tpms_morphology, owner.tpms_solid_phase)
                owner.tpms_morphology, owner.tpms_solid_phase = widget.currentData()
        yield
    finally:
        if original_morphology is not None:
            owner.tpms_morphology, owner.tpms_solid_phase = original_morphology
        for widget, value in originals:
            if isinstance(widget, QComboBox):
                widget.setCurrentIndex(value)
            else:
                owner._apply_widget_value(widget, value)
        if density_widget is not None:
            if owner.current_mode == MORPH_MODE:
                density_widget.setChecked(original_source)
            else:
                density_widget.setProperty(DENSITY_THICKNESS_SOURCE_PROPERTY, original_source)
        owner.generation_format = original_format
        for blocker in blockers:
            blocker.unblock()


def _sample_region_project(owner):
    original = owner.region_studio_project
    owner.region_studio_project = deepcopy(original)
    try:
        owner.page_builder._region_studio_sync_project()
        project = owner.region_studio_project
    finally:
        owner.region_studio_project = original
    if not project.regions:
        raise ValueError("Import geometry and configure regions first.")
    return project


def _collect_sample_values(owner, values):
    from services.model_service_constants import CENTER_GAP_ENABLED_KEY
    from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY

    mode = owner.current_mode
    if mode == MULTIPLE_MODE:
        original = owner.multiple_samples
        spacing = owner.multiple_sample_spacing
        owner.multiple_samples = deepcopy(original)
        try:
            collected = owner._collect_mode_values(mode, reload_multiple_controls=False)
        finally:
            owner.multiple_samples = original
            owner.multiple_sample_spacing = spacing
    else:
        collected = owner._collect_mode_values(mode)
    collected = owner._apply_new_way_source(mode, collected)
    sandwich_key = f"{mode}_sandwich_en"
    if sandwich_key in values:
        collected["sandwich_enabled"] = values[sandwich_key]
        collected["sandwich_axis"] = values[f"{mode}_sandwich_axis"].lower()
    if collected.get(TPMS_MORPHOLOGY_KEY) == TPMS_SURFACE:
        for key in (*TPMS_ADDITIVE_SOLID_KEYS, TPMS_PRESERVED_SHELL_KEY, CENTER_GAP_ENABLED_KEY,
                    NEGATIVE_GEOMETRY_KEY):
            collected.pop(key, None)
    elif owner._negative_generation_enabled(mode):
        collected[NEGATIVE_GEOMETRY_KEY] = True
    return collected


def prepare_sample(owner, fields, values, mesh_mm, output_format, *, preview=False, density_control=None,
                   auto_mesh_quality=None):
    from services.generation_request import GenerationRequest
    from services.model_value_validator import validate_model_values
    from services.advanced_assembly_constants import generation_mode

    with temporary_form_values(owner, fields, values, output_format, density_control=density_control):
        if owner.current_mode in _REGION_MODES:
            project = _sample_region_project(owner)
            for recipe in project.regions:
                recipe.mesh = mesh_mm
            request = GenerationRequest(0, owner.current_mode, {}, preview, None, None,
                                        owner.performance_profile, "batch-region")
            return request, project
        collected = _collect_sample_values(owner, values)
        collected["mesh"] = mesh_mm
        if owner.current_mode == MULTIPLE_MODE:
            if auto_mesh_quality is not None:
                collected[AUTO_MESH_ACTIVE_KEY] = True
                collected[AUTO_MESH_QUALITY_KEY] = auto_mesh_quality
        else:
            if owner.current_mode == MORPH_MODE and collected.get(TPMS_MORPHOLOGY_KEY) != TPMS_SURFACE:
                from services.tpms_morph_plates import MorphPlates

                MorphPlates.from_values(collected, tuple(collected[key] for key in ("length", "width", "height")))
            validate_model_values(owner.current_mode, collected)
        request = owner.generation_request_builder.build(owner._generation_request_build_input(
            generation_mode(owner.current_mode, collected), preview, collected))
        snapshot = {"context": f"{owner.current_main_tab}/{owner.current_mode}", "values": dict(values)}
        return replace(request, naming_snapshot=snapshot), None
