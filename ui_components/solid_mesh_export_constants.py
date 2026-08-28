"""Constants for finite-element volume-mesh exports."""

from branding import active_brand

SOLID_MESH_EXPORT_TITLE = "Solver Export"
SOLID_MESH_EXPORT_DEFAULT_FILENAME = f"{active_brand().export_prefix}_solid.inp"
SOLID_MESH_EXPORT_FILTER = "Abaqus Solid Mesh (*.inp);;Ansys Solid Mesh (*.cdb);;VTU Volume Mesh (*.vtu)"
SOLID_MESH_EXPORT_ABAQUS_PREFIX = "Abaqus"
SOLID_MESH_EXPORT_ANSYS_PREFIX = "Ansys"
SOLID_MESH_EXPORT_VTU_EXTENSION = ".vtu"
SOLID_MESH_EXPORT_ABAQUS_EXTENSION = ".inp"
SOLID_MESH_EXPORT_ANSYS_EXTENSION = ".cdb"
