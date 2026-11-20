"""Connect Gitterburg geometry to the standalone RustMech volume mesher."""

from copy import copy
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkbenchMeshResult:
    grid: object
    preview: object
    element_type: str
    method: str
    discarded_cells: int


def generate_workbench_mesh(
    settings, *, model=None, surface=None, path="", chunked=False, surface_backend="flying_edges",
    on_progress=None,
) -> WorkbenchMeshResult:
    from mesh_module.rustmech_mesh import generate_volume_mesh, make_surface, mesh_closed_surface
    from mesh_module.rustmech_mesh.imported_geometry import read_polygonal_surface
    from mesh_module.rustmech_mesh.model import TETRAHEDRAL_MESH_TYPES

    if path:
        surface = read_polygonal_surface(path)
    elif model is not None and (surface is None or getattr(model, "mesh_chunks", None)):
        surface = _materialize_model_surface(model)
    if surface is not None:
        import pyvista as pv

        if not isinstance(surface, pv.PolyData):
            surface = surface.extract_surface(algorithm="dataset_surface")
        result = mesh_closed_surface(surface, settings, chunked=chunked, on_progress=on_progress)
    else:
        if settings.mesh_type in TETRAHEDRAL_MESH_TYPES:
            surface = make_surface(
                settings, chunked=chunked, surface_backend=surface_backend, on_progress=on_progress,
            )
        result = generate_volume_mesh(settings, surface, on_progress=on_progress)

    if not result.grid.n_cells:
        raise ValueError("No volume elements found. Reduce the mesh size or check the source geometry.")
    method = result.grid.field_data.get("meshing_method", ["Rust voxel"])[0]
    # RustMech midside nodes are edge midpoints. Render the element edges
    # without VTK's quadratic face tessellation, and retain the full export grid.
    preview = result.grid.linear_copy() if settings.mesh_type in ("HEX20", "TET10") else result.grid
    return WorkbenchMeshResult(
        result.grid, preview, settings.mesh_type, str(method), result.removed_grid.n_cells,
    )


def _materialize_model_surface(model):
    import numpy as np
    import pyvista as pv

    from services.model_mesh_parts import materialize_model_mesh

    # The original model keeps its streamed representation and disk-backed chunks.
    vertices, faces = materialize_model_mesh(copy(model))
    triangles = np.column_stack((np.full(len(faces), 3, dtype=np.int32), faces))
    return pv.PolyData(vertices, triangles.ravel())
