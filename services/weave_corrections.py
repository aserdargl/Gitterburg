"""Propose Weave control values without building another mesh or changing chunk mode."""
from dataclasses import replace
from math import ceil, floor

from core.weave_units import MIN_PITCH_MM, MIN_SIZE_MM, SIZE_DECIMALS
from constants import MESH_SPACING_MAX_MM
from .weave_solid import SolidSettingError, prepare_grid


def effective_settings(spec, factor):
    if spec.mesh_mm is None and factor != 1:
        return replace(spec, mesh_mm=spec.pitch*(min(1., factor) if spec.hollow else factor))
    return spec


def _candidates(spec, error, step):
    precision = 10**SIZE_DECIMALS
    if error.kind == "wall":
        wall = floor(precision * (error.limit or spec.wall) / 2) / precision
        if MIN_SIZE_MM <= wall < spec.wall:
            yield replace(spec, wall=wall)
        return

    refine = error.kind == "fine"
    if spec.mesh_mm is not None:
        if refine:
            spacing = min(spec.mesh_mm * .8, error.limit or spec.mesh_mm)
            spacing = floor(spacing / step) * step
            if spacing >= MIN_PITCH_MM:
                yield replace(spec, mesh_mm=spacing)
        else:
            # Keep at least two samples across the smallest nominal strand.
            limit = min(MESH_SPACING_MAX_MM, spec.axes.min()*min(1., spec.top/100))
            spacing = spec.mesh_mm
            while spacing < limit:
                spacing = min(ceil(spacing * 1.25 / step), floor(limit / step)) * step
                if spacing <= spec.mesh_mm:
                    break
                yield replace(spec, mesh_mm=spacing)
                if spacing >= limit - step:
                    break
        return

    levels = range(spec.resolution+1, 13) if refine else range(spec.resolution-1, 3, -1)
    for level in levels:
        yield replace(spec, resolution=level)
    if refine:
        return

    # Only propose dimension changes if lowering Samples alone is insufficient.
    for scale in (1.1, 1.25, 1.5, 2., 3., 4., 6., 8., 12., 16., 24., 32.):
        width = ceil(spec.width * scale * precision) / precision
        depth = ceil(spec.depth * scale * precision) / precision if spec.section in ("Ellipse", "Rectangle") else spec.depth
        wall = ceil(spec.wall * scale * precision) / precision if spec.hollow else spec.wall
        if max(width, depth) > 10000 or wall > 4999:
            break
        yield replace(spec, width=width, depth=depth, wall=wall, resolution=4)


def propose_settings(paths, spec, error, factor, step, **grid_options):
    original = effective_settings(spec, factor)
    for candidate in _candidates(spec, error, step):
        effective = effective_settings(candidate, factor)
        if error.kind == "fine" and effective.pitch >= original.pitch:
            continue
        if error.kind == "triangles" and effective.pitch <= original.pitch:
            continue
        try:
            prepare_grid(paths, effective, **grid_options)
        except SolidSettingError:
            continue
        except ValueError:
            return None
        return candidate
    return None
