"""Measure production surface extraction with repeatable geometry fingerprints."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import core.analysis as analysis
from services.model_service import generate_model
from services.performance_runtime import configure_runtime


def run_case(structure: str, repetitions: int) -> list[dict]:
    """Time the real Normal path and fingerprint its exact output arrays."""
    values = dict(length=30., width=30., height=30., mesh=.2,
                  boundary="Cuboid", radius=0., cell=3., density=30.,
                  tpms=structure, lattice_family="tpms")
    original = analysis.clean_generated_mesh_with_topology
    measurements = []

    def measured_cleanup(vertices, faces):
        started = perf_counter()
        result = original(vertices, faces)
        measurements.append(perf_counter() - started)
        return result

    rows = []
    with patch.object(analysis, "clean_generated_mesh_with_topology", measured_cleanup):
        for repetition in range(repetitions):
            measurements.clear()
            started = perf_counter()
            model = generate_model("Normal", dict(values))
            elapsed = perf_counter() - started
            rows.append(dict(
                structure=structure, repetition=repetition, total_seconds=elapsed,
                mesh_seconds=model.profile["mesh_extract"],
                cleanup_seconds=sum(measurements), vertices=len(model.vertices),
                faces=len(model.faces), surface_area=model.stats.surface_area,
                vertices_sha256=hashlib.sha256(model.vertices.tobytes()).hexdigest(),
                faces_sha256=hashlib.sha256(model.faces.tobytes()).hexdigest(),
            ))
    return rows


def main() -> None:
    """Write comparable timing and geometry evidence as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=4)
    arguments = parser.parse_args()
    settings = configure_runtime("normal")
    rows = [row for structure in ("Gyroid", "Schwarz P", "Diamond")
            for row in run_case(structure, arguments.repetitions)]
    result = dict(vtk_threads=settings.vtk_threads,
                  vtk_backend=analysis.vtk.vtkSMPTools.GetBackend(), runs=rows)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
