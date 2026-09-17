"""Explain the exact request setting that native CAD cannot generate."""

from math import isfinite

from services.beam_lattice_catalog import SUPPORTED_BEAM_LATTICES
from services.beam_preview_constants import BEAM_PREVIEW_BLOCKED_KEYS, BEAM_PREVIEW_MODE, BEAM_PREVIEW_FAMILY
from services.cad_modifier_constants import CAD_SUPPORTED_MODIFIERS
from services.cad_modifier_validation import cad_parameter_problem
from services.cad_import_validation import cad_import_problem
from services.cad_surface_settings import cad_surface_tolerance
from services.lattice_variant import normalized_lattice_variant
from services.lattice_variant_constants import LATTICE_VARIANT_STRUT
from services.production_model_constants import (
    CAD_BLOCKED_LABELS, CAD_SETTING_NOTICE, CAD_MODIFIER_NOTICE,
    CAD_TPMS_NOTICE,
)
from services.tpms_cad_constants import (
    TPMS_CAD_BOUNDARY, TPMS_CAD_DENSITY_PERCENT, TPMS_CAD_DENSITY_TOLERANCE,
    TPMS_CAD_MORPHOLOGY, TPMS_CAD_STRUCTURE,
)
from services.tpms_morphology import TPMS_SOLID_PHASES, normalized_tpms_morphology
from services.unit_cell_metric import UNIT_CELL_CUBIC, UNIT_CELL_SYSTEM_KEY


def cad_request_problem(mode: str, values: dict) -> str | None:
    """Identify unsupported features without changing or discarding user settings."""
    if values.get("lattice_family") == "tpms":
        return _tpms_problem(mode, values)
    for label, actual, expected in _settings(mode, values):
        if actual != expected:
            return CAD_SETTING_NOTICE.format(label=label, actual=actual, expected=expected)
    if values.get("tpms") not in SUPPORTED_BEAM_LATTICES:
        return CAD_SETTING_NOTICE.format(label="Structure", actual=values.get("tpms"), expected=", ".join(sorted(SUPPORTED_BEAM_LATTICES)))
    return cad_parameter_problem(values) or cad_import_problem(values) or _modifier_problem(values)


def _tpms_problem(mode, values):
    tolerance = cad_surface_tolerance(values)
    if not tolerance.is_success:
        return tolerance.error
    settings = (("Mode", mode, BEAM_PREVIEW_MODE), ("Structure", values.get("tpms"), TPMS_CAD_STRUCTURE),
                ("Morphology", normalized_tpms_morphology(values), TPMS_CAD_MORPHOLOGY),
                ("Boundary", values.get("boundary"), TPMS_CAD_BOUNDARY),
                ("Unit cell", values.get(UNIT_CELL_SYSTEM_KEY, UNIT_CELL_CUBIC), UNIT_CELL_CUBIC))
    for label, actual, expected in settings:
        if actual != expected:
            return CAD_SETTING_NOTICE.format(label=label, actual=actual, expected=expected)
    return _tpms_value_problem(values) or cad_parameter_problem(values) or _tpms_modifier_problem(values)


def _tpms_value_problem(values):
    density = values.get("density")
    valid_density = isinstance(density, (float, int)) and isfinite(density)
    if not valid_density or abs(density - TPMS_CAD_DENSITY_PERCENT) > TPMS_CAD_DENSITY_TOLERANCE:
        return CAD_SETTING_NOTICE.format(label="Relative density", actual=density, expected=TPMS_CAD_DENSITY_PERCENT)
    phase = values.get("tpms_solid_phase", TPMS_SOLID_PHASES[0])
    if phase not in TPMS_SOLID_PHASES:
        return CAD_SETTING_NOTICE.format(label="Solid phase", actual=phase, expected=", ".join(TPMS_SOLID_PHASES))
    return None


def _tpms_modifier_problem(values):
    blocked = [key for key in BEAM_PREVIEW_BLOCKED_KEYS if values.get(key)]
    if values.get("imported_geometry") is not None:
        return CAD_TPMS_NOTICE
    if blocked:
        return CAD_MODIFIER_NOTICE.format(features=", ".join(CAD_BLOCKED_LABELS[key] for key in blocked))
    return None


def _settings(mode, values):
    return (
        ("Mode", mode, BEAM_PREVIEW_MODE),
        ("Family", values.get("lattice_family"), BEAM_PREVIEW_FAMILY),
        ("Form", normalized_lattice_variant(values.get("lattice_variant")), LATTICE_VARIANT_STRUT),
        ("Unit cell", values.get(UNIT_CELL_SYSTEM_KEY, UNIT_CELL_CUBIC), UNIT_CELL_CUBIC),
    )


def _modifier_problem(values):
    blocked = [key for key in BEAM_PREVIEW_BLOCKED_KEYS if values.get(key) and key not in CAD_SUPPORTED_MODIFIERS]
    if blocked:
        return CAD_MODIFIER_NOTICE.format(features=", ".join(CAD_BLOCKED_LABELS[key] for key in blocked))
    return None
