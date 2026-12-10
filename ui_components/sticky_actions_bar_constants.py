from services.mesh_export_constants import MESH_EXPORT_FORMAT_3MF, MESH_EXPORT_FORMAT_STL
from .command_bar_constants import COMMAND_BUTTON_HEIGHT

STICKY_ACTION_ROW_SPACING = 5
STICKY_OUTPUT_BUTTON_TEXT = "Output"
STICKY_SURFACE_EXPORT_BUTTON_TEXT = "Surface"
STICKY_STL_EXPORT_BUTTON_TEXT = MESH_EXPORT_FORMAT_STL
STICKY_3MF_EXPORT_BUTTON_TEXT = MESH_EXPORT_FORMAT_3MF
STICKY_SURFACE_EXPORT_BUTTON_TOOLTIP = "Export a standard surface mesh such as STL or 3MF."
STICKY_STEP_SOLID_BUTTON_TEXT = "STEP"
STICKY_STEP_SOLID_BUTTON_TOOLTIP = "Export geometry as STEP solids or open surfaces; reopen and verify the result."
STICKY_CAD_MESH_BUTTON_TEXT = "Regions"
STICKY_CAD_MESH_BUTTON_TOOLTIP = "Apply mesh spacing to every CAD region."
STICKY_DOCK_OBJECT_NAME = "StickyActionsDock"
STICKY_HEADER_CONTROL_HEIGHT = COMMAND_BUTTON_HEIGHT
STICKY_MESH_AUTO_TOOLTIP = "Use size-aware mesh spacing for the active mode."
STICKY_MESH_DEFAULT_UNIT = "mm"
STICKY_MESH_INPUT_DECIMALS = 3
STICKY_MESH_INPUT_STEP = 0.005
STICKY_MESH_LINE_EDIT_STYLE = (
    "QLineEdit { background: transparent; color: #0F172A; border: none; "
    "padding: 0px; min-height: 0px; max-height: 16777215px; font-size: 11px; }"
    "QLineEdit:disabled { color: #8B8172; }"
)
STICKY_MESH_SPINBOX_STYLE = (
    "QDoubleSpinBox { background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; "
    "border-radius: 4px; padding: 0px 2px; font-size: 11px; "
    f"min-height: {STICKY_HEADER_CONTROL_HEIGHT - 2}px; max-height: {STICKY_HEADER_CONTROL_HEIGHT - 2}px; }}"
    "QDoubleSpinBox:hover { border-color: #93C5FD; }"
    "QDoubleSpinBox:focus { border-color: #3B82F6; }"
    "QDoubleSpinBox:disabled { background: #E8E3D8; color: #8B8172; border: 1px solid #C8BEAA; }"
    "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: none; }"
)
STICKY_MESH_UNIT_TEXT_STYLE = (
    "QComboBox, QComboBox:hover, QComboBox:focus, QComboBox:disabled { "
    "background: transparent; color: #18212F; border: none; border-radius: 0px; "
    "padding: 0px; font-size: 9pt; "
    f"min-height: {STICKY_HEADER_CONTROL_HEIGHT}px; max-height: {STICKY_HEADER_CONTROL_HEIGHT}px; }}"
    "QComboBox::drop-down { width: 0px; border: none; background: transparent; }"
    "QComboBox::down-arrow { image: none; width: 0px; height: 0px; }"
)
