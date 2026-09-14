"""Run with python -m tools.run_tpms_spline_experiment; no production changes."""

import json
from time import perf_counter

import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from services.step_geometry_reader import _load_step_shape
from services.step_solid_kernel import export_native_step, export_step_solid
from tools.tpms_spline_experiment_constants import (
    CAD_FACE_TOLERANCE_MM, CELL_SIZE_MM, GRID_SIZES, OUTPUT_DIRECTORY,
    SAMPLED_ERROR_LIMIT_MM, VALIDATION_GRID_SIZE,
)
from tools.tpms_spline_experiment_surface import fit_surface, quad_faces, sampled_distances, surface_grid


def write_quad_mesh(path, grid, quads):
    """Save the actual intermediate four-sided sampling network as OBJ."""
    vertices = ["v " + " ".join(map(str, point)) for point in grid.reshape(-1, 3)]
    faces = ["f " + " ".join(map(str, face + 1)) for face in quads]
    path.write_text("\n".join(vertices + faces) + "\n", encoding="ascii")


def export_pair(size, surface, grid, quads):
    """Write and read back both spline and faceted versions of the same patch."""
    spline_path = OUTPUT_DIRECTORY / f"primitive_{size}_spline.step"
    triangle_path = OUTPUT_DIRECTORY / f"primitive_{size}_faceted.step"
    started = perf_counter()
    face = BRepBuilderAPI_MakeFace(surface, CAD_FACE_TOLERANCE_MM).Face()
    spline = export_native_step(spline_path, face)
    spline["open_components"] = 1
    spline_seconds = perf_counter() - started
    triangles = np.concatenate((quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]))
    started = perf_counter()
    faceted = export_step_solid(triangle_path, grid.reshape(-1, 3), triangles, allow_open=True)
    return dict(spline=spline, faceted=faceted, spline_bytes=spline_path.stat().st_size,
                faceted_bytes=triangle_path.stat().st_size, spline_export_seconds=spline_seconds,
                faceted_export_seconds=perf_counter() - started)


def restored_distances(size):
    """Sample the actual reimported STEP surface against the analytic reference."""
    shape = _load_step_shape(OUTPUT_DIRECTORY / f"primitive_{size}_spline.step")
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    surface = BRep_Tool.Surface_s(TopoDS.Face_s(explorer.Current()))
    return sampled_distances(surface, surface_grid(VALIDATION_GRID_SIZE))


def run_case(size):
    """Fit and validate one resolution against independently sampled analytic points."""
    grid, quads = surface_grid(size), quad_faces(size)
    write_quad_mesh(OUTPUT_DIRECTORY / f"primitive_{size}_quads.obj", grid, quads)
    started = perf_counter()
    surface = fit_surface(grid)
    fitting_seconds = perf_counter() - started
    errors = sampled_distances(surface, surface_grid(VALIDATION_GRID_SIZE))
    report = export_pair(size, surface, grid, quads)
    restored_errors = restored_distances(size)
    report.update(grid_size=size, quad_count=len(quads), fitting_seconds=fitting_seconds,
                  max_sampled_distance_mm=float(errors.max()), rms_sampled_distance_mm=float(np.sqrt(np.mean(errors ** 2))),
                  max_restored_sampled_distance_mm=float(restored_errors.max()),
                  sampled_error_pass=bool(max(errors.max(), restored_errors.max()) <= SAMPLED_ERROR_LIMIT_MM))
    return report


def main():
    """Persist measured results and explicit limits of this open-patch experiment."""
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    report = dict(structure="S. Primitive", cell_size_mm=CELL_SIZE_MM,
                  scope="Open analytic graph patch; not a complete TPMS cell or thickened solid",
                  method="Analytic quad sampling -> cubic C2 B-spline -> STEP",
                  limitations="No arbitrary mesh quadrangulation, patch sewing, or bidirectional Hausdorff certification",
                  validation_samples=VALIDATION_GRID_SIZE ** 2, sampled_error_limit_mm=SAMPLED_ERROR_LIMIT_MM,
                  cases=[run_case(size) for size in GRID_SIZES])
    (OUTPUT_DIRECTORY / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
