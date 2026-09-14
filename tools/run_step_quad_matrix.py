"""Exercise actual generated products through the shared production STEP path."""

import json
import sys
from time import perf_counter

from services.model_service import generate_model
from services.step_solid_kernel import export_step_solid
from services.tpms_kernel_catalog import TPMS_STRUCTURE_CODES
from tools.step_quad_matrix_constants import (
    CELL_SIZE_MM, DEFAULT_DENSITY, DEFAULT_SIZE_MM, DENSITY_CASES, MESH_SPACING_MM,
    MORPHOLOGIES, MULTICELL_STRUCTURES, OUTPUT_DIRECTORY,
)


def cases():
    """Cover every catalogued TPMS, both morphologies, density variation and repeats."""
    requests = [(name, morphology, DEFAULT_DENSITY, DEFAULT_SIZE_MM)
                for name in TPMS_STRUCTURE_CODES for morphology in MORPHOLOGIES]
    requests += [(name, "Solid", DEFAULT_DENSITY, DEFAULT_SIZE_MM * 2) for name in MULTICELL_STRUCTURES]
    requests += [(name, "Sheet", density, DEFAULT_SIZE_MM) for name in MULTICELL_STRUCTURES[:2] for density in DENSITY_CASES]
    return requests


def values(name, morphology, density, size):
    """Use the same normal generation parameters as the application's committed models."""
    return dict(length=size, width=size, height=size, mesh=MESH_SPACING_MM, boundary="Cuboid", radius=0.,
                cell=CELL_SIZE_MM, density=density, tpms=name, lattice_family="tpms",
                tpms_morphology=morphology, tpms_solid_phase="Phase A")


def run_case(index, request):
    """Record actual generated geometry or a precise generation/CAD boundary failure."""
    name, morphology, density, size = request
    started = perf_counter()
    summary = dict(index=index, structure=name, morphology=morphology, density=density, size_mm=size)
    try:
        model = generate_model("Normal", values(*request), is_preview=False)
        path = OUTPUT_DIRECTORY / f"case_{index:02d}.step"
        report = export_step_solid(path, model.vertices, model.faces, allow_open=True)
        summary.update(success=True, input_faces=len(model.faces), report=report, bytes=path.stat().st_size)
    except Exception as error:
        summary.update(success=False, error=f"{type(error).__name__}: {error}")
    summary["elapsed_seconds"] = perf_counter() - started
    return summary


def main():
    """Persist each outcome immediately so failures and interrupted runs stay visible."""
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    results = []
    for index, request in enumerate(cases(), start=1):
        result = run_case(index, request)
        results.append(result)
        (OUTPUT_DIRECTORY / "report.json").write_text(json.dumps(results, indent=2) + "\n", encoding="ascii")
        print(json.dumps(result), flush=True)
    print(f"Completed: {sum(result['success'] for result in results)}/{len(results)} successful exchanges", flush=True)


def retry_failed_cases():
    """Refresh only previously failed cases after a conversion-path correction."""
    path = OUTPUT_DIRECTORY / "report.json"
    results = json.loads(path.read_text(encoding="ascii"))
    requests = cases()
    for index, previous in enumerate(results):
        if previous["success"]:
            continue
        result = run_case(previous["index"], requests[previous["index"] - 1])
        result["previous_error"] = previous["error"]
        results[index] = result
        path.write_text(json.dumps(results, indent=2) + "\n", encoding="ascii")
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    retry_failed_cases() if "--retry-failed" in sys.argv else main()

