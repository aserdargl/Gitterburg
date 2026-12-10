"""Prepare camera-independent build plate geometry for the Three.js scene."""

from math import ceil, floor

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPolygonF

from constants import C_BG_PANEL, C_BG_SOFT, C_BORDER


def _closed_path(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    path.closeSubpath()
    return path


def _floor_regions(polygons):
    # Contours from the Qt boolean operation are closed and may be nested.
    # Classify them by nesting depth so holes reach Three.js explicitly.
    def area(polygon):
        points = [(point.x(), point.y()) for point in polygon]
        return abs(sum(x * next_y - next_x * y
                       for (x, y), (next_x, next_y) in zip(points, points[1:])))

    ancestors = []
    regions = []
    for polygon in sorted(polygons, key=area, reverse=True):
        parents = [item for item in ancestors if item[0].containsPoint(polygon[0], Qt.FillRule.OddEvenFill)]
        points = [(p.x(), p.y()) for p in polygon]
        if points[0] == points[-1]:
            points.pop()
        if len(parents) % 2:
            region = parents[-1][1]
            region["holes"].append(points)
        else:
            region = {"outline": points, "holes": []}
            regions.append(region)
        ancestors.append((polygon, region))
    return regions


def _plate_grid(path, polygons, bounds, snap_step):
    x0, y0, x1, y1 = bounds
    segments = []
    coordinates = [[(point.x(), point.y()) for point in polygon] for polygon in polygons]
    for axis, start, stop in ((0, x0, x1), (1, y0, y1)):
        other = 1 - axis
        if snap_step is None:
            lines = (start + (stop - start) * index / 20 for index in range(1, 20))
        else:
            # Placement snaps to multiples of the step from the printer origin.
            lines = (index * snap_step for index in range(floor(start / snap_step) + 1, ceil(stop / snap_step)))
        for fixed in lines:
            crossings = []
            for points in coordinates:
                for a, b in zip(points, points[1:]):
                    if min(a[axis], b[axis]) <= fixed < max(a[axis], b[axis]):
                        fraction = (fixed - a[axis]) / (b[axis] - a[axis])
                        crossings.append(a[other] + fraction * (b[other] - a[other]))
            crossings.sort()
            for a, b in zip(crossings, crossings[1:]):
                if b - a <= 1e-8:
                    continue
                first, second = ((fixed, a), (fixed, b)) if axis == 0 else ((a, fixed), (b, fixed))
                if path.contains(QPointF((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)):
                    segments.extend((first, second))
    return segments


def plate_bed_geometry(bed, bounds, parcels, revision, *, snap_step=None):
    printable = _closed_path(bed.outline)
    for excluded in bed.excluded:
        printable = printable.subtracted(_closed_path(excluded))
    polygons = [polygon for polygon in printable.toSubpathPolygons() if len(polygon) >= 4]
    floor, border = QColor(C_BG_SOFT), QColor(C_BORDER)
    grid = QColor(
        *(round((base * 130 + line * 125) / 255)
          for base, line in zip(floor.getRgb()[:3], border.getRgb()[:3]))
    )
    return {
        "revision": revision,
        "background": C_BG_PANEL,
        "floor": floor.name(),
        "border": border.name(),
        "gridColor": grid.name(),
        "regions": _floor_regions(polygons),
        "grid": _plate_grid(printable, polygons, bounds, snap_step),
        "parcels": [
            {"color": color, "points": [(point.x(), -point.y()) for point in polygon]}
            for path, color in parcels for polygon in path.toSubpathPolygons()
        ],
    }
