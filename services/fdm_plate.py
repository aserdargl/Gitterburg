"""Build plate geometry from Orca presets and stage positioned parts as 3MF."""

from dataclasses import dataclass
from math import isfinite
from xml.sax.saxutils import quoteattr

from services.sla_plate import SlaSpecimen
from services.task_cancellation import raise_if_task_cancelled


def _points(values):
    if isinstance(values, str):
        values = values.split(",") if values else ()
    return tuple(tuple(map(float, value.split("x") if isinstance(value, str) else value)) for value in values)


@dataclass(frozen=True)
class OrcaBed:
    outline: tuple[tuple[float, float], ...]
    excluded: tuple[tuple[tuple[float, float], ...], ...]
    height: float

    @classmethod
    def from_settings(cls, settings):
        try:
            outline = _points(settings.get("printable_area", ()))
            exclude = _points(settings.get("bed_exclude_area", ()))
            height = float(settings.get("printable_height", 0))
            if (len(outline) < 3 or height <= 0 or not isfinite(height)
                    or any(len(point) != 2 or not all(map(isfinite, point)) for point in outline + exclude)):
                return None
        except (TypeError, ValueError):
            return None
        excluded = tuple(exclude[index:index + 4] for index in range(0, len(exclude) - 3, 4))
        return cls(outline, tuple(area for area in excluded if len(set(area)) >= 3), height)


@dataclass(frozen=True)
class FdmPlacement:
    specimen: SlaSpecimen
    x: float
    y: float


def stage_fdm_plate(destination, placements, cancel_check=None) -> int:
    """Keep each part separate and preserve print coordinates in build item transforms."""
    from services.three_mf_package import _triangle_xml, _vertex_xml, open_3mf_package
    from services.three_mf_package_constants import THREE_MF_MODEL_PATH, THREE_MF_NAMESPACE

    def write_rows(stream, rows, formatter):
        for start in range(0, len(rows), 4096):
            raise_if_task_cancelled(cancel_check)
            stream.write("".join(map(formatter, rows[start:start + 4096])).encode("ascii"))

    face_count = 0
    transforms = []
    with open_3mf_package(destination) as package, package.open(THREE_MF_MODEL_PATH, "w", force_zip64=True) as stream:
        stream.write((f'<?xml version="1.0" encoding="UTF-8"?>'
                      f'<model unit="millimeter" xmlns="{THREE_MF_NAMESPACE}"><resources>').encode("ascii"))
        for index, placement in enumerate(placements, 1):
            specimen = placement.specimen
            stream.write(f'<object id="{index}" type="model" name={quoteattr(specimen.name)}><mesh><vertices>'.encode("utf-8"))
            for chunk in specimen.parts():
                write_rows(stream, chunk.vertices, _vertex_xml)
            stream.write(b"</vertices><triangles>")
            offset = 0
            for chunk in specimen.parts():
                write_rows(stream, chunk.faces, lambda face: _triangle_xml(face + offset))
                offset += len(chunk.vertices)
                face_count += len(chunk.faces)
            stream.write(b"</triangles></mesh></object>")
            x, y, z = specimen.lower
            transforms.append(
                f'<item objectid="{index}" transform="1 0 0 0 1 0 0 0 1 {placement.x-x:.9g} {placement.y-y:.9g} {-z:.9g}"/>'
            )
        stream.write(("</resources><build>" + "".join(transforms) + "</build></model>").encode("ascii"))
    return face_count
