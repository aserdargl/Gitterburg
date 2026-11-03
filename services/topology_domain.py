"""Voxelize arbitrary closed surfaces and resolve explicit spatial constraints."""
from __future__ import annotations

import numpy as np
import pyvista as pv
from scipy.ndimage import label

from services.result import Result
from services.topology_models import COORDINATE_SELECTION, REGION_KINDS, TopologyDomain, TopologyRegion, TopologySettings
from services.topology_selection import selected_grid_mask, selection_geometry
from services.topology_mesh_plan import plan_topology_mesh, validate_mesh_settings

HEX_CORNERS = np.array(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                        (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), dtype=np.int64)
CANCELLED_MESSAGE = "Topology operation cancelled."


def validate_settings(settings: TopologySettings) -> str | None:
    """Return a user-facing error for unsupported material or solver inputs."""
    values = (settings.young, settings.poisson, settings.mass_density, settings.volume_fraction,
              settings.filter_radius, settings.change_tolerance)
    if not np.all(np.isfinite(values)):
        return "All material and optimization settings must be finite."
    if settings.young <= 0 or settings.mass_density <= 0 or not -0.99 < settings.poisson < 0.49:
        return "Use positive modulus/density and a Poisson ratio between -0.99 and 0.49."
    if not 0.02 <= settings.volume_fraction <= 0.95:
        return "Retained volume must be between 2% and 95%."
    mesh_error = validate_mesh_settings(settings)
    if mesh_error:
        return mesh_error
    if not 1 <= settings.iterations <= 300 or int(settings.iterations) != settings.iterations:
        return "Iterations must be an integer between 1 and 300."
    if not 1.01 <= settings.filter_radius <= 4 or not 0 < settings.change_tolerance < 1:
        return "Filter radius must be 1.01 to 4 cells, with a positive convergence tolerance below 1."
    return None


def prepare_topology_domain(surface, settings: TopologySettings, regions: tuple[TopologyRegion, ...], *, progress=None, cancelled=None) -> Result[TopologyDomain]:
    """Build a bounded, compact voxel mesh without changing source geometry."""
    error = validate_settings(settings)
    if error:
        return Result.fail(error)
    try:
        return _prepare(surface, settings, regions, progress, cancelled)
    except (ValueError, RuntimeError, TypeError) as exc:
        return Result.fail(str(exc))


def _report(progress, cancelled, percent, text):
    if cancelled is not None and cancelled():
        return False
    if progress is not None:
        progress(percent, text, None)
    return cancelled is None or not cancelled()


def prepare_topology_mesh(surface, settings, *, progress=None, cancelled=None):
    """Build the actual optimization mesh without requiring loads or supports."""
    return prepare_topology_domain(surface, settings, None, progress=progress, cancelled=cancelled)


def _prepare(surface, settings, regions, progress, cancelled):
    if not _report(progress, cancelled, 2, "Checking source solid..."):
        return Result.fail(CANCELLED_MESSAGE)
    if surface is None:
        return Result.fail("Import a closed solid or use the current model first.")
    source_surface = surface.extract_surface(algorithm="dataset_surface").triangulate()
    surface = source_surface.clean()
    if not surface.n_cells or not np.all(np.isfinite(surface.points)):
        return Result.fail("The source surface is empty or contains invalid coordinates.")
    if surface.n_open_edges or not surface.is_manifold or abs(surface.volume) <= 1e-12:
        return Result.fail("Topology requires a closed, manifold solid surface.")
    bounds = np.asarray(surface.bounds).reshape(3, 2)
    planned = plan_topology_mesh(surface.bounds, settings)
    if not planned.is_success:
        return Result.fail(planned.error)
    plan = planned.value
    spacing, shape = plan.spacing, plan.shape
    grid_text = " x ".join(str(value) for value in shape)
    adjustment = f"; resolution auto-adjusted {settings.resolution} -> {plan.resolution}" if plan.adjusted else ""
    if not _report(progress, cancelled, 6, f"Sampling solid grid: {grid_text}{adjustment}..."):
        return Result.fail(CANCELLED_MESSAGE)
    indices = np.indices(shape).reshape(3, -1).T
    centers = bounds[:, 0] + (indices + 0.5) * spacing
    inside = pv.PolyData(centers).select_interior_points(surface, method="cell_locator", locator_tolerance=1e-8, check_surface=True)
    selected = np.asarray(inside["selected_points"], dtype=bool)
    indices, centers = indices[selected], centers[selected]
    if not _report(progress, cancelled, 14, f"Building elastic mesh: {len(indices):,} solid cells..."):
        return Result.fail(CANCELLED_MESSAGE)
    if len(indices) < 8:
        return Result.fail("Too few solid cells. Increase the resolution.")
    occupied = np.zeros(shape, dtype=bool)
    occupied[tuple(indices.T)] = True
    if label(occupied)[1] != 1:
        return Result.fail("The sampled design contains disconnected solids. Import one connected part or increase resolution.")
    corners = indices[:, None, :] + HEX_CORNERS
    unique, inverse = np.unique(corners.reshape(-1, 3), axis=0, return_inverse=True)
    points = bounds[:, 0] + unique * spacing
    cells = inverse.reshape(-1, 8).astype(np.int64)
    connectivity = np.column_stack((np.full(len(cells), 8), cells)).ravel()
    mesh = pv.UnstructuredGrid(connectivity, np.full(len(cells), pv.CellType.HEXAHEDRON, dtype=np.uint8), points)
    dofs = (cells[:, :, None] * 3 + np.arange(3)).reshape(-1, 24)
    if regions is None:
        if not _report(progress, cancelled, 100, f"Mesh ready: {len(cells):,} cells, {len(points):,} nodes; element size {spacing:.6g} mm."):
            return Result.fail(CANCELLED_MESSAGE)
        return Result.ok(TopologyDomain(mesh, cells, points, dofs, np.empty(0, dtype=np.int64),
            np.zeros(len(points) * 3), np.zeros(len(cells), dtype=np.int64), centers, spacing, indices, shape))
    boundary = mesh.extract_surface(algorithm="dataset_surface").point_data["vtkOriginalPointIds"]
    if not _report(progress, cancelled, 22, f"Assigning {len(regions)} load/design regions..."):
        return Result.fail(CANCELLED_MESSAGE)
    result = _resolve_regions(regions, bounds, points, cells, centers, boundary, settings.volume_fraction, spacing, source_surface, progress, cancelled)
    if not result.is_success:
        return result
    fixed, force, passive = result.value
    available = occupied.copy()
    available[tuple(indices[passive == -1].T)] = False
    if label(available)[1] != 1:
        return Result.fail("Excluded regions split the design into disconnected solids.")
    if not _report(progress, cancelled, 30, f"Solid grid ready: {len(cells):,} cells, {len(points):,} nodes."):
        return Result.fail(CANCELLED_MESSAGE)
    return Result.ok(TopologyDomain(mesh, cells, points, dofs, fixed, force, passive,
                                    centers, spacing, indices, shape))


def _box_selection(coordinates, limits, tolerance=1e-9):
    return np.all((coordinates >= limits[:, 0] - tolerance) & (coordinates <= limits[:, 1] + tolerance), axis=1)


def _resolve_regions(regions, bounds, points, cells, centers, boundary, fraction, spacing, source, progress=None, cancelled=None):
    fixed_nodes = np.zeros(len(points), dtype=bool)
    force = np.zeros((len(points), 3))
    passive = np.zeros(len(cells), dtype=np.int64)
    exterior = np.zeros(len(points), dtype=bool)
    exterior[boundary] = True
    protected_nodes = np.zeros(len(points), dtype=bool)
    lengths = bounds[:, 1] - bounds[:, 0]
    for index, region in enumerate(regions):
        if not _report(progress, cancelled, 22 + round(6 * index / max(1, len(regions))), f"Assigning region {index + 1}/{len(regions)}: {region.kind} ({region.selection})..."):
            return Result.fail(CANCELLED_MESSAGE)
        ratios = np.asarray(region.bounds, dtype=float)
        if region.kind not in REGION_KINDS or ratios.shape != (6,) or not np.all(np.isfinite(ratios)):
            return Result.fail("Invalid region definition.")
        ratios = ratios.reshape(3, 2)
        if np.any(ratios < 0) or np.any(ratios > 1) or np.any(ratios[:, 0] > ratios[:, 1]):
            return Result.fail("Region limits must be ordered and within 0 to 100% of the source bounds.")
        limits = bounds[:, :1] + ratios * lengths[:, None]
        if region.selection == COORDINATE_SELECTION:
            nodes = _box_selection(points, limits, tolerance=spacing * 0.5 + 1e-9) & exterior
            elements = _box_selection(centers, limits)
        else:
            geometry = selection_geometry(source, region)
            if not geometry.is_success:
                return Result.fail(geometry.error)
            nodes = np.zeros(len(points), dtype=bool)
            nodes[exterior] = selected_grid_mask(points[exterior], geometry.value, region.selection, spacing)
            elements = selected_grid_mask(centers, geometry.value, region.selection, spacing)
        if region.kind in ("Fixed", "Force"):
            if not nodes.any():
                return Result.fail(f"{region.kind} region selects no boundary nodes. Widen the region or increase resolution.")
            protected_nodes |= nodes
            if region.kind == "Fixed":
                fixed_nodes |= nodes
            else:
                vector = np.asarray(region.force, dtype=float)
                if vector.shape != (3,) or not np.all(np.isfinite(vector)) or not np.any(vector):
                    return Result.fail("Each force region needs a finite, nonzero total force.")
                force[nodes] += vector / nodes.sum()
        else:
            if not elements.any():
                return Result.fail(f"{region.kind} region selects no cells. Widen the region.")
            value = 1 if region.kind == "Preserve" else -1
            if np.any(passive[elements] == -value):
                return Result.fail("Preserve and Exclude regions overlap.")
            passive[elements] = value
    adjacent = np.any(protected_nodes[cells], axis=1)
    if np.any(passive[adjacent] == -1):
        return Result.fail("Excluded regions overlap a support or load attachment.")
    passive[adjacent] = 1
    if np.any(np.linalg.norm(force[fixed_nodes], axis=1) > 0):
        return Result.fail("Force and fixed regions overlap. Separate the boundary selections.")
    if not np.any(force):
        return Result.fail("Add at least one nonzero force region.")
    support_points = points[fixed_nodes]
    if len(support_points) < 3 or np.linalg.matrix_rank(support_points - support_points.mean(axis=0)) < 2:
        return Result.fail("Fixed regions must constrain at least three noncollinear boundary nodes.")
    minimum = np.sum(passive == 1) + 0.001 * np.sum(passive == 0)
    if fraction * len(cells) <= minimum or fraction * len(cells) > np.sum(passive != -1):
        lower = minimum / len(cells)
        upper = np.sum(passive != -1) / len(cells)
        return Result.fail(f"The retained volume {fraction:.1%} conflicts with protected/excluded cells (required: more than {lower:.1%}, at most {upper:.1%}). Increase volume or shrink regions.")
    fixed = (np.flatnonzero(fixed_nodes)[:, None] * 3 + np.arange(3)).ravel().astype(np.int64)
    return Result.ok((fixed, force.ravel(), passive))
