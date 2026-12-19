"""Run python -m tools.run_tpms_equation_step_experiment [--structures ...] [--cells N N N].

Equation -> surface-nets quad layout -> projected cubic B-spline patches ->
box split -> solid phase -> STEP write and readback, for every TPMS structure.
No production export routing or UI is modified.
"""

import argparse
import json
import re
import traceback
from time import perf_counter

import numpy as np

from core.libraries import TPMS_FUNCTIONS
from services.step_geometry_reader import _load_step_shape
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.GeomAbs import GeomAbs_BSplineSurface
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.TopoDS import TopoDS
from services.step_roundtrip_validation import shape_metrics
from services.step_solid_kernel import _write_shape
from tools.tpms_equation_step_constants import (
    APPROXIMATE_SEWING_TOLERANCE_MM, CHART_GRID_SHIFTS, CHART_MAX_POLES, CHART_SAMPLES, FIT_MODE, READBACK_RELATIVE_TOLERANCE, PATCH_FIT_TOLERANCE_MM, SEWING_TOLERANCE_MM,
    CELL_SIZE_MM, DEVIATION_LIMIT_MM, GRID_RESOLUTIONS, LEVEL, OUTPUT_DIRECTORY, SAMPLES_PER_PATCH,
    REFERENCE_GRID_SIZE, VOLUME_RELATIVE_TOLERANCE,
)
from tools.tpms_equation_step_field import TpmsField
from tools.tpms_equation_step_patches import fit_surfaces, patch_grids, sewn_shell, surface_deviation
from tools.tpms_equation_step_quads import surface_net
from tools.tpms_equation_step_coarse import chart_problems, fit_chart
from tools.tpms_equation_step_fitting import fit_block, pole_count
from tools.tpms_equation_step_solid import phase_solid, volume


def reference_volume(field, box_size, size=REFERENCE_GRID_SIZE):
    """Midpoint-grid volume of the solid phase, evaluated slab by slab."""
    axes = [(np.arange(size) + 0.5) * extent / size for extent in box_size]
    inside = 0
    for z in axes[2]:
        x, y = np.meshgrid(axes[0], axes[1], indexing="ij")
        points = np.stack((x, y, np.full_like(x, z)), axis=-1)
        inside += int((field.value(points) < 0).sum())
    return inside / size**3 * float(np.prod(box_size))


def build_structure(name, counts, output_directory, resolutions=GRID_RESOLUTIONS, level=LEVEL,
                    samples=SAMPLES_PER_PATCH, fit=FIT_MODE):
    """Try increasing quad resolutions until every check passes; return the report."""
    field = TpmsField(name, CELL_SIZE_MM, level)
    box_size = np.asarray(counts, dtype=float) * CELL_SIZE_MM
    expected = reference_volume(field, box_size)
    attempts = []
    for resolution in resolutions:
        attempt = _attempt(field, box_size, resolution, expected, output_directory, counts, samples, fit)
        attempts.append(attempt)
        if attempt.get("passed"):
            break
    return dict(structure=name, cells=list(counts), level=level, samples_per_patch=samples, fit=fit, reference_volume_mm3=expected,
                passed=bool(attempts[-1].get("passed")), attempts=attempts)


def _layout(field, box_size, resolution, fit):
    """Manifold surface-nets quads; chart mode also needs fold-free charts and may shift the grid."""
    shifts = CHART_GRID_SHIFTS if fit == "chart" else CHART_GRID_SHIFTS[:1]
    for shift in shifts:
        vertices, quads, diagnostics = surface_net(field, box_size, resolution, shift)
        if diagnostics["nonmanifold_edges"] or diagnostics["degenerate_quads"]:
            continue
        if fit == "chart":
            diagnostics.update(chart_problems(field, vertices, quads))
            if diagnostics["folded_charts"] or diagnostics["jumped_charts"]:
                continue
        return vertices, quads, dict(diagnostics, grid_shift=shift)
    raise ValueError("No manifold, fold-free quad layout at this resolution.")


def _surfaces(field, vertices, quads, samples, fit):
    """Per-quad interpolation, per-quad toleranced least squares, or adaptive projected charts."""
    if fit == "chart":
        fits = [item for quad in quads
                for item in fit_chart(field, vertices[quad], PATCH_FIT_TOLERANCE_MM, CHART_SAMPLES, CHART_MAX_POLES)]
        surfaces = [surface for surface, _ in fits]
        poles = sum(pole_count(surface) for surface in surfaces)
        return surfaces, max(error for _, error in fits), dict(fit=fit, count=len(surfaces), poles=poles)
    grids = patch_grids(field, vertices, quads, samples)
    if fit == "interpolate":
        surfaces = fit_surfaces(grids)
        deviation = surface_deviation(field, surfaces)
    else:
        fits = [fit_block(field, grid, PATCH_FIT_TOLERANCE_MM) for grid in grids]
        surfaces = [surface for surface, _ in fits]
        deviation = max(error for _, error in fits)
    poles = sum(pole_count(surface) for surface in surfaces)
    return surfaces, deviation, dict(fit=fit, count=len(surfaces), poles=poles)


def _attempt(field, box_size, resolution, expected, output_directory, counts, samples, fit):
    started = perf_counter()
    report = dict(resolution=resolution)
    try:
        vertices, quads, report["quads"] = _layout(field, box_size, resolution, fit)
        surfaces, report["max_deviation_mm"], report["patches"] = _surfaces(field, vertices, quads, samples, fit)
        if report["max_deviation_mm"] > DEVIATION_LIMIT_MM:
            raise ValueError("Spline deviation exceeds the limit at this resolution.")
        tolerance = SEWING_TOLERANCE_MM if fit == "interpolate" else APPROXIMATE_SEWING_TOLERANCE_MM
        shell, report["sewing"] = sewn_shell(surfaces, tolerance)
        shape, report["split"] = phase_solid(field, shell, box_size)
        report["volume_mm3"] = volume(shape)
        report["volume_error_of_box"] = abs(report["volume_mm3"] - expected) / float(np.prod(box_size))
        path = output_directory / f"{_slug(field.name)}_{'x'.join(map(str, counts))}_r{resolution}_l{field.level:g}_{fit[:3]}.step"
        report["step"] = _exchange(path, shape)
        report["passed"] = _passed(report)
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
        report["traceback"] = traceback.format_exc(limit=3)
        report["passed"] = False
    report["seconds"] = perf_counter() - started
    return report


def _exchange(path, shape):
    """Write STEP, read it back and compare validity, topology, area and volume."""
    _write_shape(path, shape, lambda *_: None)
    restored = _load_step_shape(path)
    before, after = shape_metrics(shape), shape_metrics(restored)
    return dict(path=str(path), bytes=path.stat().st_size, valid=BRepCheck_Analyzer(restored).IsValid(),
                solids=after["solids"], faces=after["faces"], bspline_faces=_bspline_faces(restored),
                same_topology=(before["solids"], before["faces"]) == (after["solids"], after["faces"]),
                area_mm2=after["area"], area_change=abs(after["area"] - before["area"]) / before["area"],
                volume_change=abs(abs(after["volume"]) - abs(before["volume"])) / abs(before["volume"]),
                readback_volume_mm3=abs(after["volume"]))


def _bspline_faces(shape):
    explorer, count = TopExp_Explorer(shape, TopAbs_FACE), 0
    while explorer.More():
        count += BRepAdaptor_Surface(TopoDS.Face_s(explorer.Current())).GetType() == GeomAbs_BSplineSurface
        explorer.Next()
    return count


def _passed(report):
    split = report["split"]
    return (report["max_deviation_mm"] <= DEVIATION_LIMIT_MM and report["sewing"]["multiple_edges"] == 0
            and split["valid"] and split["unclassified_volume_mm3"] == 0.0
            and report["volume_error_of_box"] <= VOLUME_RELATIVE_TOLERANCE
            and report["step"]["valid"] and report["step"]["same_topology"] and report["step"]["area_change"] <= READBACK_RELATIVE_TOLERANCE
            and report["step"]["volume_change"] <= READBACK_RELATIVE_TOLERANCE)


def _slug(name):
    return re.sub(r"[^A-Za-z0-9]+", "_", name.encode("ascii", "ignore").decode()).strip("_").lower() or "tpms"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--structures", nargs="*", default=sorted(TPMS_FUNCTIONS))
    parser.add_argument("--cells", nargs=3, type=int, default=(1, 1, 1))
    parser.add_argument("--resolutions", nargs="*", type=int, default=GRID_RESOLUTIONS)
    parser.add_argument("--output", default=str(OUTPUT_DIRECTORY))
    parser.add_argument("--level", type=float, default=LEVEL)
    parser.add_argument("--samples", type=int, default=SAMPLES_PER_PATCH)
    parser.add_argument("--tag", default="")
    parser.add_argument("--fit", choices=("approximate", "interpolate", "chart"), default=FIT_MODE)
    arguments = parser.parse_args()
    from pathlib import Path
    output = Path(arguments.output)
    output.mkdir(parents=True, exist_ok=True)
    reports = []
    lookup = {**{_slug(name): name for name in TPMS_FUNCTIONS}, **{name: name for name in TPMS_FUNCTIONS}}
    for name in (lookup[item] for item in arguments.structures):
        report = build_structure(name, arguments.cells, output, arguments.resolutions, arguments.level, arguments.samples,
                                 arguments.fit)
        reports.append(report)
        last = report["attempts"][-1]
        print(f"{_slug(name):28s} passed={report['passed']} res={last['resolution']} "
              f"dev={last.get('max_deviation_mm', float('nan')):.2e} "
              f"verr={last.get('volume_error_of_box', float('nan')):.2e} "
              f"patches={last.get('patches', {}).get('count')} MB={last.get('step', {}).get('bytes', 0) / 1e6:.1f} "
              f"t={sum(a['seconds'] for a in report['attempts']):.1f}s {last.get('error', '')}", flush=True)
        tag = "x".join(map(str, arguments.cells)) + arguments.tag
        (output / f"report_{tag}.json").write_text(json.dumps(reports, indent=2, default=str), encoding="ascii")


if __name__ == "__main__":
    main()
