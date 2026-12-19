"""Mesh extraction, mesh-volume density solving and quality reporting."""

from dataclasses import replace
from math import ceil, prod
from time import perf_counter

import numpy as np
import trimesh

from core.analysis import MeshStats
from core.triangle_geometry import zero_area_triangle_mask
from services.tpms_morph_clipping import extract_morph_sheet as extract_solid_mesh
from core.surface_extraction_context import active_surface_extractor, use_surface_extractor
from services.model_entities import GeneratedModel
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.tpms_morph_field import MORPH_MODE, MorphParameters, sample_morph_grid
from services.tpms_morph_clipping import clip_morph_mesh, morph_mesh_arrays, morph_mesh_operation


MORPH_POINT_BUDGET = 20_000_000
MORPH_FIELD_BLOCK_POINT_CEILING = 250_000


def _morph_grid_counts(p, dimensions=None):
    # Python integers keep oversized requests from overflowing before the guard.
    return tuple(ceil(length / p.spacing) for length in (dimensions or p.dimensions))


def _fit_morph_spacing(p, point_budget, cancel_check=None, *, dimensions=None):
    """Keep the boundary padding while fitting the requested grid to its budget."""
    dimensions = dimensions or p.dimensions
    if prod(n + 3 for n in _morph_grid_counts(p, dimensions)) <= point_budget:
        return p
    if point_budget < 64:  # One interval and two exterior samples per axis.
        raise ValueError("Morph point budget is too small; at least 64 points are required.")
    low, high = p.spacing, max(dimensions)
    for _ in range(60):
        _raise_if_cancelled(cancel_check)
        spacing = (low + high) / 2
        if prod(ceil(length / spacing) + 3 for length in dimensions) > point_budget:
            low = spacing
        else:
            high = spacing
    return replace(p, spacing=high)


def _signed_mesh_volume(vertices, faces):
    """Integrate the oriented surface volume without mass or inertia tensors.

    This is the same divergence integral used by trimesh for volume. Chunking
    limits temporary triangle storage on large Morph meshes.
    """
    native = morph_mesh_operation("morph_signed_volume")
    if native is not None:
        return native(*morph_mesh_arrays(vertices, faces))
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
    report = {
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "non_manifold_edges": int(np.count_nonzero(edges > 2)),
        "open_edges": int(np.count_nonzero(edges == 1)),
        "degenerate_triangles": int(np.count_nonzero(zero_area_triangle_mask(mesh.vertices, mesh.faces))),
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
                   block_target_points=None, chunked_enabled=None, plates=None):
    options = dict(point_budget=point_budget, block_target_points=block_target_points, chunked_enabled=chunked_enabled)
    if plates is None:
        return _generate_morph(p, cancel_check, **options)

    started = perf_counter()
    dimensions = plates.dimensions(p.dimensions)
    _checked_morph_grid_counts(p, dimensions, point_budget)
    # Only publish the final assembly. The preliminary core solves density in
    # the original domain, including its original transition and phase axes.
    with use_surface_extractor(None):
        core = _generate_morph(p, cancel_check, **options)
    core_profile = core.profile
    _close_morph_storage(core)
    del core

    plated = _generate_morph(replace(p, thickness=core_profile["morph_thickness"],
                                     diameter=core_profile.get("morph_strut_diameter", p.diameter),
                                     match_density=False),
                             cancel_check, plates=plates, **options)
    try:
        from services.model_mesh_parts import model_mesh_bounds

        lower, upper = model_mesh_bounds(plated)
        _raise_if_cancelled(cancel_check)
        axis = plates.axis
        if ((plates.bottom and abs(lower[axis]) > 1e-5)
                or (plates.top and abs(upper[axis] - dimensions[axis]) > 1e-5)):
            raise ValueError("Morph end plates did not fuse with the core.")
    except BaseException:
        _close_morph_storage(plated)
        raise
    plated.profile.update({key: core_profile[key] for key in (
        "morph_actual_density", "morph_density_error", "morph_density_matched", "morph_iterations",
        "morph_density_seconds",
    )})
    plated.profile.update(morph_plated_volume=plated.stats.solid_volume,
                          morph_core_height_mm=p.dimensions[2], morph_total_height_mm=dimensions[2],
                          total=perf_counter() - started)
    plated.profile["morph_mesh_evaluations"] += core_profile["morph_mesh_evaluations"]
    plated.description += f" | core height {p.dimensions[2]:g} mm | core density {core_profile['morph_actual_density']:.4f}"
    return plated


def _close_morph_storage(model):
    from services.disk_mesh_chunks import DiskMeshChunks

    if isinstance(model.mesh_chunks, DiskMeshChunks):
        model.mesh_chunks.close()
    for store in (model.solid_field_store, model.raw_field_store):
        if store is not None:
            store.close()


def _checked_morph_grid_counts(p, dimensions, point_budget):
    counts = _morph_grid_counts(p, dimensions)
    points = prod(n + 3 for n in counts)
    if point_budget is not None and points > point_budget:
        raise ValueError(f"Morph grid requires {points:,} points; increase mesh spacing.")
    return counts


def _generate_morph(p, cancel_check, *, point_budget, block_target_points, chunked_enabled, plates=None):
    started = perf_counter()
    set_generation_stage("morph grid planning")
    _raise_if_cancelled(cancel_check)
    dimensions = plates.dimensions(p.dimensions) if plates else p.dimensions
    counts = _checked_morph_grid_counts(p, dimensions, point_budget)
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

        return generate_morph_streamed(p, counts, target, cancel_check, started, plates=plates)
    _raise_if_cancelled(cancel_check)
    set_generation_stage("morph field and complete gradient")
    # Sample the exact boundary planes and one exterior layer for closed caps.
    axes = [(np.arange(n + 3) - 1) * (length / n)
            for n, length in zip(counts, dimensions)]
    for axis, length in zip(axes, dimensions):
        axis[1], axis[-2] = 0., length
    xyz = np.meshgrid(*axes, indexing="ij")
    distance, eta, phi = sample_morph_grid(plates.core_axes(axes, p.dimensions) if plates else axes, p)
    boundary = np.maximum.reduce([np.maximum(-c, c - length)
                                  for c, length in zip(xyz, dimensions)])
    volume = float(np.prod(dimensions))
    field_seconds = perf_counter() - started
    mesh_evaluations = 0

    bridges = None
    bridge_voxels = 0

    def sample(thickness):
        nonlocal mesh_evaluations
        mesh_evaluations += 1
        _raise_if_cancelled(cancel_check)
        sheet = (distance - thickness / 2).astype(np.float32)
        if plates is not None:
            sheet = plates.union(sheet, xyz, p.dimensions)
        if bridges is not None:
            np.minimum(sheet, bridges, out=sheet)
        signed = np.maximum(sheet, boundary).astype(np.float32)
        # Numerical root iterations must never publish intermediate meshes.
        with use_surface_extractor(None):
            vertices, faces = extract_solid_mesh(np.where(boundary > 0, 1., sheet).astype(np.float32), *xyz)
        # Flatten only exterior cap vertices; boundary samples keep the sheet
        # values so its intersection with each specimen plane stays unshifted.
        if _signed_mesh_volume(vertices, faces) < 0:
            faces = faces[:, ::-1]
        vertices, faces = clip_morph_mesh(vertices, faces, dimensions)
        mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        signed_volume = _signed_mesh_volume(vertices, faces)
        if signed_volume < 0:
            mesh.invert()
        return mesh, signed, _signed_mesh_volume(mesh.vertices, mesh.faces) / volume

    set_generation_stage("morph mesh-volume density matching" if p.match_density else "morph extraction")
    density_started = perf_counter()
    mesh, signed, density, thickness, iterations = solve_morph_thickness(
        p, sample, lambda: 2 * float(np.quantile(distance[1:-1, 1:-1, 1:-1], p.target)),
    )
    if p.distance_blend:
        from services.morph_connectivity import join_regions
        for _ in range(3):
            initial = (distance - thickness / 2).astype(np.float32)
            if plates is not None:
                initial = plates.union(initial, xyz, p.dimensions)
            if bridges is not None:
                np.minimum(initial, bridges, out=initial)
            links, count = join_regions(initial, boundary, p.spacing, cancel_check)
            del initial
            if not count:
                break
            bridges = links if bridges is None else np.minimum(bridges, links)
            bridge_voxels += count
            previous = thickness
            mesh, signed, density, thickness, extra = solve_morph_thickness(p, sample, lambda: previous)
            iterations += extra
            if thickness >= previous:
                break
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
    profile = {"morph_bridge_voxels": bridge_voxels, "morph_removed_components": mesh.metadata.get("morph_removed_components", 0),
               "morph_thickness": thickness,
               "morph_density_error": density - p.target, "morph_actual_density": density,
               "morph_density_matched": p.match_density, "morph_iterations": iterations,
               "morph_mesh_evaluations": mesh_evaluations, "morph_field_seconds": field_seconds,
               "morph_density_seconds": density_seconds,
               "total": perf_counter() - started, "mesh_spacing_mm": p.spacing}
    return assemble_morph_model(p, axes, mesh, signed, eta, phi, profile, dimensions=dimensions)


def retain_morph_body(mesh):
    """Keep the main connected surface before density matching accepts a trial."""
    native = morph_mesh_operation("retain_morph_body")
    if native is not None:
        result = native(*morph_mesh_arrays(mesh.vertices, mesh.faces))
        if result is None:
            return mesh, 0
        (vertices, faces), removed = result
        return trimesh.Trimesh(vertices, faces, process=False), removed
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
    native = morph_mesh_operation("solve_morph_thickness")
    if native is not None:
        return native(sample, estimate_thickness, p.thickness, p.cell, p.target if p.match_density else None)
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
                         mesh_chunks=(), quality=None, surface_area=None, dimensions=None):
    """Validate and describe the accepted full-resolution surface and field view."""
    density = profile["morph_actual_density"]
    thickness = profile["morph_thickness"]
    dimensions = dimensions or p.dimensions
    volume = float(np.prod(dimensions))
    solid_volume = density * volume
    validation_started = perf_counter()
    set_generation_stage("morph mesh validation")
    if quality is None:
        quality = validate_morph_mesh(mesh, dimensions, solid_volume=solid_volume)
    if not quality["valid"] or quality.get("connected_components") != 1:
        raise ValueError(f"Morph mesh validation failed: {quality}")
    composition = (f"Fixed blend: {100 * (1 - p.blend_ratio):g}% / {100 * p.blend_ratio:g}%"
                   if p.fixed_blend else f"{p.axis}: {p.start:g}-{p.end:g} mm")
    if p.fixed_blend and p.material_3:
        remainder = 100 * (1 - p.third_ratio)
        composition = (f"Fixed blend: {remainder * (1 - p.blend_ratio):g}% / "
                       f"{remainder * p.blend_ratio:g}% / {100 * p.third_ratio:g}%")
    density_error = f" (error {density - p.target:+.5f})" if p.match_density else ""
    triangle_count = mesh_chunks.face_count if mesh_chunks else len(mesh.faces)
    description = (f"{p.material_1} -> {p.material_2} | {p.variant} | {dimensions[0]:g} x {dimensions[1]:g} x {dimensions[2]:g} mm"
                   f" | {composition} | density {density:.4f}"
                   f"{density_error} | sheet {thickness:.4f} mm (distance approximation)"
                   f" | {triangle_count:,} triangles | {quality['connected_components']} components | watertight")
    if p.material_3:
        description += f" | {p.material_3} weight {p.third_ratio:.1%}"
    if p.hybrid:
        diameter = p.diameter * thickness if p.match_density else p.diameter
        profile["morph_strut_diameter"] = diameter
        description += f" | strut diameter {diameter:.4f} mm"
    profile["morph_quality"] = quality
    profile["morph_validation_seconds"] = profile.get("morph_validation_seconds", 0.) + perf_counter() - validation_started
    profile["total"] += perf_counter() - validation_started
    return GeneratedModel(
        vertices=np.empty((0, 3), np.float64) if mesh is None else np.asarray(mesh.vertices),
        faces=np.empty((0, 3), np.int32) if mesh is None else np.asarray(mesh.faces),
        stats=MeshStats(density, 1 - density, solid_volume,
                        float(mesh.area) if surface_area is None else surface_area),
        thickness_field=thickness, visualization_field=np.broadcast_to(eta, signed.shape).astype(np.float32),
        visualization_label="Second structure ratio" if p.fixed_blend else "Transition fraction", title=MORPH_MODE, description=description,
        profile=profile, grid_min=(float(axes[0][0]), float(axes[1][0]), float(axes[2][0])),
        grid_max=(float(axes[0][-1]), float(axes[1][-1]), float(axes[2][-1])), grid_shape=signed.shape,
        solid_signed_field=signed, field_view_field=np.broadcast_to(phi, signed.shape).astype(np.float32),
        field_view_label=f"{p.material_1 if p.phase_target == 1 else p.material_2} modulation (rad)",
        mesh_chunks=mesh_chunks,
    )


def _generate_morph_surface(p, cancel_check, *, chunked, is_preview):
    """Contour the signed blend at F=0 without applying sheet thickness or caps."""
    from core.tpms_surface_mesh import extract_tpms_surface_mesh
    from services.disk_mesh_chunks import DiskMeshChunks
    from services.mesh_chunk import MeshChunk
    from services.mesh_chunk_progress import MeshChunkProgress
    from services.performance_runtime import current_generation_target_voxels
    from services.tpms_morph_field import evaluate_morph
    from services.tpms_morph_streamed import _Axis, _partitions, _view_axes
    from services.tpms_surface_stats import calculate_tpms_surface_stats

    started = perf_counter()
    counts = _morph_grid_counts(p)
    axes = tuple(_Axis(0., length / count, count + 1) for length, count in zip(p.dimensions, counts))
    extractor = active_surface_extractor()
    target = min(MORPH_FIELD_BLOCK_POINT_CEILING,
                 getattr(extractor, "target", None) or current_generation_target_voxels())
    if chunked:
        partitions = _partitions(tuple(map(len, axes)), target)
        blocks = (partition.bounds for partition in partitions)
        total = len(partitions)
    else:
        blocks = (tuple(value for count in counts for value in (0, count)),)
        total = 1
    model_bounds = tuple(value for length in p.dimensions for value in (0., length))
    chunks = DiskMeshChunks() if chunked else None
    area = 0.0
    try:
        for index, bounds in enumerate(blocks, 1):
            _raise_if_cancelled(cancel_check)
            set_generation_stage(f"morph surface block {index}/{total}")
            xyz = np.meshgrid(*(axis[start:stop + 1] for axis, start, stop in
                                zip(axes, bounds[::2], bounds[1::2])), indexing="ij", sparse=True)
            if p.distance_blend:
                distance, _, _ = sample_morph_grid([c.ravel() for c in xyz], p)
                field = distance - p.thickness / 2
            else:
                field, _, _, _ = evaluate_morph(*xyz, p, with_gradient=False)
            coordinates = np.broadcast_arrays(*xyz)
            # The grid already ends at the specimen faces, so no cap or clipping is needed.
            with use_surface_extractor(None):
                vertices, faces = extract_tpms_surface_mesh(
                    field, np.full(field.shape, -1., dtype=np.float32), *coordinates,
                )
            area += calculate_tpms_surface_stats(vertices, faces, not is_preview).surface_area
            if chunks is not None and len(faces):
                chunks.append(MeshChunk(vertices, faces))
            if chunked and extractor is not None:
                extractor.report_external(MeshChunkProgress(index, total, MeshChunk(vertices, faces), model_bounds))
        _raise_if_cancelled(cancel_check)
        if chunks is not None:
            vertices, faces = np.empty((0, 3), np.float32), np.empty((0, 3), np.int32)
        view_axes = _view_axes(axes)
        view_shape = tuple(map(len, view_axes))
        view_xyz = np.meshgrid(*(axis[:] for axis in view_axes), indexing="ij", sparse=True)
        if p.distance_blend:
            _, eta, phi = sample_morph_grid(view_axes, p)
        else:
            _, _, eta, phi = evaluate_morph(*view_xyz, p, with_gradient=False)
        profile = {"morph_thickness": 0., "morph_actual_density": 0., "mesh_spacing_mm": p.spacing,
                   "total": perf_counter() - started}
        if chunked:
            profile.update(generation_blocks=total, generation_disk_backed=True)
        return GeneratedModel(
            vertices, faces, MeshStats(0., 1., 0., area), 0.,
            np.broadcast_to(eta, view_shape).astype(np.float32),
            "Second structure ratio" if p.fixed_blend else "Transition fraction", MORPH_MODE,
            f"{p.material_1} -> {p.material_2} | {p.variant} | Zero-Thickness Surface",
            profile, (0., 0., 0.), p.dimensions, view_shape,
            field_view_field=np.broadcast_to(phi, view_shape).astype(np.float32),
            field_view_label=f"{p.material_1 if p.phase_target == 1 else p.material_2} modulation (rad)",
            mesh_chunks=chunks if chunks is not None else (),
        )
    except BaseException:
        if chunks is not None:
            chunks.close()
        raise


def generate_morph_command(command):
    from services.streamed_generation_settings import streamed_generation_requested
    from services.tpms_morphology import TPMS_SURFACE, normalized_tpms_morphology
    from services.tpms_morph_plates import MorphPlates

    set_generation_stage("morph grid planning")
    _raise_if_cancelled(command.cancel_check)
    surface = normalized_tpms_morphology(command.values) == TPMS_SURFACE
    values = command.values
    if surface:
        values = dict(values, morph_match_density=False, density=0.)
    p = MorphParameters.from_values(values)
    if surface and not p.distance_blend:
        p = replace(p, thickness=1.)
    plates = None if surface else MorphPlates.from_values(values, p.dimensions)
    dimensions = plates.dimensions(p.dimensions) if plates else p.dimensions
    requested_spacing = p.spacing
    if command.is_preview:
        p = replace(p, spacing=max(p.spacing, .75))
    if command.mesh_pts_override is not None:
        p = replace(p, spacing=max(dimensions) / max(4, command.mesh_pts_override - 1))
    # Full-size models can exceed the old full-grid ceiling because their
    # fields now stream. Explicit caller budgets and preview limits still apply.
    point_budget = command.point_budget
    if command.is_preview:
        point_budget = min(point_budget or MORPH_POINT_BUDGET, MORPH_POINT_BUDGET)
    planned_spacing = p.spacing
    if point_budget is not None:
        p = _fit_morph_spacing(p, point_budget, command.cancel_check, dimensions=dimensions)
    chunked = streamed_generation_requested(command.values)
    if surface:
        model = _generate_morph_surface(p, command.cancel_check, chunked=chunked, is_preview=command.is_preview)
    else:
        model = generate_morph(p, command.cancel_check, point_budget=point_budget, chunked_enabled=chunked, plates=plates)
    adjusted = p.spacing > planned_spacing
    model.profile.update({"morph_requested_spacing_mm": requested_spacing,
                          "morph_grid_spacing_adjusted": adjusted,
                          "resolution_point_budget": float(point_budget or 0)})
    if adjusted:
        model.description += (f" | mesh spacing {planned_spacing:g} -> {p.spacing:.6g} mm"
                              " (adjusted to fit point budget)")
    return model
