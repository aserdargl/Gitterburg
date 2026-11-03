"""Host orchestration for Rust elasticity and SIMP optimization."""
from __future__ import annotations

from importlib import import_module
from typing import Callable

import numpy as np
from scipy.ndimage import label
from scipy.spatial import cKDTree

from services.result import Result
from services.topology_domain import prepare_topology_domain
from services.topology_models import DENSITY_THRESHOLD, MIN_DENSITY, TopologyOutput, TopologySettings


def load_topology_backend():
    """Load the required native solver; never substitute geometric hole generation."""
    backend = import_module("gitterburg_accel")
    if not all(hasattr(backend, name) for name in ("topology_analyze", "topology_update", "topology_hex_stiffness")):
        raise RuntimeError("The installed Rust module lacks Topology. Rebuild the native extension.")
    return backend


class TopologyOptimizer:
    """Inject the numerical backend and geometry preparation for independent testing."""

    def __init__(self, backend, prepare=prepare_topology_domain):
        self._backend = backend
        self._prepare = prepare

    def run(self, surface, settings: TopologySettings, regions, progress: Callable, cancelled: Callable) -> Result[TopologyOutput]:
        """Optimize a copied source and reanalyze its thresholded output."""
        try:
            if cancelled():
                return Result.fail("Topology operation cancelled.")
            progress(0, "Preparing solid grid...", None)
            prepared = self._prepare(surface, settings, regions, progress=progress, cancelled=cancelled)
            if not prepared.is_success:
                return Result.fail(prepared.error)
            return self._optimize(prepared.value, settings, progress, cancelled)
        except (ValueError, RuntimeError, ImportError, MemoryError) as exc:
            return Result.fail(str(exc))

    def _analyze(self, domain, stiffness, rho, settings, cancelled=None):
        return self._backend.topology_analyze(domain.dofs, stiffness, np.ascontiguousarray(rho),
                                              domain.fixed, domain.force, settings.young, cancelled)

    def _optimize(self, domain, settings, progress, cancelled):
        if cancelled():
            return Result.fail("Topology operation cancelled.")
        progress(32, "Preparing elasticity and density filter...", None)
        k = self._backend.topology_hex_stiffness(domain.spacing, settings.poisson)
        offsets, neighbors, weights = _filter_arrays(domain.centers, domain.spacing * settings.filter_radius)
        protected = domain.passive == 1
        free = domain.passive == 0
        rho = np.where(protected, 1.0, 0.0)
        rho[free] = (settings.volume_fraction * len(rho) - protected.sum()) / free.sum() if free.any() else 0
        solid_rho = (domain.passive != -1).astype(float)
        if cancelled():
            return Result.fail("Topology operation cancelled.")
        progress(36, f"Solving original solid: {len(domain.cells):,} cells...", None)
        baseline = self._analyze(domain, k, solid_rho, settings, cancelled)[2]
        history, converged = [], False
        for iteration in range(1, settings.iterations + 1):
            if cancelled():
                return Result.fail("Topology operation cancelled.")
            progress(40 + round(50 * (iteration - 1) / settings.iterations), f"Solving iteration {iteration}/{settings.iterations}...", None)
            _, energy, compliance, _ = self._analyze(domain, k, rho, settings, cancelled)
            candidate = self._backend.topology_update(rho, energy, offsets, neighbors, weights,
                                                       domain.passive, settings.volume_fraction)
            change = float(np.max(np.abs(candidate - rho)))
            history.append((iteration, float(compliance), change))
            rho = np.asarray(candidate)
            preview = None
            if iteration == 1 or iteration % 5 == 0:
                preview = _density_preview(domain, rho)
            progress(40 + round(50 * iteration / settings.iterations),
                     f"Iteration {iteration}/{settings.iterations} | change {change:.4f}", preview)
            if change < settings.change_tolerance:
                converged = True
                break
        if cancelled():
            return Result.fail("Topology operation cancelled.")
        progress(95, "Checking final solid...", None)
        selected = rho >= DENSITY_THRESHOLD
        count = int(selected.sum())
        output = TopologyOutput(_density_preview(domain, rho), None, rho.copy(), history,
                                initial_compliance=float(baseline), retained_fraction=count / len(rho),
                                mass_grams=count * domain.spacing**3 * settings.mass_density, converged=converged)
        occupancy = np.zeros(domain.grid_shape, dtype=bool)
        occupancy[tuple(domain.grid_indices[selected].T)] = True
        if not count or label(occupancy)[1] != 1:
            output.message = "Density result contains disconnected solid regions at 0.5. Increase volume or filter radius; export is disabled."
            return _completed_output(output, progress)
        # Remove void elements entirely for the final analysis, avoiding artificial support through ersatz material.
        binary = _binary_domain(domain, selected)
        try:
            displacement, _, compliance, _ = self._analyze(binary, k, np.ones(count), settings, cancelled)
        except ValueError as exc:
            if cancelled():
                return Result.fail("Topology operation cancelled.")
            output.message = f"Final solid could not be reanalyzed: {exc} Export is disabled."
            return _completed_output(output, progress)
        surface = domain.mesh.extract_cells(np.flatnonzero(selected)).extract_surface(algorithm="dataset_surface").triangulate().clean()
        if surface.n_open_edges or not surface.is_manifold:
            output.message = "The final voxel boundary is not manifold. Adjust volume, filter radius or resolution; export is disabled."
            return _completed_output(output, progress)
        output.surface = surface
        output.final_compliance = float(compliance)
        output.max_displacement = float(np.linalg.norm(np.asarray(displacement).reshape(-1, 3), axis=1).max())
        ending = "Converged" if converged else "Iteration limit reached"
        output.message = f"{ending}. Final solid reanalyzed; STL uses the voxel boundary at density 0.5."
        return _completed_output(output, progress)


def _completed_output(output, progress):
    progress(100, output.message, output.surface if output.surface is not None else output.density_mesh)
    return Result.ok(output)


def _binary_domain(domain, selected):
    from dataclasses import replace

    used, remap = np.unique(domain.cells[selected], return_inverse=True)
    old_dofs = (used[:, None] * 3 + np.arange(3)).ravel()
    fixed = np.flatnonzero(np.isin(old_dofs, domain.fixed)).astype(np.int64)
    cells = remap.reshape(-1, 8)
    dofs = (cells[:, :, None] * 3 + np.arange(3)).reshape(-1, 24).astype(np.int64)
    return replace(domain, cells=cells, dofs=dofs, fixed=fixed, force=np.ascontiguousarray(domain.force[old_dofs]))


def _filter_arrays(centers, radius):
    tree = cKDTree(centers)
    groups = tree.query_ball_point(centers, radius)
    offsets, columns, weights = [0], [], []
    for center, group in zip(centers, groups):
        values = radius - np.linalg.norm(centers[group] - center, axis=1)
        selected = values > 0
        columns.extend(np.asarray(group)[selected])
        weights.extend(values[selected])
        offsets.append(len(columns))
    return np.asarray(offsets, dtype=np.int64), np.asarray(columns, dtype=np.int64), np.asarray(weights, dtype=float)


def _density_preview(domain, rho):
    mesh = domain.mesh.copy(deep=True)
    mesh.cell_data["Density"] = rho
    return mesh.extract_cells(np.flatnonzero(rho > MIN_DENSITY)).extract_surface(algorithm="dataset_surface").triangulate()
