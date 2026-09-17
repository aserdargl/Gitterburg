"""Exercise every TPMS matrix case through the hybrid CAD B-Rep route."""

import json
import sys
from time import perf_counter

from services.model_generation_result import generate_model_result
from services.step_mesh_exporter import export_step_geometry
from tools.cad_brep_matrix_constants import CAD_BREP_MATRIX_DIRECTORY
from tools.run_step_quad_matrix import cases, values


def run_case(index, request):
    """Generate one CAD-selected model and verify its retained B-Rep through STEP."""
    started = perf_counter()
    model_result = generate_model_result("Normal", _cad_values(request), None, None, None, False)
    if not model_result.is_success:
        return _failure(index, request, model_result.error, started)
    return _export_case(index, request, model_result.value, started)


def _cad_values(request):
    return {**values(*request), "production_model": "cad", "cad_surface_tolerance_mm": 0.001}


def _export_case(index, request, model, started):
    path = CAD_BREP_MATRIX_DIRECTORY / f"case_{index:02d}.step"
    try:
        report = export_step_geometry(path, model.vertices, model.faces,
                                      native_source=model.step_native_source)
        return {**_summary(index, request, started), "success": True,
                "input_faces": len(model.faces), "report": report, "bytes": path.stat().st_size}
    except Exception as error:
        return _failure(index, request, f"{type(error).__name__}: {error}", started)


def _failure(index, request, error, started):
    return {**_summary(index, request, started), "success": False, "error": str(error)}


def _summary(index, request, started):
    name, morphology, density, size = request
    return {"index": index, "structure": name, "morphology": morphology,
            "density": density, "size_mm": size, "elapsed_seconds": perf_counter() - started}


def main():
    """Persist every case immediately so interrupted coverage remains inspectable."""
    CAD_BREP_MATRIX_DIRECTORY.mkdir(parents=True, exist_ok=True)
    results = []
    for index, request in enumerate(cases(), start=1):
        results.append(run_case(index, request))
        _write_report(results)
        print(json.dumps(results[-1]), flush=True)
    print(f"Completed: {sum(result['success'] for result in results)}/{len(results)} B-Rep exchanges", flush=True)


def retry_failed_cases():
    """Refresh only failed cases after strengthening a B-Rep fallback."""
    path = CAD_BREP_MATRIX_DIRECTORY / "report.json"
    results, requests = json.loads(path.read_text(encoding="ascii")), cases()
    for offset, previous in enumerate(results):
        if previous["success"]:
            continue
        results[offset] = run_case(previous["index"], requests[previous["index"] - 1])
        _write_report(results)
        print(json.dumps(results[offset]), flush=True)
    print(f"Completed: {sum(result['success'] for result in results)}/{len(results)} B-Rep exchanges", flush=True)


def _write_report(results):
    path = CAD_BREP_MATRIX_DIRECTORY / "report.json"
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="ascii")


if __name__ == "__main__":
    retry_failed_cases() if "--retry-failed" in sys.argv else main()
