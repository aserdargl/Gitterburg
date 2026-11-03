"""Compare mesh predicates and contour buffers against their original formulas."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
from pathlib import Path
from time import perf_counter
import tracemalloc
from unittest.mock import patch

import numpy as np

import core.analysis as analysis
from core.triangle_geometry import triangle_cross_products, zero_area_triangle_mask
from services.performance_runtime import configure_runtime


def measure(function, *args):
    """Measure elapsed time and peak Python/NumPy allocations, excluding native VTK."""
    gc.collect()
    tracemalloc.start()
    started = perf_counter()
    result = function(*args)
    seconds = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, dict(seconds=seconds, python_numpy_peak_mib=peak / 2**20)


def original_predicate(vertices, faces):
    return np.all(triangle_cross_products(vertices[faces]) == 0, axis=1)


def original_buffer(field, padding):
    return np.pad(field.astype(np.float32, copy=False), padding, constant_values=1.)


def predicate_cases(repetitions):
    rng = np.random.default_rng(42)
    vertices = rng.normal(size=(300_000, 3))
    faces = rng.integers(0, len(vertices), size=(1_000_000, 3), dtype=np.int32)
    faces[::10_000, 1] = faces[::10_000, 0]
    for run in range(repetitions):
        for label, function in (("before", original_predicate), ("after", zero_area_triangle_mask)):
            result, row = measure(function, vertices, faces)
            yield dict(case="million_triangle_predicate", variant=label, run=run,
                       sha256=hashlib.sha256(result.tobytes()).hexdigest(), **row)
            del result


def contour_cases(repetitions, axis_points):
    axis = np.linspace(0, 10 * np.pi, axis_points, dtype=np.float32)
    coordinates = np.meshgrid(axis, axis, axis, indexing="ij")
    x, y, z = coordinates
    field = np.abs(np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z)
                   + np.sin(z) * np.cos(x)) - .35
    candidate = analysis._contour_buffer
    for run in range(repetitions):
        for label, buffer in (("before", original_buffer), ("after", candidate)):
            with patch.object(analysis, "_contour_buffer", buffer):
                mesh, row = measure(analysis.extract_solid_mesh, field, *coordinates)
                digest = hashlib.sha256(mesh[0].tobytes() + mesh[1].tobytes()).hexdigest()
                yield dict(case="surface_extraction", variant=label, run=run, sha256=digest, **row)
                del mesh
                with patch.object(analysis, "_flying_edges_mesh", return_value=None):
                    _, row = measure(analysis.extract_solid_mesh, field, *coordinates)
                    yield dict(case="contour_preparation", variant=label, run=run, **row)


def main():
    """Write serial before/after measurements with geometry fingerprints."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--axis-points", type=int, default=260)
    args = parser.parse_args()
    settings = configure_runtime("normal")
    rows = list(predicate_cases(args.repetitions))
    rows.extend(contour_cases(args.repetitions, args.axis_points))
    result = dict(vtk_threads=settings.vtk_threads, axis_points=args.axis_points,
                  memory_scope="Python/NumPy traced allocations; excludes native VTK/Rust", runs=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
