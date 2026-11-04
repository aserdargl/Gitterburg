"""Shared sandwich corner-rounding parameters."""

SANDWICH_ROUNDING_KEY = "sandwich_rounding_mm"
SANDWICH_ROUNDING_SUFFIX = "sandwich_rounding"
DEFAULT_SANDWICH_ROUNDING_MM = 0.0
MAX_SANDWICH_ROUNDING_MM = 99999.9
ROUNDING_DECIMALS = 3
ROUNDING_HALF_CELL = 0.5
ROUNDING_LABEL = "Rounding"
ROUNDING_TOOLTIP = "Panel-to-core corner radius in mm; 0 keeps sharp corners. Accuracy depends on mesh spacing."
# Extra cells around the near-panel box so its distance transform matches the full block.
ROUNDING_WINDOW_EXTRA_CELLS = 1
