"""Arrange ordered SLA specimens on one printer bed without changing scale or orientation."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from math import isfinite
from pathlib import Path

import numpy as np

from services.mesh_chunk import MeshChunk
from services.plate_frame_number import FrameNumber, numbered_frame
from services.plate_mesh_preview import PlatePreviewMesh, build_plate_preview
from services.task_cancellation import raise_if_task_cancelled


@dataclass(frozen=True)
class SlaBed:
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    height: float
    excluded = ()

    @property
    def outline(self):
        return ((self.xmin, self.ymin), (self.xmax, self.ymin),
                (self.xmax, self.ymax), (self.xmin, self.ymax))


@dataclass(frozen=True, eq=False)
class SlaSpecimen:
    name: str
    lower: tuple[float, float, float]
    size: tuple[float, float, float]
    source: object
    is_model: bool
    preview: PlatePreviewMesh | None = None
    support_preview: PlatePreviewMesh | None = None

    def parts(self):
        if self.is_model:
            from services.model_mesh_parts import iter_model_mesh_parts

            yield from iter_model_mesh_parts(self.source)
        else:
            yield self.source

    def material_specimen(self):
        """Return the unshifted material and its bounds for contact picking."""
        if not self.is_model:
            return self
        from services.conical_supports import editable_supports, support_source

        placement = editable_supports(self.source)
        if placement is None:
            return self
        return replace(
            self, source=support_source(self.source), lower=tuple(placement.low),
            size=tuple(placement.high - placement.low),
        )


@dataclass(frozen=True)
class FrameFootprint:
    outer: tuple
    interior: tuple
    base_offset: tuple[float, float]
    base_size: tuple[float, float]
    number_faces: tuple


@dataclass(frozen=True)
class SlaPlacement:
    group: int | None
    specimen: SlaSpecimen
    x: float
    y: float
    frame_footprint: FrameFootprint | None = None


@dataclass(frozen=True)
class SlaFrameSize:
    width: float = 30.0
    depth: float = 30.0
    wall: float = 0.8
    height: float = 0.6
    auto_fit: bool = False
    number: FrameNumber | None = None


def sla_bed(shape: str, height: str) -> SlaBed:
    """Read the actual rectangular build area and origin from a printer profile."""
    try:
        corners = [tuple(float(axis) for axis in point.split("x")) for point in shape.split(",")]
        xs, ys = zip(*corners)
        xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
        if len(corners) != 4 or set(corners) != {(x, y) for x in (xmin, xmax) for y in (ymin, ymax)}:
            raise ValueError
        max_height = float(height)
        if not all(map(isfinite, (xmin, xmax, ymin, ymax, max_height))) or min(xmax - xmin, ymax - ymin, max_height) <= 0:
            raise ValueError
    except ValueError as error:
        raise ValueError("Plate groups require a rectangular bed and a print height in the SLA profile.") from error
    return SlaBed(xmin, ymin, xmax, ymax, max_height)


def capture_specimen(name, model, mesh, cancel_check=None) -> SlaSpecimen:
    """Capture mesh data and measure actual triangle geometry for placement."""
    if model is not None:
        from copy import copy

        source = copy(model)
    else:
        if not mesh.is_all_triangles:
            mesh = mesh.triangulate()
        points = np.array(mesh.points, copy=True)
        faces = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:].astype(np.int32)
        source = MeshChunk(points, faces)
    specimen = SlaSpecimen(name, (0, 0, 0), (0, 0, 0), source, model is not None)
    lower, upper = np.full(3, np.inf), np.full(3, -np.inf)
    for part in specimen.parts():
        raise_if_task_cancelled(cancel_check)
        if len(part.faces):
            lower = np.minimum(lower, part.vertices.min(axis=0))
            upper = np.maximum(upper, part.vertices.max(axis=0))
    size = upper - lower
    if not np.isfinite(size).all() or not (size > 0).all():
        raise ValueError(f"{name} has no printable volume.")
    specimen = SlaSpecimen(name, tuple(lower), tuple(size), source, model is not None)
    return replace(specimen, preview=build_plate_preview(specimen, cancel_check))


def support_sla_specimen(specimen: SlaSpecimen, settings, cancel_check=None, *, contact_points=()) -> SlaSpecimen:
    """Build printable supports into one specimen while retaining its source geometry."""
    from core.analysis import MeshStats
    from services.conical_supports import add_conical_supports, editable_supports, support_source
    from services.model_entities import GeneratedModel

    model = specimen.source
    if not specimen.is_model:
        model = GeneratedModel(
            vertices=model.vertices, faces=model.faces, stats=MeshStats(0., 0., 0., 0.),
            thickness_field=0., visualization_field=None, visualization_label="",
            title=specimen.name, description="", profile={}, grid_min=specimen.lower,
            grid_max=tuple(np.add(specimen.lower, specimen.size)), grid_shape=(0, 0, 0),
        )
    supported = add_conical_supports(
        support_source(model), settings, cancel_check, contact_points=contact_points,
    )
    if not supported.profile["support_count"]:
        raise ValueError(f"No support contact points were found for {specimen.name}.")
    placement = editable_supports(supported)
    lower = tuple(np.minimum(placement.low + placement.shift, placement.mesh.vertices.min(axis=0)))
    upper = np.maximum(placement.high + placement.shift, placement.mesh.vertices.max(axis=0))
    size = tuple(upper - lower)
    preview = specimen.preview
    if preview is not None:
        # Original material and the supports share the final specimen origin.
        previous = editable_supports(model)
        if previous is not None:
            original = replace(specimen, source=support_source(model), lower=tuple(placement.low),
                               size=tuple(placement.high - placement.low))
            preview = build_plate_preview(original, cancel_check)
            original_lower = placement.low
        else:
            original_lower = specimen.lower
        preview = preview.translated(original_lower + placement.shift - lower)
    support_part = replace(specimen, source=placement.mesh, is_model=False, lower=lower, size=size)
    return replace(specimen, source=supported, is_model=True, lower=lower, size=size, preview=preview,
                   support_preview=build_plate_preview(support_part, cancel_check))


def arrange_sla_plate(
    bed: SlaBed, groups: Iterable[Iterable[SlaSpecimen]], specimen_gap: float, group_gap: float,
) -> tuple[SlaPlacement, ...]:
    """Fill shelves in group order, keeping specimens in order when a group wraps."""
    row_gap = max(group_gap, specimen_gap)
    left, right = bed.xmin + specimen_gap, bed.xmax - specimen_gap
    x, y, top = left, bed.ymin + specimen_gap, bed.ymax - specimen_gap
    row_depth = 0.0
    previous_group = None
    placements = []
    for index, group in enumerate(groups):
        for specimen in group:
            width, depth, height = specimen.size
            if width > right - left or depth > top - (bed.ymin + specimen_gap) or height > bed.height:
                raise ValueError(f"{specimen.name} is too large for the selected printer's build volume.")
            space = specimen_gap if previous_group == index else group_gap
            start = x + space if row_depth else left
            if start + width > right:
                y += row_depth + row_gap
                start, row_depth = left, 0.0
            if y + depth > top:
                raise ValueError(f"{specimen.name} does not fit on this plate in the current group order and spacing.")
            placements.append(SlaPlacement(index, specimen, start, y))
            x = start + width
            row_depth = max(row_depth, depth)
            previous_group = index
    return tuple(placements)


def arrange_framed_sla_plate(bed, groups, specimen_gap, group_gap, *, allow_unpacked_fixed_frames=False):
    """Pack frames as footprints, optionally letting the caller retry fixed-frame contents."""
    from services.doe_slicer_plate import rectangular_frame_mesh

    footprints, contents = [], []
    for index, (name, specimens, size) in enumerate(groups):
        group_footprints = []
        if specimens and size is not None:
            width, depth, wall, height = size.width, size.depth, size.wall, size.height
            if size.auto_fit:
                width = bed.xmax - bed.xmin - 2 * specimen_gap
                depth = bed.ymax - bed.ymin - 2 * specimen_gap
            if not all(isfinite(value) and value > 0 for value in (width, depth, wall, height)):
                raise ValueError(f"{name}: enter positive frame dimensions.")
            may_defer = allow_unpacked_fixed_frames and not size.auto_fit and all(
                x <= width - 2 * wall and y <= depth - 2 * wall and z <= bed.height
                for x, y, z in (specimen.size for specimen in specimens)
            )
            clearance = wall + specimen_gap
            if min(width, depth) <= 2 * (wall if may_defer else clearance):
                raise ValueError(f"{name}: increase the frame width or depth to leave room for specimens.")
            interior = SlaBed(wall, wall, width - wall, depth - wall, bed.height)
            try:
                local = arrange_sla_plate(interior, [specimens], specimen_gap, specimen_gap)
            except ValueError as error:
                if not may_defer:
                    raise ValueError(f"{name}: specimens do not fit inside the frame. {error}") from error
                local = ()
            if size.auto_fit:
                width = max(part.x + part.specimen.size[0] for part in local) + clearance
                depth = max(part.y + part.specimen.size[1] for part in local) + clearance
            if size.number is not None:
                vertices = ((0, 0), (width, 0), (width, depth), (0, depth))
                frame, _ = drawn_frame(name, index, vertices, wall, height, size.number)
            else:
                points, faces = rectangular_frame_mesh(width, depth, wall, height)
                mesh = MeshChunk(np.asarray(points), np.asarray(faces, dtype=np.int32))
                specimen = SlaSpecimen(f"{name} Frame", (0, 0, 0), (width, depth, height), mesh, False)
                frame = SlaPlacement(index, replace(specimen, preview=build_plate_preview(specimen)), 0, 0)
            group_footprints.append(frame.specimen)
            contents.append((index, local, frame))
        else:
            for specimen in specimens:
                group_footprints.append(specimen)
                contents.append((index, (), None))
        footprints.append(group_footprints)

    parts, frames = [], []
    for footprint, (group, local, frame) in zip(
        arrange_sla_plate(bed, footprints, specimen_gap, group_gap), contents,
    ):
        if frame is not None:
            frames.append(replace(frame, x=footprint.x, y=footprint.y))
            parts.extend(SlaPlacement(group, part.specimen, footprint.x + part.x - frame.x,
                                      footprint.y + part.y - frame.y)
                         for part in local)
        else:
            parts.append(replace(footprint, group=group))
    return tuple(parts), tuple(frames)


def plate_area_section(vertices):
    """Validate a simple outline before using the polygon kernel."""
    from manifold3d import CrossSection, FillRule

    points = np.asarray(vertices, dtype=float)
    if len(points) < 3 or not np.isfinite(points).all() or len(set(vertices)) != len(points):
        raise ValueError("Draw at least three different corners.")
    ends = np.roll(points, -1, axis=0)
    edges = ends - points
    for index, (start, end, edge) in enumerate(zip(points, ends, edges)):
        stop = len(points) - (index == 0)
        others, other_ends, other_edges = points[index + 2:stop], ends[index + 2:stop], edges[index + 2:stop]
        first = _cross_xy(edge, others - start)
        second = _cross_xy(edge, other_ends - start)
        third = _cross_xy(other_edges, start - others)
        fourth = _cross_xy(other_edges, end - others)
        overlap = (np.maximum(np.minimum(start, end), np.minimum(others, other_ends))
                   <= np.minimum(np.maximum(start, end), np.maximum(others, other_ends)) + 1e-8).all(axis=1)
        if np.any(overlap & (first * second <= 1e-12) & (third * fourth <= 1e-12)):
            raise ValueError("The outline crosses or touches itself. Redraw the corners in order.")
    section = CrossSection([points], FillRule.EvenOdd)
    # The kernel cleans collinear corners but must preserve the full outline area.
    area = abs(_cross_xy(points - points[0], ends - points[0]).sum()) / 2
    if section.num_contour() != 1 or not np.isclose(section.area(), area) or area < 1e-6:
        raise ValueError("Draw a closed outline with a printable area.")
    return section


def _cross_xy(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


@lru_cache(maxsize=32)
def drawn_frame(name, group, vertices, wall, height, number=None, bed_outline=(), excluded=()):
    """Extrude an inward-offset frame at its original plate coordinates."""
    from manifold3d import CrossSection, FillRule, JoinType

    section = plate_area_section(vertices)
    interior = section.offset(-wall, JoinType.Miter)
    if interior.is_empty():
        raise ValueError(f"{name}: reduce the wall thickness or draw a larger outline.")
    outer = section
    footprint = None
    mesh_height = height
    if number is not None:
        printable = None
        if bed_outline:
            printable = CrossSection([bed_outline], FillRule.EvenOdd)
            for hole in excluded:
                printable -= CrossSection([hole], FillRule.EvenOdd)
        try:
            solid, outer, digits = numbered_frame(section, interior, vertices, wall, height, number, printable)
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
        x0, y0, x1, y1 = section.bounds()
        xmin, ymin, xmax, ymax = outer.bounds()
        footprint = FrameFootprint(
            _section_polygons(outer.translate((-xmin, -ymin))),
            _section_polygons(interior.translate((-xmin, -ymin))),
            (x0 - xmin, y0 - ymin), (x1 - x0, y1 - y0),
            _section_polygons(digits.translate((-xmin, -ymin))),
        )
        solid = solid.translate((-xmin, -ymin, 0))
        mesh_height += number.relief
    else:
        xmin, ymin, xmax, ymax = section.bounds()
        solid = (section - interior).translate((-xmin, -ymin)).extrude(height)
    mesh = solid.to_mesh()
    source = MeshChunk(np.array(mesh.vert_properties), np.array(mesh.tri_verts, dtype=np.int32))
    frame = SlaSpecimen(f"{name} Frame", (0, 0, 0), (xmax - xmin, ymax - ymin, mesh_height), source, False)
    return SlaPlacement(group, replace(frame, preview=build_plate_preview(frame)), xmin, ymin, footprint), _section_polygons(interior)


def _section_polygons(section):
    return tuple(tuple(map(tuple, polygon)) for polygon in section.to_polygons())


def stage_sla_plate(work: Path, placements: tuple[SlaPlacement, ...], cancel_check) -> list[str]:
    """Write separate specimens so the slicer treats each as its own object."""
    from services.binary_stl_stream_writer import BinaryStlStreamWriter

    if not placements:
        raise ValueError("Add specimens to the SLA plate before slicing.")
    files = []
    for index, placement in enumerate(placements):
        raise_if_task_cancelled(cancel_check)
        name = f"p{index}.stl"
        specimen = placement.specimen
        offset = np.asarray((placement.x, placement.y, 0.0)) - specimen.lower
        writer = BinaryStlStreamWriter(work / name, specimen.name)
        try:
            for part in specimen.parts():
                raise_if_task_cancelled(cancel_check)
                writer.append(part.vertices + offset, part.faces)
            if not writer.face_count:
                raise ValueError(f"{specimen.name} has no valid faces.")
            writer.finish()
        except BaseException:
            writer.abort()
            raise
        files.append(name)
    return files
