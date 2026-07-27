from constants import C_BTN_BLUE


CAD_MESH_BUTTON_TEXT = "Mesh"
CAD_MESH_ENABLED_TOOLTIP = "General CAD mesh is ON."
CAD_MESH_DISABLED_TOOLTIP = "General CAD mesh is OFF."
CAD_MESH_DISABLED_STATUS = "General Mesh OFF."
CAD_MESH_EMPTY_STATUS = "Import geometry first."
CAD_MESH_ENABLED_STYLE = (
    f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
    "border-radius: 6px; border: 1px solid #17385C; padding: 0px; font-size: 10px; }}"
    "QPushButton:hover { border: 1px solid #0F2745; }"
    "QPushButton:pressed { padding: 0px; }"
)
CAD_MESH_DISABLED_STYLE = (
    "QPushButton { background: #E4E0D5; color: #6E6758; font-weight: 700; "
    "border-radius: 6px; border: 1px solid #C8BEAA; padding: 0px; font-size: 10px; }"
    "QPushButton:hover { border: 1px solid #AFA48F; }"
    "QPushButton:pressed { padding: 0px; }"
)

