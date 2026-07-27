"""Measure Rust and Python generation paths against real mesh semantics."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from statistics import median
from time import perf_counter

import numpy as np

from browser.api.mesh_topology import analyze_mesh_topology
from browser.tools.rust_performance_constants import (
    GEOMETRY_DECIMALS,
    METRIC_ABSOLUTE_TOLERANCE,
    METRIC_RELATIVE_TOLERANCE,
    PYTHON_BACKEND,
    RUST_BACKEND,
)
from browser.tools.rust_performance_scenarios import PerformanceScenario
from core.acceleration_settings import (
    current_acceleration_settings,
    set_rust_acceleration_enabled,
)
from core.grid import trim_grid_caches
from services.result import Result


@dataclass(frozen=True)
class MeshSignature:
    """Order-independent semantic signature of one generated triangle mesh."""

    vertex_count: int
    face_count: int
    bounds: tuple[float, ...]
    metrics: tuple[float, ...]
    topology: tuple[bool, bool, bool, int]
    geometry_digest: str


@dataclass(frozen=True)
class BackendMeasurement:
    """Median cold-generation latency and resulting mesh signature."""

    backend: str
    median_ms: float
    signature: MeshSignature


@dataclass(frozen=True)
class ScenarioComparison:
    """Python and optional Rust measurements for one scenario."""

    scenario: str
    python: BackendMeasurement
    rust: BackendMeasurement | None
    equivalent: bool | None

    @property
    def speedup(self) -> float | None:
        """Return Python latency divided by Rust latency."""
        if self.rust is None or self.rust.median_ms <= 0.0:
            return None
        return self.python.median_ms / self.rust.median_ms


def run_performance_matrix(
    scenarios: tuple[PerformanceScenario, ...],
    iterations: int,
) -> Result[tuple[ScenarioComparison, ...]]:
    """Measure every scenario with the Python fallback and installed Rust core."""
    previous = current_acceleration_settings().rust_enabled
    try:
        return _run_all(scenarios, max(1, iterations))
    finally:
        set_rust_acceleration_enabled(previous)


def _run_all(
    scenarios: tuple[PerformanceScenario, ...],
    iterations: int,
) -> Result[tuple[ScenarioComparison, ...]]:
    comparisons: list[ScenarioComparison] = []
    for scenario in scenarios:
        comparison = _compare_scenario(scenario, iterations)
        if not comparison.is_success or comparison.value is None:
            return Result.fail(comparison.error or f"{scenario.name} failed.")
        comparisons.append(comparison.value)
    return Result.ok(tuple(comparisons))


def _compare_scenario(
    scenario: PerformanceScenario,
    iterations: int,
) -> Result[ScenarioComparison]:
    python = _measure_backend(scenario, PYTHON_BACKEND, False, iterations)
    if not python.is_success or python.value is None:
        return Result.fail(python.error or f"{scenario.name} Python path failed.")
    rust = _measure_rust(scenario, iterations)
    if not rust.is_success:
        return Result.fail(rust.error or f"{scenario.name} Rust path failed.")
    equivalent = None if rust.value is None else _equivalent(python.value.signature, rust.value.signature)
    return Result.ok(ScenarioComparison(scenario.name, python.value, rust.value, equivalent))


def _measure_rust(
    scenario: PerformanceScenario,
    iterations: int,
) -> Result[BackendMeasurement | None]:
    set_rust_acceleration_enabled(True)
    if not current_acceleration_settings().rust_enabled:
        return Result.ok(None)
    return _measure_backend(scenario, RUST_BACKEND, True, iterations)


def _measure_backend(
    scenario: PerformanceScenario, backend: str, enabled: bool, iterations: int,
) -> Result[BackendMeasurement]:
    set_rust_acceleration_enabled(enabled)
    samples: list[float] = []
    signature: MeshSignature | None = None
    for _ in range(iterations):
        measured = _measure_once(scenario)
        if not measured.is_success or measured.value is None:
            return Result.fail(measured.error or f"{scenario.name} failed.")
        elapsed_ms, signature = measured.value
        samples.append(elapsed_ms)
    return Result.ok(BackendMeasurement(backend, median(samples), signature))


def _measure_once(
    scenario: PerformanceScenario,
) -> Result[tuple[float, MeshSignature]]:
    trim_grid_caches(0)
    started = perf_counter()
    generated = scenario.generate()
    elapsed_ms = (perf_counter() - started) * 1_000.0
    if not generated.is_success or generated.value is None:
        return Result.fail(generated.error or f"{scenario.name} failed.")
    return Result.ok((elapsed_ms, mesh_signature(generated.value)))


def mesh_signature(model: object) -> MeshSignature:
    """Build a semantic signature from a generated model or browser mesh."""
    vertices, faces = _mesh_arrays(model)
    topology = analyze_mesh_topology(vertices, faces)
    return MeshSignature(
        len(vertices), len(faces), _bounds(vertices),
        _metrics(model) + _geometric_metrics(vertices, faces),
        (topology.is_solid, topology.is_watertight, topology.is_manifold, topology.body_count),
        _geometry_digest(vertices, faces),
    )


def _mesh_arrays(model: object) -> tuple[np.ndarray, np.ndarray]:
    vertices = np.asarray(getattr(model, "vertices"), dtype=np.float32).reshape(-1, 3)
    face_values = getattr(model, "indices", getattr(model, "faces", None))
    faces = np.asarray(face_values, dtype=np.int32).reshape(-1, 3)
    return vertices, faces


def _bounds(vertices: np.ndarray) -> tuple[float, ...]:
    if not len(vertices):
        return ()
    values = np.concatenate((vertices.min(axis=0), vertices.max(axis=0)))
    return tuple(float(value) for value in values)


def _metrics(model: object) -> tuple[float, ...]:
    if hasattr(model, "metrics"):
        values = getattr(model, "metrics")
        return tuple(float(values[key]) for key in _metric_keys())
    stats = getattr(model, "stats")
    return tuple(float(getattr(stats, key)) for key in _stat_keys())


def _metric_keys() -> tuple[str, ...]:
    return ("relativeDensity", "porosity", "solidVolume", "surfaceArea")


def _stat_keys() -> tuple[str, ...]:
    return ("relative_density", "porosity", "solid_volume", "surface_area")


def _geometric_metrics(vertices: np.ndarray, faces: np.ndarray) -> tuple[float, ...]:
    if not len(faces):
        return (0.0,) * 7
    triangles = vertices[faces].astype(np.float64, copy=False)
    cross = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    centroids = triangles.mean(axis=1)
    area = float(np.linalg.norm(cross, axis=1).sum() * 0.5)
    return (area, *centroids.mean(axis=0), *centroids.std(axis=0))


def _geometry_digest(vertices: np.ndarray, faces: np.ndarray) -> str:
    if not len(faces):
        return hashlib.sha256(b"").hexdigest()
    centroids = np.round(vertices[faces].mean(axis=1), GEOMETRY_DECIMALS)
    order = np.lexsort((centroids[:, 2], centroids[:, 1], centroids[:, 0]))
    return hashlib.sha256(centroids[order].tobytes()).hexdigest()


def _equivalent(left: MeshSignature, right: MeshSignature) -> bool:
    exact = (
        left.vertex_count == right.vertex_count
        and left.face_count == right.face_count
        and left.topology == right.topology
    )
    return exact and _close(left.bounds, right.bounds) and _close(left.metrics, right.metrics)


def _close(left: tuple[float, ...], right: tuple[float, ...]) -> bool:
    return bool(np.allclose(
        left, right, rtol=METRIC_RELATIVE_TOLERANCE,
        atol=METRIC_ABSOLUTE_TOLERANCE,
    ))
