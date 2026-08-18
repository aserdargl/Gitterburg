"""Constants for user-defined Render presets."""

RENDER_PRESET_STATE_FILE = "render_presets.json"
RENDER_PRESET_STATE_VERSION = 2
RENDER_PRESET_NAME_PREFIX = "Preset"
RENDER_PRESET_NAME_MAX_LENGTH = 40
RENDER_PRESET_GRID_COLUMNS = 2
RENDER_PRESET_MENU_SETTINGS = "Settings..."
RENDER_PRESET_MENU_RENAME = "Rename..."

BUILT_IN_RENDER_BACKGROUNDS = {
    "Studio": ((0.820, 0.835, 0.860), (0.955, 0.960, 0.968)),
    "White": ((0.960, 0.960, 0.960), (1.000, 1.000, 1.000)),
    "Slate": ((0.110, 0.125, 0.150), (0.240, 0.255, 0.285)),
    "Dark": ((0.045, 0.045, 0.055), (0.100, 0.105, 0.120)),
}
DEFAULT_RENDER_BACKGROUND = "Studio"

RENDER_CONTROL_SLIDER_DEFAULTS = {
    "shadow": 18,
    "ambient": 115,
    "diffuse": 110,
    "specular": 35,
    "specular_power": 55,
    "key_intensity": 180,
    "fill_intensity": 155,
    "rim_intensity": 80,
    "key_azimuth": -40,
    "key_elevation": 50,
}

RENDER_CONTROL_SLIDER_ATTRIBUTES = {
    "shadow": "_sl_shadow",
    "ambient": "_sl_ambient",
    "diffuse": "_sl_diffuse",
    "specular": "_sl_specular",
    "specular_power": "_sl_spec_pow",
    "key_intensity": "_sl_key_int",
    "fill_intensity": "_sl_fill_int",
    "rim_intensity": "_sl_rim_int",
    "key_azimuth": "_sl_key_az",
    "key_elevation": "_sl_key_el",
}
