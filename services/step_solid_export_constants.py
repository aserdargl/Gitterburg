"""Constants for validated STEP solid exports."""

from __future__ import annotations

from branding import active_brand

STEP_SOLID_EXPORT_DEFAULT_FILENAME = f"{active_brand().export_prefix}_solid.step"
STEP_SOLID_EXPORT_FILTER = "STEP Solid (*.step *.stp)"
STEP_SOLID_EXPORT_PRODUCT_NAME = f"{active_brand().display_name} Solid"
STEP_SOLID_EXPORT_SEWING_TOLERANCE_MM = 1.0e-6
STEP_SOLID_EXPORT_TITLE = "STEP Solid Export"
