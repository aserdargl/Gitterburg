"""Benchmark direct and multicore tetrahedral-volume generation."""

from __future__ import annotations

import argparse
from multiprocessing import freeze_support
from time import perf_counter

import numpy as np

from services.signed_field_volume_mesher import (
    SignedFieldVolumeInput,
    tetrahedralize_signed_field,
)


def main() -> None:
    """Run the signed-field volume benchmark."""
    arguments = _arguments()
    input_data = _gyroid_input(arguments.axis_points)
    for worker_count in arguments.workers:
        _run_case(input_data, worker_count)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--axis-points", type=int, default=80)
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 4])
    return parser.parse_args()


def _gyroid_input(axis_points: int) -> SignedFieldVolumeInput:
    axis = np.linspace(0.0, 4.0 * np.pi, axis_points, dtype=np.float32)
    x_grid, y_grid, z_grid = np.meshgrid(axis, axis, axis, indexing="ij")
    field = _gyroid_field(x_grid, y_grid, z_grid)
    upper = float(axis_points - 1)
    return SignedFieldVolumeInput(field, (0.0, 0.0, 0.0), (upper, upper, upper))


def _gyroid_field(x_grid: np.ndarray, y_grid: np.ndarray, z_grid: np.ndarray) -> np.ndarray:
    field = np.sin(x_grid) * np.cos(y_grid)
    field += np.sin(y_grid) * np.cos(z_grid)
    field += np.sin(z_grid) * np.cos(x_grid)
    return (np.abs(field) - 0.35).astype(np.float32)


def _run_case(input_data: SignedFieldVolumeInput, worker_count: int) -> None:
    started = perf_counter()
    result = tetrahedralize_signed_field(input_data, worker_count=worker_count)
    elapsed = perf_counter() - started
    if not result.is_success or result.value is None:
        print(f"workers={worker_count} failed={result.error}")
        return
    mesh = result.value
    print(
        f"workers={worker_count} seconds={elapsed:.3f} "
        f"cells={mesh.n_cells} points={mesh.n_points} volume={mesh.volume:.6f}",
    )


if __name__ == "__main__":
    freeze_support()
    main()

