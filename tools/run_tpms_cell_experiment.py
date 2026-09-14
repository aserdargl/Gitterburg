"""Run python -m tools.run_tpms_cell_experiment for a complete capped Schwarz P cell."""

import json
from time import perf_counter

import numpy as np

from services.step_geometry_reader import _load_step_shape
from services.step_roundtrip_validation import shape_metrics
from services.step_solid_kernel import export_native_step
from tools.tpms_cell_experiment_atlas import fit_patch, patch_descriptors, patch_grid
from tools.tpms_cell_experiment_constants import (
    CELL_SIZE_MM, EXPECTED_BOUNDARY_LOOPS, EXPECTED_PATCH_COUNT, GRID_SIZE, OUTPUT_DIRECTORY, REFERENCE_GRID_SIZE,
    SAMPLED_ERROR_LIMIT_MM, VALIDATION_SIZE, VOLUME_RELATIVE_TOLERANCE,
)
from tools.tpms_cell_experiment_kernel import boundary_wires, capped_solid, sew_faces, surface_faces
from tools.tpms_cell_experiment_validation import analytic_surface_area, restored_surfaces, sampled_errors


def build_cell():
    """Build the nodal zero-level interface and cap its six cube-boundary loops."""
    descriptors = patch_descriptors()
    if len(descriptors) != EXPECTED_PATCH_COUNT:
        raise RuntimeError("Full-cell atlas does not contain every expected patch")
    surfaces = tuple(fit_patch(patch_grid(index, reflection, GRID_SIZE)) for index, reflection in descriptors)
    faces = surface_faces(surfaces)
    interface, interface_diagnostics = sew_faces(faces)
    wires = boundary_wires(interface)
    if len(wires) != EXPECTED_BOUNDARY_LOOPS:
        raise RuntimeError(f"Expected six cube-boundary loops, received {len(wires)}")
    solid, solid_diagnostics = capped_solid(faces, wires)
    return surfaces, descriptors, solid, dict(interface=interface_diagnostics, solid=solid_diagnostics,
                                            boundary_loops=len(wires), interface_area_mm2=shape_metrics(interface)["area"])


def validate_export(path, solid, surfaces, descriptors):
    """Write/read STEP and independently verify sampled shape and symmetric phase volume."""
    metrics = export_native_step(path, solid)
    restored = _load_step_shape(path)
    recovered = restored_surfaces(restored, surfaces)
    before, after = sampled_errors(surfaces, descriptors, VALIDATION_SIZE), sampled_errors(recovered, descriptors, VALIDATION_SIZE)
    expected_volume = CELL_SIZE_MM ** 3 / 2
    passed = max(before.max(), after.max()) <= SAMPLED_ERROR_LIMIT_MM
    volume_pass = np.isclose(metrics["volume"], expected_volume, rtol=VOLUME_RELATIVE_TOLERANCE, atol=0)
    return dict(roundtrip=metrics, max_source_sampled_distance_mm=float(before.max()),
                max_restored_sampled_distance_mm=float(after.max()), sampled_error_pass=bool(passed),
                expected_phase_volume_mm3=expected_volume, phase_volume_pass=bool(volume_pass),
                spline_face_count=len(recovered), bytes=path.stat().st_size)


def main():
    """Persist actual full-cell results and fail the run if accuracy checks fail."""
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    surfaces, descriptors, solid, diagnostics = build_cell()
    report = validate_export(OUTPUT_DIRECTORY / "primitive_cell_solid.step", solid, surfaces, descriptors)
    report.update(structure="S. Primitive", morphology="One zero-level solid phase; not a thickened sheet",
                  cell_size_mm=CELL_SIZE_MM, grid_size=GRID_SIZE, diagnostics=diagnostics,
                  independent_samples=len(descriptors) * VALIDATION_SIZE ** 2,
                  reference_interface_area_mm2=analytic_surface_area(descriptors, REFERENCE_GRID_SIZE),
                  elapsed_seconds=perf_counter() - started)
    (OUTPUT_DIRECTORY / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    print(json.dumps(report, indent=2))
    if not report["sampled_error_pass"] or not report["phase_volume_pass"]:
        raise RuntimeError("Full-cell sampled accuracy or phase volume check failed")


if __name__ == "__main__":
    main()

