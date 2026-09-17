from services.lattice_export_filename import build_lattice_export_filename
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.solid_mesh_export_constants import (
    SOLID_MESH_EXPORT_ABAQUS_PREFIX,
    SOLID_MESH_EXPORT_ANSYS_PREFIX,
)
from ui_components.solid_mesh_export_dialog import solid_mesh_export_path


class _Selector:
    def __init__(self, text: str) -> None:
        self.text = text

    def currentText(self) -> str:
        return self.text


class _ExportHost:
    current_mode = "Normal"
    current_model = None
    inputs = {"Normal_type": _Selector("BCC")}


def test_export_filename_uses_selected_lattice_for_each_format() -> None:
    """Selected lattice names must replace the old branded export defaults."""
    assert build_lattice_export_filename("BCC", "Gitterburg_output") == "BCC"
    assert build_lattice_export_filename("Gyroid", "Gitterburg_solid.step") == "Gyroid.step"
    assert build_lattice_export_filename("Gyroid", "Gitterburg_solid.inp") == "Gyroid.inp"


def test_export_filename_removes_title_details_and_invalid_characters() -> None:
    """Generated title details and filesystem-invalid characters must not leak."""
    assert build_lattice_export_filename("BCC / Gyroid | Hybrid", "fallback.stl") == "BCC _ Gyroid.stl"


def test_export_filename_keeps_fallback_without_a_lattice_name() -> None:
    """Non-lattice exports must retain their established fallback filename."""
    assert build_lattice_export_filename("", "Gitterburg_output") == "Gitterburg_output"


def test_main_export_path_reads_the_current_structure_selector() -> None:
    """The UI path must not restore the old branded filename fallback."""
    filename = MainWindowGeometryProjectMixin._lattice_export_filename(
        _ExportHost(), "Gitterburg_solid.step"
    )
    assert filename == "BCC.step"


def test_fem_export_adds_only_the_selected_solver_extension() -> None:
    """A format-neutral lattice basename must not retain the old INP suffix."""
    assert solid_mesh_export_path("BCC", SOLID_MESH_EXPORT_ABAQUS_PREFIX) == "BCC.inp"
    assert solid_mesh_export_path("Gyroid", SOLID_MESH_EXPORT_ANSYS_PREFIX) == "Gyroid.cdb"
