from services.mesh_representation import SURFACE_MESH, TETRAHEDRAL_VOLUME
from services.mesh_export_constants import MESH_EXPORT_FORMAT_3MF, MESH_EXPORT_FORMAT_STL
from services.tetra_interior_policy import TETRA_INTERIOR_SIZE_FACTOR
from .command_bar_constants import COMMAND_BUTTON_HEIGHT

STICKY_ACTION_ROW_SPACING = 5
STICKY_PREVIEW_BUTTON_TEXT = "P"
STICKY_OUTPUT_BUTTON_TEXT = "Output"
STICKY_PREVIEW_BUTTON_TOOLTIP = (
    "Generate complete Cuboid BCC/FCC/Octet/Cubic Strut models directly as mesh-free beam geometry."
)
STICKY_SURFACE_EXPORT_BUTTON_TEXT = "Surface"
STICKY_STL_EXPORT_BUTTON_TEXT = MESH_EXPORT_FORMAT_STL
STICKY_3MF_EXPORT_BUTTON_TEXT = MESH_EXPORT_FORMAT_3MF
STICKY_SURFACE_EXPORT_BUTTON_TOOLTIP = "Export a standard surface mesh such as STL or 3MF."
STICKY_FEM_MESH_BUTTON_TEXT = "FEM Mesh"
STICKY_FEM_MESH_BUTTON_TOOLTIP = "Prepare a tetrahedral or hexahedral mesh for solver export."
STICKY_STEP_SOLID_BUTTON_TEXT = "STEP"
STICKY_STEP_SOLID_BUTTON_TOOLTIP = "Export geometry as STEP solids or open surfaces; reopen and verify the result."
STICKY_CAD_MESH_BUTTON_TEXT = "Mesh"
STICKY_CAD_MESH_BUTTON_TOOLTIP = "Apply mesh spacing to every CAD region."
STICKY_DOCK_OBJECT_NAME = "StickyActionsDock"
STICKY_HEADER_CONTROL_HEIGHT = COMMAND_BUTTON_HEIGHT
STICKY_MESH_AUTO_TOOLTIP = "Use size-aware mesh spacing for the active mode."
STICKY_MESH_DEFAULT_UNIT = "mm"
STICKY_MESH_INPUT_DECIMALS = 3
STICKY_MESH_INPUT_STEP = 0.005
STICKY_REPRESENTATION_COMBO_WIDTH = 112
STICKY_REPRESENTATION_ITEMS = (
    ("Surface", SURFACE_MESH),
    ("Tetra Volume", TETRAHEDRAL_VOLUME),
)
STICKY_REPRESENTATION_TOOLTIP = (
    "Generate a triangle surface or fill the material region with tetrahedral volume cells."
)
STICKY_ADAPTIVE_INTERIOR_TEXT = f"Adaptive Interior ×{TETRA_INTERIOR_SIZE_FACTOR:g}"
STICKY_ADAPTIVE_INTERIOR_TOOLTIP = (
    "Preserve the generated surface and target interior tetrahedra at three times "
    "the applied surface mesh spacing."
)
STICKY_MESH_LINE_EDIT_STYLE = (
    "QLineEdit { background: transparent; color: #18212F; border: none; "
    "padding: 0px; min-height: 0px; max-height: 16777215px; font-size: 10pt; }"
    "QLineEdit:disabled { color: #8B8172; }"
)
STICKY_MESH_SPINBOX_STYLE = (
    "QDoubleSpinBox { background: #FFFFFF; color: #18212F; border: 1px solid #D1D9E6; "
    "border-radius: 10px; padding: 0px 4px; font-size: 10pt; "
    f"min-height: {STICKY_HEADER_CONTROL_HEIGHT - 2}px; max-height: {STICKY_HEADER_CONTROL_HEIGHT - 2}px; }}"
    "QDoubleSpinBox:focus { background: #FCFDFF; border: 1px solid #3B82F6; }"
    "QDoubleSpinBox:disabled { background: #E8E3D8; color: #8B8172; border: 1px solid #C8BEAA; }"
    "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0px; border: none; }"
)
STICKY_MESH_UNIT_COMBO_STYLE = (
    "QComboBox { background: #FFFFFF; color: #18212F; border: 1px solid #D1D9E6; "
    "border-radius: 8px; padding: 0px 0px 0px 2px; font-size: 9pt; "
    f"min-height: {STICKY_HEADER_CONTROL_HEIGHT - 2}px; max-height: {STICKY_HEADER_CONTROL_HEIGHT - 2}px; }}"
    "QComboBox::drop-down { width: 0px; border: none; background: transparent; }"
)
STICKY_MESH_UNIT_TEXT_STYLE = (
    "QComboBox, QComboBox:hover, QComboBox:focus, QComboBox:disabled { "
    "background: transparent; color: #18212F; border: none; border-radius: 0px; "
    "padding: 0px 0px 0px 2px; font-size: 9pt; "
    f"min-height: {STICKY_HEADER_CONTROL_HEIGHT}px; max-height: {STICKY_HEADER_CONTROL_HEIGHT}px; }}"
    "QComboBox::drop-down { width: 0px; border: none; background: transparent; }"
    "QComboBox::down-arrow { image: none; width: 0px; height: 0px; }"
)
