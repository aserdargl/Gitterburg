from __future__ import annotations

"""Persist the user-adjustable BREP (STEP/IGES) tessellation deflection.

The linear deflection controls how finely curved surfaces are triangulated on
import: smaller values give a smoother mesh at the cost of more triangles and
slower generation. The last-used value is stored so repeated imports keep the
chosen quality.
"""

import json
from pathlib import Path

from services.app_data_paths import app_data_file
from services.brep_tessellation import BREP_IMPORT_LINEAR_DEFLECTION_MM

BREP_IMPORT_SETTINGS_FILE = "brep_import_settings.json"
BREP_IMPORT_DEFLECTION_MIN_MM = 0.001
BREP_IMPORT_DEFLECTION_MAX_MM = 10.0
_DEFLECTION_KEY = "linear_deflection_mm"


def load_brep_linear_deflection(state_file: Path | None = None) -> float:
    """Return the saved linear deflection (mm), or the built-in default."""
    path = state_file or _state_file_path()
    if not path.exists():
        return BREP_IMPORT_LINEAR_DEFLECTION_MM
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return BREP_IMPORT_LINEAR_DEFLECTION_MM
    if not isinstance(raw, dict):
        return BREP_IMPORT_LINEAR_DEFLECTION_MM
    return _clamp_deflection(raw.get(_DEFLECTION_KEY, BREP_IMPORT_LINEAR_DEFLECTION_MM))


def save_brep_linear_deflection(value: float, state_file: Path | None = None) -> float:
    """Clamp and persist the linear deflection, returning the stored value."""
    path = state_file or _state_file_path()
    clamped = _clamp_deflection(value)
    path.write_text(json.dumps({_DEFLECTION_KEY: clamped}, ensure_ascii=False), encoding="utf-8")
    return clamped


def _clamp_deflection(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return BREP_IMPORT_LINEAR_DEFLECTION_MM
    return max(BREP_IMPORT_DEFLECTION_MIN_MM, min(BREP_IMPORT_DEFLECTION_MAX_MM, number))


def _state_file_path() -> Path:
    return app_data_file(BREP_IMPORT_SETTINGS_FILE)
