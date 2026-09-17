"""Run with python -m tools.run_gyroid_cpia_experiment; no production changes."""

import json
from time import perf_counter

from tools.gyroid_cpia_constants import (
    CONTROL_POINT_COUNT, OUTPUT_DIRECTORY, SAMPLED_ERROR_LIMIT_MM, VALIDATION_GRID_SIZE,
)
from tools.gyroid_cpia_fitting import (
    fit_constrained, fit_independent, open_uniform_knots, sampled_errors, seam_metrics,
)
from tools.gyroid_cpia_geometry import adjoining_patch_grids, gyroid_value
from tools.gyroid_cpia_step import export_patch_pair, readback_distances


def run_experiment(output_directory=OUTPUT_DIRECTORY):
    """Fit, export, reimport, and measure independent and constrained variants."""
    output_directory.mkdir(parents=True, exist_ok=True)
    samples = adjoining_patch_grids(CONTROL_POINT_COUNT)
    references = adjoining_patch_grids(VALIDATION_GRID_SIZE)
    knots = open_uniform_knots(CONTROL_POINT_COUNT)
    started = perf_counter()
    independent = [fit_independent(patch, knots) for patch in samples]
    constrained = fit_constrained(*samples, knots)
    report = _report(independent, constrained, references, knots, output_directory)
    report["elapsed_seconds"] = perf_counter() - started
    return report


def _report(independent, constrained, references, knots, output_directory):
    independent_poles = [result[0] for result in independent]
    constrained_poles = list(constrained[:2])
    report = _metadata(independent, constrained, references)
    report["independent"] = _variant("independent", independent_poles, references, knots, output_directory)
    report["constrained"] = _variant("constrained", constrained_poles, references, knots, output_directory)
    return report


def _variant(name, poles, references, knots, output_directory):
    path = output_directory / f"gyroid_{name}.step"
    errors = [sampled_errors(patch, reference, knots) for patch, reference in zip(poles, references)]
    exchange = export_patch_pair(path, *poles, knots)
    readback = [readback_distances(path, reference) for reference in references]
    maximum = max(item["maximum_mm"] for item in errors + readback)
    return {"seam": seam_metrics(*poles, knots), "patch_errors": errors,
            "step_readback_errors": readback, "step": exchange,
            "sampled_error_pass": maximum <= SAMPLED_ERROR_LIMIT_MM}


def _metadata(independent, constrained, references):
    phases = references[0] * (2.0 * 3.141592653589793 / 2.0)
    return {"structure": "Gyroid", "scope": "Two adjoining analytic graph patches; open surface",
            "method": "float64 PIA with projected C0/C1/C2 seam constraints",
            "limitations": "Not the paper's full fundamental-patch atlas or a closed TPMS solid",
            "control_points_per_patch": CONTROL_POINT_COUNT**2,
            "independent_iterations": [item[1] for item in independent],
            "constrained_iterations": constrained[2],
            "reference_equation_max_abs": float(abs(gyroid_value(phases)).max())}


def main():
    """Persist the measured experiment report."""
    report = run_experiment()
    path = OUTPUT_DIRECTORY / "report.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

