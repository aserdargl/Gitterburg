"""Shared dialog and writer for finite-element volume meshes."""

from pathlib import Path

from services.fea_mesh_exporter import export_abaqus_volume_inp, export_ansys_volume_cdb
from services.file_dialog_history import get_save_file_name_with_filter
from ui_components.solid_mesh_export_constants import (
    SOLID_MESH_EXPORT_ABAQUS_EXTENSION,
    SOLID_MESH_EXPORT_ABAQUS_PREFIX,
    SOLID_MESH_EXPORT_ANSYS_EXTENSION,
    SOLID_MESH_EXPORT_ANSYS_PREFIX,
    SOLID_MESH_EXPORT_DEFAULT_FILENAME,
    SOLID_MESH_EXPORT_FILTER,
    SOLID_MESH_EXPORT_TITLE,
    SOLID_MESH_EXPORT_VTU_EXTENSION,
)


def export_solid_mesh(
    parent, solid: object, default_filename: str = SOLID_MESH_EXPORT_DEFAULT_FILENAME
) -> str | None:
    """Prompt for and export a tetrahedral or hexahedral volume mesh."""
    selection = select_solid_mesh_export_path(parent, default_filename)
    if selection is None:
        return None
    output, selected_filter = selection
    write_solid_mesh(solid, output, selected_filter)
    return output


def select_solid_mesh_export_path(
    parent, default_filename: str = SOLID_MESH_EXPORT_DEFAULT_FILENAME
) -> tuple[str, str] | None:
    """Prompt for a volume-mesh target without writing it in the UI thread."""
    path, selected_filter = get_save_file_name_with_filter(
        parent, SOLID_MESH_EXPORT_TITLE, default_filename, SOLID_MESH_EXPORT_FILTER
    )
    if not path:
        return None
    output = solid_mesh_export_path(path, selected_filter)
    return output, selected_filter


def write_solid_mesh(solid: object, output: str, selected_filter: str) -> None:
    """Write the volume mesh in the selected solver format."""
    if selected_filter.startswith(SOLID_MESH_EXPORT_ABAQUS_PREFIX):
        export_abaqus_volume_inp(Path(output), solid)
        return
    if selected_filter.startswith(SOLID_MESH_EXPORT_ANSYS_PREFIX):
        export_ansys_volume_cdb(Path(output), solid)
        return
    solid.save(output)


def solid_mesh_export_path(path: str, selected_filter: str) -> str:
    """Add the extension associated with the selected solid-mesh format."""
    extension = SOLID_MESH_EXPORT_VTU_EXTENSION
    if selected_filter.startswith(SOLID_MESH_EXPORT_ABAQUS_PREFIX):
        extension = SOLID_MESH_EXPORT_ABAQUS_EXTENSION
    elif selected_filter.startswith(SOLID_MESH_EXPORT_ANSYS_PREFIX):
        extension = SOLID_MESH_EXPORT_ANSYS_EXTENSION
    return path if path.lower().endswith(extension) else f"{path}{extension}"
