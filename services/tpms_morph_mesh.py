"""Mesh extraction, mesh-volume density solving and quality reporting."""

from dataclasses import replace
from math import ceil, prod
from time import perf_counter

import numpy as np
import trimesh

from core.analysis import MeshStats
from services.tpms_morph_clipping import extract_morph_sheet as extract_solid_mesh
from core.surface_extraction_context import active_surface_extractor, use_surface_extractor
from services.model_entities import GeneratedModel
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.tpms_morph_field import MORPH_MODE, MorphParameters, evaluate_morph
from services.tpms_morph_clipping import clip_morph_mesh


MORPH_POINT_BUDGET = 20_000_000
MORPH_FIELD_BLOCK_POINT_CEILING = 250_000


def _morph_grid_counts(p):
    # Python integers keep oversized requests from overflowing before the guard.
    return tuple(ceil(length / p.spacing) for length in p.dimensions)


def _fit_morph_spacing(p, point_budget, cancel_check=None):
    """Keep the boundary padding while fitting the requested grid to its budget."""
    if prod(n + 3 for n in _morph_grid_counts(p)) <= point_budget:
        return p
    if point_budget < 64:  # One interval and two exterior samples per axis.
        raise ValueError("Morph point budget is too small; at least 64 points are required.")
    low, high = p.spacing, max(p.dimensions)
    for _ in range(60):
        _raise_if_cancelled(cancel_check)
        spacing = (low + high) / 2
        if prod(ceil(length / spacing) + 3 for length in p.dimensions) > point_budget:
            low = spacing
        else:
            high = spacing
    return replace(p, spacing=high)


def _signed_mesh_volume(vertices, faces):
    """Integrate the oriented surface volume without mass or inertia tensors.

    This is the same divergence integral used by trimesh for volume. Chunking
    limits temporary triangle storage on large Morph meshes.
    """
    total = 0.
    for offset in range(0, len(faces), 131_072):
        triangles = np.asarray(vertices[faces[offset:offset + 131_072]], dtype=np.float64)
        a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
        cross_x = ((b[:, 1] - a[:, 1]) * (c[:, 2] - a[:, 2])
                   - (b[:, 2] - a[:, 2]) * (c[:, 1] - a[:, 1]))
        total += float(np.sum(cross_x * (a[:, 0] + b[:, 0] + c[:, 0])))
    return total / 6.


def validate_morph_mesh(mesh, dimensions, *, solid_volume=None):
    if solid_volume is None:
        solid_volume = _signed_mesh_volume(mesh.vertices, mesh.faces)
    edges = np.bincount(mesh.edges_unique_inverse)
    areas = mesh.area_faces
    report = {
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "non_manifold_edges": int(np.count_nonzero(edges > 2)),
        "open_edges": int(np.count_nonzero(edges == 1)),
        "degenerate_triangles": int(np.count_nonzero(areas <= 1e-14)),
        "connected_components": int(len(trimesh.graph.connected_components(
            mesh.face_adjacency, nodes=np.arange(len(mesh.faces)), min_len=1))),
        "bounds_valid": bool(np.all(mesh.bounds[0] >= -1e-5)
                             and np.all(mesh.bounds[1] <= np.asarray(dimensions) + 1e-5)),
        "positive_volume": bool(solid_volume > 0),
    }
    report["valid"] = bool(report["watertight"] and report["winding_consistent"]
                           and report["positive_volume"] and report["bounds_valid"]
                           and not report["non_manifold_edges"] and not report["degenerate_triangles"])
    return report


def generate_morph(p: MorphParameters, cancel_check=None, *, point_budget=None,
                   block_target_points=None, chunked_enabled=None):
    started = perf_counter()
    set_generation_stage("morph grid planning")
    _raise_if_cancelled(cancel_check)
    counts = _morph_grid_counts(p)
    points = prod(n + 3 for n in counts)
    if point_budget is not None and points > point_budget:
        raise ValueError(f"Morph grid requires {points:,} points; increase mesh spacing.")
    from services.performance_runtime import current_generation_target_voxels

    extractor = active_surface_extractor()
    target = block_target_points or getattr(extractor, "target", None) or current_generation_target_voxels()
    # Bound working sets only when Chunked Mode is selected. An explicit block
    # target is also supported for service callers and bounded-path tests.
    target = max(64, min(int(target), MORPH_FIELD_BLOCK_POINT_CEILING))
    from services.streamed_generation_settings import streamed_generation_enabled

    if chunked_enabled is None:
        chunked_enabled = streamed_generation_enabled()
    if extractor is not None or chunked_enabled or block_target_points is not None:
        from services.tpms_morph_streamed import generate_morph_streamed

        return generate_morph_streamed(p, counts, target, cancel_check, started)
    _raise_if_cancelled(cancel_check)
    set_generation_stage("morph field and complete gradient")
    # Sample the exact boundary planes and one exterior layer for closed caps.
    axes = [(np.arange(n + 3) - 1) * (length / n)
            for n, length in zip(counts, p.dimensions)]
    for axis, length in zip(axes, p.dimensions):
        axis[1], axis[-2] = 0., length
    xyz = np.meshgrid(*axes, indexing="ij")
    # Keep axis-only trigonometric work and numerical ordering identical to
    # the bounded field path.
    coordinates = np.meshgrid(*axes, indexing="ij", sparse=True)
    field, gradient, eta, phi = evaluate_morph(*coordinates, p)
    norm = np.sqrt(sum(g * g for g in gradient))
    # First-order physical signed-distance approximation, regularized at
    # critical points. This is an approximation, not exact wall thickness.
    distance = np.abs(field) / np.maximum(norm, (2 * np.pi / p.cell) * 1e-6)
    boundary = np.maximum.reduce([np.maximum(-c, c - length)
                                  for c, length in zip(xyz, p.dimensions)])
    volume = float(np.prod(p.dimensions))
    field_seconds = perf_counter() - started
    mesh_evaluations = 0

    def sample(thickness):
        nonlocal mesh_evaluations
        mesh_evaluations += 1
        _raise_if_cancelled(cancel_check)
        sheet = (distance - thickness / 2).astype(np.float32)
        signed = np.maximum(sheet, boundary).astype(np.float32)
        # Numerical root iterations must never publish intermediate meshes.
        with use_surface_extractor(None):
            vertices, faces = extract_solid_mesh(np.where(boundary > 0, 1., sheet).astype(np.float32), *xyz)
        # Flatten only exterior cap vertices; boundary samples keep the sheet
        # values so its intersection with each specimen plane stays unshifted.
        if _signed_mesh_volume(vertices, faces) < 0:
            faces = faces[:, ::-1]
        vertices, faces = clip_morph_mesh(vertices, faces, p.dimensions)
        mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        # The shared VTK extractor winds toward negative field values.
        # Reverse the whole shell for outward orientation; do not repair topology.
        signed_volume = _signed_mesh_volume(vertices, faces)
        if signed_volume < 0:
            mesh.invert()
        return mesh, signed, _signed_mesh_volume(mesh.vertices, mesh.faces) / volume

    set_generation_stage("morph mesh-volume density matching" if p.match_density else "morph extraction")
    density_started = perf_counter()
    mesh, signed, density, thickness, iterations = solve_morph_thickness(
        p, sample, lambda: 2 * float(np.quantile(distance[1:-1, 1:-1, 1:-1], p.target)),
    )
    # Use the same retained-volume correction as the bounded generation path.
    for _ in range(5):
        raw_density = _signed_mesh_volume(mesh.vertices, mesh.faces) / volume
        mesh, removed = retain_morph_body(mesh)
        mesh.metadata["morph_removed_components"] = removed
        density = _signed_mesh_volume(mesh.vertices, mesh.faces) / volume
        if not p.match_density or abs(density - p.target) <= .001:
            break
        removed_density = raw_density - density

        def corrected_sample(value):
            trial, field, raw = sample(value)
            return trial, field, raw - removed_density

        mesh, signed, _, thickness, extra_iterations = solve_morph_thickness(
            p, corrected_sample, lambda: thickness)
        iterations += extra_iterations
    else:
        raise ValueError("Morph density matching failed after disconnected component removal.")
    if active_surface_extractor() is not None:
        # Only the accepted thickness belongs in the progressive preview.
        # Density-solver trial surfaces above deliberately remain unpublished.
        set_generation_stage("morph progressive extraction")
        _raise_if_cancelled(cancel_check)
        vertices, faces = extract_solid_mesh(signed, *xyz)
        mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        signed_volume = _signed_mesh_volume(vertices, faces)
        if signed_volume < 0:
            mesh.invert()
        mesh, removed = retain_morph_body(mesh)
        mesh.metadata["morph_removed_components"] = removed
        density = _signed_mesh_volume(mesh.vertices, mesh.faces) / volume
        if p.match_density and abs(density - p.target) > .001:
            raise ValueError(f"Morph density matching failed: target {p.target:.4f}, actual {density:.4f}.")
    density_seconds = perf_counter() - density_started
    _raise_if_cancelled(cancel_check)
    profile = {"morph_removed_components": mesh.metadata.get("morph_removed_components", 0),
               "morph_thickness": thickness,
               "morph_density_error": density - p.target, "morph_actual_density": density,
               "morph_density_matched": p.match_density, "morph_iterations": iterations,
               "morph_mesh_evaluations": mesh_evaluations, "morph_field_seconds": field_seconds,
               "morph_density_seconds": density_seconds,
               "total": perf_counter() - started, "mesh_spacing_mm": p.spacing}
    return assemble_morph_model(p, axes, mesh, signed, eta, phi, profile)


def retain_morph_body(mesh):
    """Keep the main connected surface before density matching accepts a trial."""
    labels = trimesh.graph.connected_component_labels(mesh.face_adjacency, node_count=len(mesh.faces))
    count = int(labels.max()) + 1 if len(labels) else 0
    if count <= 1:
        return mesh, 0
    volumes = np.zeros(count, dtype=np.float64)
    for start in range(0, len(mesh.faces), 131_072):
        triangles = mesh.vertices[mesh.faces[start:start + 131_072]]
        cross_x = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])[:, 0]
        values = cross_x * triangles[:, :, 0].sum(axis=1) / 6.
        volumes += np.bincount(labels[start:start + len(triangles)], weights=values, minlength=count)
    kept = trimesh.Trimesh(mesh.vertices, mesh.faces[labels == int(np.argmax(volumes))], process=False)
    kept.remove_unreferenced_vertices()
    return kept, count - 1


def solve_morph_thickness(p, sample, estimate_thickness):
    """Solve against actual mesh volume; callers supply full or bounded sampling."""
    thickness = p.thickness
    iterations = 0
    if p.match_density:
        low_density = 0.
        low, high = 0., max(p.cell, p.thickness)
        for _ in range(20):
            mesh, signed, density = sample(high)
            if density >= p.target:
                break
            high *= 2
        else:
            raise ValueError("Morph density target could not be bracketed.")
        high_density = density
        # The distance quantile supplies a cheap initial estimate. Every accepted
        # result is still verified using the actual extracted mesh volume.
        estimate = estimate_thickness()
        for iterations in range(1, 31):
            fraction = (p.target - low_density) / (high_density - low_density)
            candidate = low + float(np.clip(fraction, .05, .95)) * (high - low)
            if iterations == 1:
                thickness = float(np.clip(estimate, low + .01 * (high - low), high - .01 * (high - low)))
            else:
                thickness = candidate
            mesh, signed, density = sample(thickness)
            if abs(density - p.target) <= .001:
                break
            if density < p.target:
                low, low_density = thickness, density
            else:
                high, high_density = thickness, density
        else:
            raise ValueError(f"Morph density matching failed: target {p.target:.4f}, actual {density:.4f}.")
    else:
        mesh, signed, density = sample(thickness)
    return mesh, signed, density, thickness, iterations


def assemble_morph_model(p, axes, mesh, signed, eta, phi, profile, *,
                         mesh_chunks=(), quality=None, surface_area=None):
    """Validate and describe the accepted full-resolution surface and field view."""
    density = profile["morph_actual_density"]
    thickness = profile["morph_thickness"]
    volume = float(np.prod(p.dimensions))
    validation_started = perf_counter()
    set_generation_stage("morph mesh validation")
    if quality is None:
        quality = validate_morph_mesh(mesh, p.dimensions, solid_volume=density * volume)
    if not quality["valid"] or quality.get("connected_components", 1) != 1:
        raise ValueError(f"Morph mesh validation failed: {quality}")
    composition = (f"Fixed blend: {100 * (1 - p.blend_ratio):g}% / {100 * p.blend_ratio:g}%"
                   if p.fixed_blend else f"{p.axis}: {p.start:g}-{p.end:g} mm")
    triangle_count = mesh_chunks.face_count if mesh_chunks else len(mesh.faces)
    description = (f"{p.material_1} -> {p.material_2} | {p.variant} | {p.dimensions[0]:g} x {p.dimensions[1]:g} x {p.dimensions[2]:g} mm"
                   f" | {composition} | density {density:.4f}"
                   f" (error {density - p.target:+.5f}) | sheet {thickness:.4f} mm (distance approximation)"
                   f" | {triangle_count:,} triangles | {quality['connected_components']} components | watertight")
    profile["morph_quality"] = quality
    profile["morph_validation_seconds"] = profile.get("morph_validation_seconds", 0.) + perf_counter() - validation_started
    profile["total"] += perf_counter() - validation_started
    return GeneratedModel(
        vertices=np.empty((0, 3), np.float64) if mesh is None else np.asarray(mesh.vertices),
        faces=np.empty((0, 3), np.int32) if mesh is None else np.asarray(mesh.faces),
        stats=MeshStats(density, 1 - density, density * volume,
                        float(mesh.area) if surface_area is None else surface_area),
        thickness_field=thickness, visualization_field=np.broadcast_to(eta, signed.shape).astype(np.float32),
        visualization_label="Second TPMS contribution" if p.fixed_blend else "Transition fraction", title=MORPH_MODE, description=description,
        profile=profile, grid_min=(float(axes[0][0]), float(axes[1][0]), float(axes[2][0])),
        grid_max=(float(axes[0][-1]), float(axes[1][-1]), float(axes[2][-1])), grid_shape=signed.shape,
        solid_signed_field=signed, field_view_field=np.broadcast_to(phi, signed.shape).astype(np.float32),
        field_view_label=f"{p.material_1 if p.phase_target == 1 else p.material_2} modulation (rad)",
        mesh_chunks=mesh_chunks,
    )


def generate_morph_command(command):
    set_generation_stage("morph grid planning")
    _raise_if_cancelled(command.cancel_check)
    p = MorphParameters.from_values(command.values)
    requested_spacing = p.spacing
    if command.is_preview:
        p = replace(p, spacing=max(p.spacing, .75))
    if command.mesh_pts_override is not None:
        p = replace(p, spacing=max(p.dimensions) / max(4, command.mesh_pts_override - 1))
    # Full-size models can exceed the old full-grid ceiling because their
    # fields now stream. Explicit caller budgets and preview limits still apply.
    point_budget = command.point_budget
    if command.is_preview:
        point_budget = min(point_budget or MORPH_POINT_BUDGET, MORPH_POINT_BUDGET)
    planned_spacing = p.spacing
    if point_budget is not None:
        p = _fit_morph_spacing(p, point_budget, command.cancel_check)
    from services.streamed_generation_settings import streamed_generation_requested

    model = generate_morph(p, command.cancel_check, point_budget=point_budget,
                           chunked_enabled=streamed_generation_requested(command.values))
    adjusted = p.spacing > planned_spacing
    model.profile.update({"morph_requested_spacing_mm": requested_spacing,
                          "morph_grid_spacing_adjusted": adjusted,
                          "resolution_point_budget": float(point_budget or 0)})
    if adjusted:
        model.description += (f" | mesh spacing {planned_spacing:g} -> {p.spacing:.6g} mm"
                              " (adjusted to fit point budget)")
    return model
