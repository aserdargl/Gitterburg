from __future__ import annotations

REGION_GENERATION_RESET_VALUES = (
    ("_region_generation_process", None),
    ("_region_generation_temp_dir", None),
    ("_region_generation_output_path", None),
    ("_region_generation_preview", False),
    ("_region_generation_gradient_requested", False),
    ("_region_generation_field_requested", False),
    ("_region_generation_single_input", None),
    ("_region_generation_status_prefix", None),
    ("_region_generation_cancelled", False),
    ("_region_generation_handled", False),
    ("_region_generation_watchdog", None),
)
REGION_GENERATION_TEMP_DIR_ATTR = "_region_generation_temp_dir"
REGION_GENERATION_WATCHDOG_ATTR = "_region_generation_watchdog"
