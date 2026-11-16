"""Stable navigation identifiers for TPMS."""

MAIN_TAB = ('tpms', 'TPMS')
MODES = (
    'Normal',
    'Gradient',
    'Hybrid',
    'Anisotropic',
    'Graded',
    'Shift',
    'Hierarchic',
    'Wall Layers',
    'Gyroid-Diamond Morphing',
    'Core Layers',
    'Custom Field',
    'Architecture Regions',
    'Advanced',
)

VALUE_COLLECTOR_METHODS = {
    "Custom Field": "_collect_custom_field_values",
    "Gyroid-Diamond Morphing": "_collect_morph_values",
}
