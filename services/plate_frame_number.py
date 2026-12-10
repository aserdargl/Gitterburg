"""Build a printed number and its supporting tab as part of a frame."""

from dataclasses import dataclass
from math import atan2, degrees, hypot, isfinite


@dataclass(frozen=True)
class FrameNumber:
    number: int
    size: float = 4.0
    stroke: float = 0.45
    relief: float = 0.45
    corner: str = "auto"


FRAME_NUMBER_CORNERS = ("auto", "front_left", "front_right", "back_left", "back_right")


# Monoline digit outlines avoid a font dependency in exported geometry.
_DIGITS = (
    (((0, 0), (1, 0), (1, 1), (0, 1), (0, 0)),),
    (((.2, .75), (.5, 1), (.5, 0)), ((.15, 0), (.85, 0))),
    (((0, .8), (.2, 1), (.8, 1), (1, .8), (1, .65), (0, .15), (0, 0), (1, 0)),),
    (((0, 1), (1, 1), (1, 0), (0, 0)), ((.25, .5), (1, .5))),
    (((0, 1), (0, .5), (1, .5)), ((1, 1), (1, 0))),
    (((1, 1), (0, 1), (0, .5), (1, .5), (1, 0), (0, 0)),),
    (((1, 1), (0, 1), (0, 0), (1, 0), (1, .5), (0, .5)),),
    (((0, 1), (1, 1), (.35, 0)),),
    (((0, 0), (1, 0), (1, 1), (0, 1), (0, 0)), ((0, .5), (1, .5))),
    (((1, .5), (0, .5), (0, 1), (1, 1), (1, 0), (0, 0)),),
)


def _digits_section(mark):
    from manifold3d import CrossSection

    if (mark.number < 1 or not all(isfinite(v) and v > 0 for v in (mark.size, mark.stroke, mark.relief))
            or mark.stroke > mark.size / 3):
        raise ValueError("Use positive number dimensions and a stroke at most one third of the number size.")
    radius = mark.stroke / 2
    glyph_width = mark.size * 0.64
    height = mark.size - mark.stroke
    width = glyph_width - mark.stroke
    gap = max(mark.stroke, mark.size * 0.2)
    digits = str(mark.number)
    text = CrossSection()
    cap = CrossSection.circle(radius, 12)
    for index, digit in enumerate(digits):
        offset = index * (glyph_width + gap) + radius
        for line in _DIGITS[int(digit)]:
            points = [(offset + x * width, radius + y * height) for x, y in line]
            for start, end in zip(points, points[1:]):
                dx, dy = end[0] - start[0], end[1] - start[1]
                bar = CrossSection.square((hypot(dx, dy), mark.stroke)).translate((0, -radius))
                text += bar.rotate(degrees(atan2(dy, dx))).translate(start) + cap.translate(start)
            text += cap.translate(points[-1])
    return text, len(digits) * glyph_width + (len(digits) - 1) * gap


def _tab_edges(vertices, corner, bounds):
    if corner == "auto":
        start = min(range(len(vertices)), key=lambda i: (vertices[i][1], vertices[i][0]))
        ordered = (*vertices[start:], *vertices[:start])
        return [(a, b, False) for a, b in zip(ordered, (*ordered[1:], ordered[0]))]
    if corner not in FRAME_NUMBER_CORNERS:
        raise ValueError("Select a valid corner for the number tab.")
    xmin, ymin, xmax, ymax = bounds
    target_x = xmax if corner.endswith("right") else xmin
    target_y = ymax if corner.startswith("back") else ymin
    index = min(range(len(vertices)), key=lambda i: (
        ((vertices[i][0] - target_x) / (xmax - xmin)) ** 2 +
        ((vertices[i][1] - target_y) / (ymax - ymin)) ** 2,
        vertices[i],
    ))
    point = vertices[index]
    edges = [(point, vertices[(index + 1) % len(vertices)], False), (vertices[index - 1], point, True)]
    # Use the front or back edge first on rectangular frames.
    return sorted(edges, key=lambda edge: -abs(edge[1][0] - edge[0][0]) / hypot(
        edge[1][0] - edge[0][0], edge[1][1] - edge[0][1]))


def numbered_frame(section, interior, vertices, wall, height, mark, printable=None):
    """Return a connected solid, its outer footprint and the raised digit faces."""
    from manifold3d import CrossSection, Error

    text, text_width = _digits_section(mark)
    pad = max(0.7, mark.stroke)
    tab_depth = mark.size + 2 * pad
    tab_width = text_width + 2 * pad
    overlap = wall * 0.55
    ring = section - interior
    area = sum(x * ty - y * tx for (x, y), (tx, ty) in zip(vertices, (*vertices[1:], vertices[0])))
    if area < 0:
        vertices = (vertices[0], *reversed(vertices[1:]))
    for (x, y), (tx, ty), at_end in _tab_edges(vertices, mark.corner, section.bounds()):
        angle = degrees(atan2(ty - y, tx - x))
        if at_end:
            x, y = tx, ty
        start_x = -tab_width if at_end else 0
        tab = CrossSection.square((tab_width, tab_depth + overlap)).translate((start_x, -tab_depth))
        tab = tab.rotate(angle).translate((x, y)) - interior
        if (tab ^ ring).is_empty():
            continue
        outside = section + tab
        if printable is not None and (outside - printable).area() > 1e-6:
            continue
        if angle > 90 or angle <= -90:
            raised = text.rotate(180).translate((start_x + pad + text_width, -pad))
        else:
            raised = text.translate((start_x + pad, -tab_depth + pad))
        raised = raised.rotate(angle).translate((x, y))
        if (raised - tab).area() > 1e-6:
            continue
        join = min(height, mark.relief) / 2
        solid = (ring + tab).extrude(height) + raised.extrude(mark.relief + join).translate((0, 0, height - join))
        if solid.status() == Error.NoError and len(solid.decompose()) == 1:
            return solid, outside, raised
    corner = "a frame corner" if mark.corner == "auto" else "the selected frame corner"
    raise ValueError(f"The number tab needs free printable space at {corner}.")
