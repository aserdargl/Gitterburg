"""Lay out DoE results as framed sample groups in a single 3MF."""

from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import quoteattr
import csv
import json
import math

import numpy as np

from services.native_indexed_mesh import create_encoder
from services.task_cancellation import raise_if_task_cancelled
from services.three_mf_package import _triangle_xml, _vertex_xml, open_3mf_package
from services.three_mf_package_constants import THREE_MF_MODEL_PATH, THREE_MF_NAMESPACE
from services.work_directory import publish_work_file, temporary_work_directory

COPY_GAP = 4.0
FRAME_CLEARANCE = 3.0
FRAME_WIDTH = 0.8
FRAME_HEIGHT = 0.6
GROUP_GAP = 5.0
MAX_COPIES = 999


@dataclass(frozen=True)
class DoeSample:
    name: str
    path: Path


def load_doe_samples(manifest: Path) -> list[DoeSample]:
    """Read the primary solid for each saved experiment from a DoE journal."""
    samples = []
    with manifest.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"Filename", "Status", "Files"}.issubset(reader.fieldnames or ()):
            raise ValueError("Invalid DoE results file.")
        for row in reader:
            if row["Status"] != "Saved":
                continue
            files = json.loads(row["Files"] or "[]")
            if not isinstance(files, list) or not files or not isinstance(files[0], str):
                raise ValueError(f"Missing sample file in DoE results: {row['Filename']}")
            source = Path(files[0])
            beside_manifest = manifest.parent / source.name
            if beside_manifest.is_file() or not source.is_absolute():
                source = beside_manifest
            samples.append(DoeSample(Path(row["Filename"] or source.name).stem, source))
    return samples


def export_doe_plate(destination: Path, copies: tuple[tuple[DoeSample, int], ...], cancel_check=None) -> Path:
    """Stage the plate, publishing it only when all selected meshes are written."""
    from services.import_geometry import load_imported_geometry

    if not copies or any(not 1 <= count <= MAX_COPIES for _, count in copies):
        raise ValueError("Choose at least one sample and a valid copy count.")
    if any(destination.resolve() == sample.path.resolve() for sample, _ in copies):
        raise ValueError("Choose a different filename for the plate.")

    plate_items = []
    with temporary_work_directory(prefix="gitterburg-doe-plate-") as work:
        staged = Path(work) / "plate.3mf"
        with open_3mf_package(staged) as package, package.open(THREE_MF_MODEL_PATH, "w", force_zip64=True) as model:
            model.write((
                '<?xml version="1.0" encoding="UTF-8"?>'
                f'<model unit="millimeter" xmlns="{THREE_MF_NAMESPACE}">'
                '<metadata name="Application">Gitterburg</metadata><resources>'
            ).encode("utf-8"))
            for index, (sample, count) in enumerate(copies):
                raise_if_task_cancelled(cancel_check)
                solid = load_imported_geometry(str(sample.path)).mesh
                vertices = np.asarray(solid.points)
                faces = np.asarray(solid.faces).reshape(-1, 4)[:, 1:]
                lower = vertices.min(axis=0)
                width, depth, _ = vertices.max(axis=0) - lower
                if not len(faces) or not np.isfinite(vertices).all() or min(width, depth) <= 0:
                    raise ValueError(f"Invalid sample geometry: {sample.name}")
                group_id = index + 1
                offsets, frame_size = _sample_layout(count, float(width), float(depth))
                _write_group(model, group_id, sample.name, vertices, faces, lower, offsets, frame_size, cancel_check)
                plate_items.append((group_id, *frame_size))
            model.write(b"</resources><build>")
            for group_id, x, y in _group_positions(plate_items):
                model.write(f'<item objectid="{group_id}" transform="1 0 0 0 1 0 0 0 1 {x:.9g} {y:.9g} 0"/>'.encode("ascii"))
            model.write(b"</build></model>")
        raise_if_task_cancelled(cancel_check)
        publish_work_file(staged, destination)
    return destination


def _sample_layout(count, width, depth):
    padding = FRAME_WIDTH + FRAME_CLEARANCE
    pitch_x, pitch_y = width + COPY_GAP, depth + COPY_GAP
    columns = min(range(1, count + 1), key=lambda cols: max(cols * pitch_x, math.ceil(count / cols) * pitch_y))
    rows = math.ceil(count / columns)
    offsets = [(padding + i % columns * pitch_x, padding + i // columns * pitch_y) for i in range(count)]
    return offsets, (columns * pitch_x - COPY_GAP + 2 * padding, rows * pitch_y - COPY_GAP + 2 * padding)


def _group_positions(groups):
    shelf_width = max(max(width for _, width, _ in groups),
                      math.sqrt(sum((width + GROUP_GAP) * (depth + GROUP_GAP) for _, width, depth in groups)))
    x = y = shelf_depth = 0.0
    for group_id, width, depth in groups:
        if x and x + width > shelf_width:
            x, y, shelf_depth = 0.0, y + shelf_depth + GROUP_GAP, 0.0
        yield group_id, x, y
        x += width + GROUP_GAP
        shelf_depth = max(shelf_depth, depth)


def rectangular_frame_mesh(width, depth, border=FRAME_WIDTH, height=FRAME_HEIGHT):
    outer = [(0, 0), (width, 0), (width, depth), (0, depth)]
    inner = [(border, border), (width - border, border),
             (width - border, depth - border), (border, depth - border)]
    vertices = [(*xy, z) for z in (0, height) for xy in (*outer, *inner)]
    faces = []
    for i in range(4):
        j = (i + 1) % 4
        for a, b, c, d in ((i, i + 4, j + 4, j), (i + 8, j + 8, j + 12, i + 12),
                          (i, j, j + 8, i + 8), (j + 4, i + 4, i + 12, j + 12)):
            faces.extend(((a, b, c), (a, c, d)))
    return vertices, faces


def _write_group(model, object_id, name, vertices, faces, lower, offsets, frame_size, cancel_check):
    # One mesh per build item keeps the frame and all its copies together even
    # in slicers that split 3MF component assemblies into separate objects.
    frame_vertices, frame_faces = rectangular_frame_mesh(*frame_size)
    encoder = create_encoder(
        "3MF", len(frame_vertices) + len(offsets) * len(vertices),
        len(frame_faces) + len(offsets) * len(faces), name,
    )
    encode_vertices = None if encoder is None else encoder.vertices
    encode_faces = None if encoder is None else encoder.faces
    model.write(f'<object id="{object_id}" type="model" name={quoteattr(name)}><mesh><vertices>'.encode("utf-8"))
    _write_rows(model, frame_vertices, _vertex_xml, cancel_check, encode=encode_vertices, dtype=np.float64)
    for x, y in offsets:
        _write_rows(model, vertices, _vertex_xml, cancel_check, np.array([x, y, 0]) - lower,
                    encode=encode_vertices, dtype=np.float64)
    model.write(b"</vertices><triangles>")
    _write_rows(model, frame_faces, _triangle_xml, cancel_check, encode=encode_faces, dtype=np.int64)
    for index in range(len(offsets)):
        _write_rows(model, faces, _triangle_xml, cancel_check, len(frame_vertices) + index * len(vertices),
                    encode=encode_faces, dtype=np.int64)
    model.write(b"</triangles></mesh></object>")


def _write_rows(model, rows, format_row, cancel_check, offset=None, *, encode, dtype):
    for start in range(0, len(rows), 4096):
        raise_if_task_cancelled(cancel_check)
        batch = rows[start:start + 4096]
        if offset is not None:
            batch = batch + offset
        if encode is None:
            model.write("".join(map(format_row, batch)).encode("ascii"))
        else:
            model.write(encode(np.ascontiguousarray(batch, dtype=dtype)))
