"""Supported generation formats and their geometry backends."""

from services.mesh_export_constants import MESH_EXPORT_FORMAT_STL, MESH_EXPORT_SUPPORTED_FORMATS
from services.production_model_constants import CAD_PRODUCTION, MESH_PRODUCTION

GENERATION_FORMAT_KEY = "generation_format"
GENERATION_SETTINGS_KEY = "generation_settings"
STEP_GENERATION_FORMAT = "STEP"
GENERATION_FORMATS = (MESH_EXPORT_FORMAT_STL, STEP_GENERATION_FORMAT,
                      *[item for item in MESH_EXPORT_SUPPORTED_FORMATS if item != MESH_EXPORT_FORMAT_STL])
GENERATION_FORMAT_BUTTON_TEXT = "Format: {label}"


def normalized_generation_format(value: object) -> str:
    """Use STL for missing or unsupported stored preferences."""
    return value if isinstance(value, str) and value in GENERATION_FORMATS else MESH_EXPORT_FORMAT_STL


def generation_backend(value: object) -> str:
    """STEP requests CAD; supported mesh formats share surface generation."""
    return CAD_PRODUCTION if normalized_generation_format(value) == STEP_GENERATION_FORMAT else MESH_PRODUCTION
