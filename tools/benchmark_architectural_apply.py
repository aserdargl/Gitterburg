"""Measure identical Architecture Apply cases and order-independent geometry."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np
import pyvista as pv

from services.texture import architectural_surface
from services.texture.advanced_brick_pattern_definition import AdvancedBrickAlignment, AdvancedBrickPattern
from services.texture.advanced_brick_stl_applier import apply_bricks_to_stl_mesh


def geometry_signature(mesh):
    """Hash triangle coordinates without relying on point or cell ordering."""
    triangles = np.asarray(mesh.points)[np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]]
    order = np.lexsort((triangles[:, :, 2], triangles[:, :, 1], triangles[:, :, 0]), axis=1)
    rows = np.take_along_axis(triangles, order[:, :, None], axis=1).reshape(-1, 9)
    rows = rows[np.lexsort(tuple(rows[:, index] for index in reversed(range(9))))]
    return hashlib.sha256(np.ascontiguousarray(rows).tobytes()).hexdigest()


def run_case(kind, repetitions):
    """Time Apply and each motif stage on a fixed 40 x 30 mm surface."""
    mesh = pv.Plane(i_size=40, j_size=30, i_resolution=30, j_resolution=20).triangulate()
    pattern = AdvancedBrickPattern(2, 1.5, 0.15, 0.5, kind)
    selected = set(range(mesh.n_cells))
    measurements = []
    for _ in range(repetitions):
        stages = {}

        def timed(name, function):
            def wrapper(*args, **kwargs):
                started = perf_counter()
                result = function(*args, **kwargs)
                stages[name] = stages.get(name, 0) + perf_counter() - started
                return result
            return wrapper

        with (
            patch.object(architectural_surface, "_clip_footprint", timed("clip", architectural_surface._clip_footprint)),
            patch.object(architectural_surface, "_tile_shell", timed("shell", architectural_surface._tile_shell)),
            patch.object(architectural_surface, "_merge_surfaces", timed("merge", architectural_surface._merge_surfaces)),
        ):
            started = perf_counter()
            result = apply_bricks_to_stl_mesh(mesh, selected, pattern, AdvancedBrickAlignment())
            elapsed = perf_counter() - started
        measurements.append(dict(kind=kind, seconds=elapsed, stages=stages, points=result.n_points,
                                 faces=result.n_cells, area=result.area, open_edges=result.n_open_edges,
                                 geometry_sha256=geometry_signature(result)))
        print(json.dumps(measurements[-1]), flush=True)
    return measurements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--kinds", nargs="+", default=["roof_tiles", "stone_wall"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    measurements = [row for kind in args.kinds for row in run_case(kind, args.repetitions)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(measurements, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
