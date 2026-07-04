from __future__ import annotations

from services.cad_structure_modes import CAD_STRUCTURE_MODES
from services.model_service_constants import (
    PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY,
    PHYSICAL_THICKNESS_PROFILE_KEY,
)

GENERATION_ERROR_TITLE = "Generation Error"
GENERATION_ERROR_HEADLINE_TEMPLATE = "Failed to generate {label}."
GENERATION_BUDGET_LIMITED_NOTE = " | Budget limited"
GENERATION_EMPTY_STATUS_SUFFIX = ""
GENERATION_PREVIEW_STATUS_TEMPLATE = "{title} | Preview | Density: {density:.2f}% | Porosity: {porosity:.2f}% | Time: {total:.2f}s"
GENERATION_PLACEHOLDER_STATUS_TEMPLATE = "{title} module is reserved for a future release."
GENERATION_PREVIEW_SKIPPED_STATUS_TEMPLATE = "{title} preview skipped while generation is running."
GENERATION_PREVIEW_UPDATING_STATUS_TEMPLATE = "{title} preview is updating..."
GENERATION_PROFILE_APPLIED_MESH_KEY = "resolution_applied_mesh"
GENERATION_PROFILE_APPLIED_POINTS_KEY = "resolution_applied_points"
GENERATION_PROFILE_APPLIED_X_KEY = "resolution_applied_x"
GENERATION_PROFILE_APPLIED_Y_KEY = "resolution_applied_y"
GENERATION_PROFILE_APPLIED_Z_KEY = "resolution_applied_z"
GENERATION_PROFILE_BUDGET_LIMITED_KEY = "resolution_budget_limited"
GENERATION_PROFILE_BUDGET_LIMITED_THRESHOLD = 0.5
GENERATION_PROFILE_FIELD_KEY = "field"
GENERATION_PROFILE_GRID_KEY = "grid"
GENERATION_PROFILE_MESH_EXTRACT_KEY = "mesh_extract"
GENERATION_PROFILE_REQUESTED_MESH_KEY = "resolution_requested_mesh"
GENERATION_PROFILE_REQUESTED_SPACING_KEY = "resolution_requested_spacing_mm"
GENERATION_PROFILE_APPLIED_SPACING_KEY = "resolution_applied_spacing_mm"
GENERATION_PROFILE_STATS_KEY = "stats"
GENERATION_PROFILE_THICKNESS_KEY = "thickness"
GENERATION_PROFILE_TOTAL_KEY = "total"
GENERATION_PROFILE_PHYSICAL_THICKNESS_KEY = PHYSICAL_THICKNESS_PROFILE_KEY
GENERATION_PROFILE_PHYSICAL_THICKNESS_APPROXIMATE_KEY = PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY
GENERATION_PHYSICAL_THICKNESS_TEMPLATE = " | Physical Thickness{marker}{thickness:.3g} mm"
GENERATION_RESOLUTION_SUMMARY_TEMPLATE = " | Grid: {x}x{y}x{z} | Spacing: {requested_spacing:.4g}->{applied_spacing:.4g} mm | Points: {applied_points:,}{limit_note}"
GENERATION_STATUS_CANCELLING_TEMPLATE = "{title} generation is cancelling..."
GENERATION_TIMING_SUMMARY_TEMPLATE = " | Calculation Time: {total:.2f} s (grid {grid:.2f} s, field {field:.2f} s, thickness calculation {thickness:.2f} s, mesh {mesh:.2f} s, stats {stats:.2f} s)"
GENERATION_VIEWPORT_UNAVAILABLE_NOTE = " | Viewport unavailable; model generated and export is available."
GENERATION_RATIO_PERCENT_THRESHOLD = 1.0
MULTIPLE_STATUS_EMPTY_SUFFIX = ""
MULTIPLE_STATUS_PROFILE_KEY = "multiple_samples"
MULTIPLE_STATUS_PREFIX = " | Samples: "
MULTIPLE_STATUS_SAMPLE_TEMPLATE = (
    "{name}: {family}/{structure} D {density:.2f}% P {porosity:.2f}% "
    "A {area:.3g} V {volume:.3g}"
)
PREVIEW_LABEL = "preview"
REGION_GENERATION_ERROR_HEADLINE = "Failed to generate Region Studio."
REGION_GENERATION_ERROR_MODE = "Region Studio"
REGION_GENERATION_MODES = {"Region Studio", "Contacts", *CAD_STRUCTURE_MODES}
TURKISH_GENERATION_ERROR_HEADLINE_TEMPLATE = "{label} olusturulamadi."
TURKISH_GENERATION_ERROR_TITLE = "Olusturma Hatasi"
