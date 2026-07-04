from __future__ import annotations

from dataclasses import dataclass

from services.signed_field_hex_mesher import hexahedralize_signed_field
from services.signed_field_volume_mesher import tetrahedralize_signed_field
from services.result import Result
from services.solid_volume_source import solid_volume_input_from_model
from services.solid_volume_transform import apply_solid_volume_transform
from services.solid_volume_constants import VTK_HEXAHEDRON_CELL_TYPE, VTK_TETRA_CELL_TYPE


MESH_WORKSPACE_NO_MODEL = "No mesh is loaded."
MESH_WORKSPACE_READY = "Surface mesh ready for FEM preprocessing."
MESH_WORKSPACE_FAILED = "Surface mesh preparation failed."
MESH_WORKSPACE_NON_TRIANGLE_WARNING = "Surface contains non-triangle cells."
MESH_WORKSPACE_HEX_READY = "Fast hexahedral mesh ready."
MESH_WORKSPACE_HEX_FAILED = "Fast hex mesh preparation failed."
MESH_WORKSPACE_SOLID_READY = "Solid tetrahedral mesh ready."
MESH_WORKSPACE_SOLID_FAILED = "Solid mesh preparation failed."


@dataclass(frozen=True)
class MeshWorkspaceStats:
    """Summary values shown in the Mesh workspace."""

    points: int
    cells: int
    is_all_triangles: bool
    is_manifold: bool | None
    bounds_text: str


@dataclass(frozen=True)
class MeshWorkspaceResult:
    """Result object for mesh workspace operations."""

    ok: bool
    message: str
    mesh: object | None = None
    stats: MeshWorkspaceStats | None = None


@dataclass(frozen=True)
class SolidMeshStats:
    """Summary values for a volume mesh."""

    points: int
    cells: int
    tetrahedra: int
    hexahedra: int
    bounds_text: str


@dataclass(frozen=True)
class SolidMeshResult:
    """Result object for volume mesh operations."""

    ok: bool
    message: str
    solid_mesh: object | None = None
    stats: SolidMeshStats | None = None


def prepare_surface_mesh(mesh: object | None) -> MeshWorkspaceResult:
    """Return a cleaned triangular surface mesh for the current object."""
    if mesh is None:
        return MeshWorkspaceResult(False, MESH_WORKSPACE_NO_MODEL)
    try:
        prepared = _prepare_mesh(mesh)
    except Exception as exc:
        return MeshWorkspaceResult(False, f"{MESH_WORKSPACE_FAILED}: {exc}")
    stats = mesh_workspace_stats(prepared)
    if stats.points <= 0 or stats.cells <= 0:
        return MeshWorkspaceResult(False, MESH_WORKSPACE_NO_MODEL)
    return MeshWorkspaceResult(True, _ready_message(stats), prepared, stats)


def prepare_solid_mesh(mesh: object | None, model: object | None = None) -> SolidMeshResult:
    """Return a tetrahedral volume mesh from the generated signed field."""
    surface = prepare_surface_mesh(mesh)
    if not surface.ok:
        return SolidMeshResult(False, surface.message)
    volume_result = _tet_volume_mesh(model)
    if not volume_result.is_success or volume_result.value is None:
        return SolidMeshResult(False, str(volume_result.error))
    stats = solid_mesh_stats(volume_result.value)
    if stats.cells <= 0:
        return SolidMeshResult(False, MESH_WORKSPACE_SOLID_FAILED)
    return SolidMeshResult(True, MESH_WORKSPACE_SOLID_READY, volume_result.value, stats)


def prepare_fast_hex_mesh(mesh: object | None, model: object | None = None) -> SolidMeshResult:
    """Return a fast hexahedral volume mesh from the generated signed field."""
    surface = prepare_surface_mesh(mesh)
    if not surface.ok:
        return SolidMeshResult(False, surface.message)
    volume_result = _hex_volume_mesh(model)
    if not volume_result.is_success or volume_result.value is None:
        return SolidMeshResult(False, str(volume_result.error))
    stats = solid_mesh_stats(volume_result.value)
    if stats.cells <= 0:
        return SolidMeshResult(False, MESH_WORKSPACE_HEX_FAILED)
    return SolidMeshResult(True, MESH_WORKSPACE_HEX_READY, volume_result.value, stats)


def mesh_workspace_stats(mesh: object | None) -> MeshWorkspaceStats:
    """Build display stats for a mesh-like object."""
    if mesh is None:
        return MeshWorkspaceStats(0, 0, False, None, "-")
    points = int(getattr(mesh, "n_points", 0) or 0)
    cells = int(getattr(mesh, "n_cells", 0) or 0)
    return MeshWorkspaceStats(
        points,
        cells,
        _all_cells_are_triangles(mesh),
        _mesh_manifold_state(mesh),
        _format_bounds(getattr(mesh, "bounds", None)),
    )


def solid_mesh_stats(mesh: object | None) -> SolidMeshStats:
    """Build display stats for a volume mesh."""
    if mesh is None:
        return SolidMeshStats(0, 0, 0, 0, "-")
    points = int(getattr(mesh, "n_points", 0) or 0)
    cells = int(getattr(mesh, "n_cells", 0) or 0)
    return SolidMeshStats(points, cells, _cell_type_count(mesh, VTK_TETRA_CELL_TYPE), _cell_type_count(mesh, VTK_HEXAHEDRON_CELL_TYPE), _format_bounds(getattr(mesh, "bounds", None)))


def _prepare_mesh(mesh: object) -> object:
    surface = _call_if_present(mesh, "extract_surface", algorithm="dataset_surface")
    triangulated = _call_if_present(surface, "triangulate")
    _remove_invalid_cell_data(triangulated)
    return _call_if_present(triangulated, "clean")


def _tet_volume_mesh(model: object | None):
    return _volume_mesh(model, tetrahedralize_signed_field)


def _hex_volume_mesh(model: object | None):
    return _volume_mesh(model, hexahedralize_signed_field)


def _volume_mesh(model: object | None, mesher):
    source_result = solid_volume_input_from_model(model)
    if not source_result.is_success or source_result.value is None:
        return source_result
    mesh_result = mesher(source_result.value)
    if not mesh_result.is_success or mesh_result.value is None:
        return mesh_result
    return Result.ok(apply_solid_volume_transform(mesh_result.value, model))


def _call_if_present(target: object, name: str, **kwargs) -> object:
    method = getattr(target, name, None)
    if method is None:
        return target
    try:
        return method(**kwargs)
    except TypeError:
        return method()


def _remove_invalid_cell_data(mesh: object) -> None:
    cell_data = getattr(mesh, "cell_data", None)
    if cell_data is None:
        return
    cell_count = int(getattr(mesh, "n_cells", 0) or 0)
    for key in list(cell_data.keys()):
        if _cell_data_length(cell_data[key]) != cell_count:
            cell_data.pop(key, None)


def _cell_data_length(value: object) -> int:
    try:
        return int(len(value))
    except TypeError:
        return -1


def _cell_type_count(mesh: object, target_cell_type: int) -> int:
    celltypes = getattr(mesh, "celltypes", None)
    if celltypes is None:
        return int(getattr(mesh, "n_cells", 0) or 0)
    return sum(1 for cell_type in celltypes if int(cell_type) == target_cell_type)


def _all_cells_are_triangles(mesh: object) -> bool:
    faces = getattr(mesh, "faces", None)
    if faces is None:
        return True
    values = list(faces)
    index = 0
    while index < len(values):
        size = int(values[index])
        if size != 3:
            return False
        index += size + 1
    return True


def _mesh_manifold_state(mesh: object) -> bool | None:
    value = getattr(mesh, "is_manifold", None)
    return None if value is None else bool(value)


def _format_bounds(bounds: object) -> str:
    if bounds is None:
        return "-"
    values = [float(value) for value in bounds]
    if len(values) != 6:
        return "-"
    x = values[1] - values[0]
    y = values[3] - values[2]
    z = values[5] - values[4]
    return f"{x:.3g} x {y:.3g} x {z:.3g} mm"


def _ready_message(stats: MeshWorkspaceStats) -> str:
    if stats.is_all_triangles:
        return MESH_WORKSPACE_READY
    return MESH_WORKSPACE_NON_TRIANGLE_WARNING
