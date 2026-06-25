from __future__ import annotations

"""Constants for generated mesh export formats."""

MESH_EXPORT_FORMAT_STL = "STL"
MESH_EXPORT_FORMAT_3MF = "3MF"
MESH_EXPORT_FORMAT_OBJ = "OBJ"
MESH_EXPORT_FORMAT_PLY = "PLY"
MESH_EXPORT_FORMAT_VTP = "VTP"
MESH_EXPORT_FORMAT_STEP = "STEP/STP"

MESH_EXPORT_EXTENSION_BY_FORMAT = {
    MESH_EXPORT_FORMAT_STL: ".stl",
    MESH_EXPORT_FORMAT_3MF: ".3mf",
    MESH_EXPORT_FORMAT_OBJ: ".obj",
    MESH_EXPORT_FORMAT_PLY: ".ply",
    MESH_EXPORT_FORMAT_VTP: ".vtp",
}

MESH_EXPORT_FILTER_BY_FORMAT = {
    MESH_EXPORT_FORMAT_STL: "STL Mesh (*.stl)",
    MESH_EXPORT_FORMAT_3MF: "3MF Mesh (*.3mf)",
    MESH_EXPORT_FORMAT_OBJ: "OBJ Mesh (*.obj)",
    MESH_EXPORT_FORMAT_PLY: "PLY Mesh (*.ply)",
    MESH_EXPORT_FORMAT_VTP: "VTP Mesh (*.vtp)",
}

MESH_EXPORT_SUPPORTED_FORMATS = tuple(MESH_EXPORT_EXTENSION_BY_FORMAT)
MESH_EXPORT_DIALOG_FORMATS = MESH_EXPORT_SUPPORTED_FORMATS + (MESH_EXPORT_FORMAT_STEP,)
MESH_EXPORT_DEFAULT_FILENAME = "Gitterburg_output"
MESH_EXPORT_DIALOG_TITLE = "Export Mesh"
MESH_EXPORT_DIALOG_SUBTITLE = "Choose a generated mesh export format."
MESH_EXPORT_UNSUPPORTED_STEP_MESSAGE = (
    "STEP/STP is a CAD surface/solid format. The current generated result is a triangle mesh, "
    "so exporting it as real STEP/STP is not supported here."
)

