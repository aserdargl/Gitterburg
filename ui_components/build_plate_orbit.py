"""Draw printable triangle surfaces with an orthographic build plate camera."""

from dataclasses import dataclass, replace
import logging
from math import atan2, cos, degrees, hypot, radians, sin, sqrt

import numpy as np
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF, QTransform

from constants import C_BG_PANEL, C_BG_SOFT, C_BORDER, C_BTN_BLUE, C_TEXT_BLUE
from ui_components.command_bar_constants import COMMAND_BUTTON_SMALL_WIDTH, COMMAND_SWITCH
from ui_components.command_button import configure_command_button
from ui_components.icon_button_constants import IconName
from ui_components.icon_catalog import load_icon
from ui_components.plate_alignment_guides import alignment_guides
from ui_components.plate_surface_drawing import PlatePartDrawing
from ui_components.plate_webgl_scheme import paint_plate_placeholder, plate_scheme_registered

_NORMAL_ZOOM_LIMIT = 12
_SUPPORT_ZOOM_LIMIT = 128
_SUPPORT_DRAG_THRESHOLD = 5
_BOTTOM_PICK_BAND_MM = 0.1
_AREA_HANDLE_RADIUS = 5


def _placed_on_plate(item):
    return getattr(item, "positioned", True)


def _area_corners(vertices):
    xs, ys = zip(*vertices)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return (x0, y0), (x1, y0), (x1, y1), (x0, y1)


@dataclass(frozen=True)
class CameraFrame:
    center: np.ndarray
    focus: np.ndarray
    right: np.ndarray
    up: np.ndarray
    toward: np.ndarray
    scale: float

    def project(self, points):
        relative = np.asarray(points, dtype=np.float32) - self.focus
        xy = np.column_stack((relative @ self.right, -relative @ self.up))
        return xy * self.scale + self.center, relative @ self.toward

    def screen_offset(self, x, y):
        return (self.right * x - self.up * y) / self.scale

    def plate_offset(self, delta):
        offset = self.screen_offset(delta.x(), delta.y())
        return offset - self.toward * (offset[2] / self.toward[2])


@dataclass(frozen=True)
class _AreaDrag:
    index: int
    vertices: tuple
    corner: int | None
    press: QPointF
    frame: CameraFrame
    applied_shift: tuple[float, float] = (0.0, 0.0)


class _AreaDrawingOverlay(QWidget):
    def __init__(self, orbit):
        super().__init__(orbit)
        self.orbit = orbit
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _event):
        orbit = self.orbit
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = orbit.current_frame()
        self._paint_plate_outline(painter, frame)
        self._paint_area_preview(painter, frame)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(C_BG_PANEL))
        for faces in orbit._project_frame_numbers(frame, flat=True):
            path = QPainterPath()
            for contour in faces:
                path.addPolygon(QPolygonF([QPointF(*point) for point in contour]))
                path.closeSubpath()
            painter.drawPath(path)
        for label, x, y in orbit._group_labels(frame):
            metrics = painter.fontMetrics()
            width = metrics.horizontalAdvance(label) + 12
            self._paint_label(painter, label, QPointF(x - width / 2, y - metrics.height() - 9))

    def _paint_area_preview(self, painter, frame):
        orbit = self.orbit
        painter.setPen(QPen(QColor(C_TEXT_BLUE), 1, Qt.PenStyle.DashLine))
        for start, end in orbit._project_alignment_lines(frame):
            painter.drawLine(QPointF(*start), QPointF(*end))
        preview = orbit._area_overlay_data(frame)
        if preview is None:
            return
        projected = QPolygonF([QPointF(*point) for point in preview["points"]])
        pen = QPen(QColor(C_BTN_BLUE), 2)
        painter.setPen(pen)
        fill = QColor(C_BTN_BLUE)
        fill.setAlpha(preview["alpha"])
        painter.setBrush(fill)
        if preview["closed"]:
            painter.drawPolygon(projected)
        else:
            if len(projected) >= 3:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPolygon(projected)
                painter.setPen(pen)
            if len(projected) > 1:
                painter.drawPolyline(projected)
            if preview["closing"]:
                painter.setPen(QPen(QColor(C_BTN_BLUE), 2, Qt.PenStyle.DashLine))
                painter.drawLine(projected[-1], projected[0])
                painter.setPen(pen)
        if preview["markers"]:
            painter.setBrush(QColor(C_BTN_BLUE))
            for index, point in enumerate(projected):
                radius = 4 if index == 0 else 3
                painter.drawEllipse(point, radius, radius)
        painter.setBrush(QColor(C_BG_SOFT))
        for x, y in preview["handles"]:
            painter.drawRect(QRectF(x - _AREA_HANDLE_RADIUS, y - _AREA_HANDLE_RADIUS,
                                    2 * _AREA_HANDLE_RADIUS, 2 * _AREA_HANDLE_RADIUS))
        if preview["measurements"]:
            label, x, y = preview["measurements"]
            self._paint_label(painter, label, QPointF(x + 12, y + 12))

    def _paint_label(self, painter, label, anchor):
        metrics = painter.fontMetrics()
        width, height = metrics.horizontalAdvance(label) + 12, metrics.height() + 6
        x = min(max(2, anchor.x()), max(2, self.width() - width - 2))
        y = min(max(2, anchor.y()), max(2, self.height() - height - 2))
        bounds = QRectF(x, y, width, height)
        painter.setPen(QColor(C_BORDER))
        painter.setBrush(QColor(C_BG_SOFT))
        painter.drawRoundedRect(bounds, 3, 3)
        painter.setPen(QColor(C_TEXT_BLUE))
        painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_plate_outline(self, painter, frame):
        plate = self.orbit.plate
        origin, x, y = frame.project([(0, 0, 0), (1, 0, 0), (0, -1, 0)])[0]
        projection = QTransform(*(x - origin), *(y - origin), *origin)
        painter.setPen(QPen(QColor(C_BORDER), 1))
        painter.setBrush(QColor(C_BG_SOFT))
        painter.drawPath(projection.map(plate.printable_area))
        for item in (*plate.frames, *plate.parcels):
            painter.setPen(item.pen())
            painter.setBrush(item.brush())
            painter.drawPath(projection.map(item.mapToScene(item.path())))
        for part in filter(_placed_on_plate, plate.parts):
            painter.setPen(part.pen())
            painter.setBrush(part.brush())
            painter.drawPolygon(projection.map(part.mapToScene(part.rect())))


class BuildPlateOrbit(QWidget):
    orientation_changed = Signal(tuple, tuple)
    support_pick_requested = Signal(QPointF)
    support_look_changed = Signal(bool)
    area_requested = Signal(str, tuple)
    area_cancelled = Signal()
    area_mode_changed = Signal(str)
    area_selected = Signal(int)
    area_edited = Signal(int, tuple, tuple)

    def __init__(self, plate, *, exact_mesh=False, editable=False):
        super().__init__()
        self.plate = plate
        self.exact_mesh = exact_mesh
        self.editable = editable
        self._selection_press = None
        self._part_drag = None
        self._alignment_lines = ()
        self.preview_resolution = 100
        self.reduced_layers = {}
        self._web = None
        self._web_checked = False
        self._web_bed_key = None
        self._web_bed = None
        self._web_bed_revision = 0
        self._web_timer = QTimer(self)
        self._web_timer.setSingleShot(True)
        self._web_timer.timeout.connect(self._sync_web_preview)
        self.drag_point = None
        self.drag_button = None
        self.panning = False
        self.pick_support = False
        self.support_look = False
        self.lowest_surface_only = False
        self.support_surface_offset = 0.0
        self._pick_press = None
        self._pick_specimens = ()
        self._pick_materials = ()
        self._pick_contacts = {}
        self._pick_projection_key = None
        self._pick_projection_cache = None
        self._pick_pointer = None
        self.area_mode = ""
        self.area_vertices = []
        self.area_rectangle = ()
        self.area_pointer = None
        self._area_press = None
        self._area_anchor = None
        self.area_outlines = {}
        self.selected_area = -1
        self._area_drag = None
        self._area_preview = ()
        self._area_overlay = _AreaDrawingOverlay(self)
        self._locked_frame = None
        self.camera_lock_button = self._make_camera_lock() if editable else None
        self.support_color = QColor("#E89224")
        self.setMouseTracking(True)
        self.setAccessibleName("3D build plate")
        tooltip = "Left-drag to orbit, middle- or right-drag to pan, scroll to zoom at the pointer. Double-click to fit."
        if editable:
            tooltip += (" Drag a specimen to move it. Ctrl+click selects its group, Ctrl+drag moves the group, "
                        "or use Page Up/Down to select and arrow keys to move. "
                        "Click a drawn outline to select it, drag to move, or drag a corner to resize.")
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.reset_camera()

    @property
    def camera_locked(self):
        return self._locked_frame is not None

    def _make_camera_lock(self):
        button = QPushButton(self)
        button.setObjectName("PlateCameraLockButton")
        configure_command_button(button, width=COMMAND_BUTTON_SMALL_WIDTH, role=COMMAND_SWITCH)
        button.setCheckable(True)
        button.setIcon(load_icon(IconName.PLATE_VIEW_UNLOCKED))
        button.setIconSize(QSize(18, 18))
        button.setAccessibleName("Lock build plate view")
        button.setToolTip("Lock the current view while moving specimens.")
        button.toggled.connect(self._toggle_camera_lock)
        return button

    def _toggle_camera_lock(self, locked):
        if locked:
            if self.plate.bed is None:
                with QSignalBlocker(self.camera_lock_button):
                    self.camera_lock_button.setChecked(False)
                return
            self._locked_frame = self.current_frame()
        else:
            previous, self._locked_frame = self._locked_frame, None
            if previous is not None and self.plate.bed is not None:
                self.restore_framing(previous)
        self._finish_drag()
        icon = IconName.PLATE_VIEW_LOCKED if locked else IconName.PLATE_VIEW_UNLOCKED
        self.camera_lock_button.setIcon(load_icon(icon))
        self.camera_lock_button.setToolTip(
            "Unlock the build plate view." if locked else "Lock the current view while moving specimens."
        )
        self.camera_lock_button.setEnabled(locked or self.plate.bed is not None)
        self._orientation_changed()

    def reset_camera(self):
        if self.camera_locked:
            return
        self.set_support_look(False)
        self.azimuth, self.elevation = (0.0, 90.0) if self.area_mode else (-32.0, 38.0)
        self.zoom = 1.0
        self.up_hint = (0, 1, 0) if self.area_mode else None
        self.target_offset = np.zeros(3, dtype=np.float32)
        self._orientation_changed()

    def set_camera(self, direction, up):
        if self.camera_locked:
            return
        self.set_support_look(False)
        x, y, z = direction
        horizontal = hypot(x, y)
        if horizontal > 1e-8:
            self.azimuth = degrees(atan2(-x, -y))
        else:
            right = np.cross(up, direction)
            self.azimuth = degrees(atan2(-right[1], right[0]))
        self.elevation = degrees(atan2(z, horizontal))
        self.up_hint = up
        self._orientation_changed()

    def camera_axes(self):
        azimuth, elevation = radians(self.azimuth), radians(self.elevation)
        sa, ca, se, ce = sin(azimuth), cos(azimuth), sin(elevation), cos(elevation)
        toward = np.array((-sa * ce, -ca * ce, se))
        right = np.array((ca, -sa, 0))
        if self.up_hint is not None:
            candidate = np.cross(self.up_hint, toward)
            length = np.linalg.norm(candidate)
            if length > 1e-8:
                right = candidate / length
        return right, np.cross(toward, right), toward

    def _orientation_changed(self):
        _, up, toward = self.camera_axes()
        self.orientation_changed.emit(tuple(toward), tuple(up))
        self.update()

    def _rotate(self, yaw, pitch):
        if self.camera_locked:
            return
        self.set_support_look(False)
        self.azimuth = (self.azimuth + yaw) % 360
        self.elevation = (self.elevation + pitch + 180) % 360 - 180
        self.up_hint = None
        self._orientation_changed()

    def _bounds(self):
        xs, ys = zip(*self.plate.bed.outline)
        return min(xs), min(ys), max(xs), max(ys)

    def _frame(self, bounds):
        center = np.array((self.width() / 2, self.height() / 2), dtype=np.float32)
        if self.camera_locked:
            return replace(self._locked_frame, center=center)
        x0, y0, x1, y1 = bounds
        placements = (*self.plate.parts, *self.plate.frames)
        height = max((part.specimen.size[2] for part in filter(_placed_on_plate, placements)), default=0)
        middle_z = height * 0.36
        diameter = sqrt((x1 - x0)**2 + (y1 - y0)**2 + (2 * (height - middle_z))**2)
        span = max(1, min(self.width(), self.height()) - 52)
        right, up, toward = self.camera_axes()
        return CameraFrame(
            center,
            np.array(((x0 + x1) / 2, (y0 + y1) / 2, middle_z), dtype=np.float32) + self.target_offset,
            right, up, toward,
            span * self.zoom / max(diameter, 1.0),
        )

    def current_frame(self):
        return self._frame(self._bounds())

    def restore_framing(self, previous):
        """Keep the same screen projection when a support rebuild changes the fit bounds."""
        if self.camera_locked:
            return
        current = self.current_frame()
        self.target_offset = self.target_offset + previous.focus - current.focus
        self.zoom *= previous.scale / current.scale
        self.update()

    def set_pick_geometry(self, specimens, contacts):
        self._pick_specimens = tuple(specimens)
        self._pick_materials = tuple(specimen.material_specimen() for specimen in self._pick_specimens)
        self._pick_contacts = dict(contacts)
        self._pick_projection_key = None
        self.update()

    def set_lowest_surface_only(self, enabled):
        self.lowest_surface_only = enabled
        self.update()

    def set_support_look(self, enabled):
        if self.support_look != enabled:
            self.support_look = enabled
            self.support_look_changed.emit(enabled)
            self.update()

    def set_support_surface_offset(self, offset):
        self.support_surface_offset = offset
        self.update()

    def _bottom_filter_active(self):
        return self.pick_support and self.lowest_surface_only and self.elevation < 0

    def _support_pick_bounds(self, specimen):
        bottom = specimen.lower[2]
        tolerance = max(1e-6, float(np.spacing(np.float32(max(abs(bottom), specimen.size[2])))))
        floor = bottom + self.support_surface_offset
        return floor - tolerance, floor + _BOTTOM_PICK_BAND_MM + tolerance

    def _pick_faces(self, chunk, specimen):
        if not self._bottom_filter_active():
            return chunk.faces
        return self._support_band_faces(chunk, *self._support_pick_bounds(specimen))

    @staticmethod
    def _support_band_faces(chunk, low, high):
        heights = chunk.vertices[chunk.faces, 2]
        return chunk.faces[(heights.min(axis=1) <= high) & (heights.max(axis=1) >= low)]

    @staticmethod
    def _clip_support_outline(triangle, heights, low, high):
        outline = list(zip(triangle, heights))
        for boundary, direction in ((low, 1), (high, -1)):
            clipped = []
            for (point, z), (next_point, next_z) in zip(outline, outline[1:] + outline[:1]):
                inside = direction * (z - boundary) >= 0
                next_inside = direction * (next_z - boundary) >= 0
                if inside:
                    clipped.append((point, z))
                if inside != next_inside:
                    fraction = (boundary - z) / (next_z - z)
                    clipped.append((point + fraction * (next_point - point), boundary))
            outline = clipped
        return [point for point, _ in outline]

    def support_island_contacts(self, spacing):
        """Return contacts on each edge-connected material patch in the band."""
        from trimesh.triangles import closest_point

        from services.conical_support_sites import elongated_patch_contacts
        from services.conical_supports import MAX_SUPPORT_SITES

        for specimen, material in zip(self._pick_specimens, self._pick_materials):
            low, high = self._support_pick_bounds(material)
            polygons, neighbors, edge_owners = [], [], {}
            for chunk in material.parts():
                for triangle in chunk.vertices[self._support_band_faces(chunk, low, high)]:
                    outline = self._clip_support_outline(triangle, triangle[:, 2], low, high)
                    if len(outline) < 3:
                        continue
                    corners = np.asarray(outline)
                    fan = np.stack((np.broadcast_to(corners[0], corners[1:-1].shape), corners[1:-1], corners[2:]), axis=1)
                    area = np.linalg.norm(np.cross(fan[:, 1] - fan[:, 0], fan[:, 2] - fan[:, 0]), axis=1)
                    valid = area > 1e-12
                    if not valid.any():
                        continue
                    index = len(polygons)
                    polygons.append((fan[valid], area[valid]))
                    neighbors.append([])
                    # Independent mesh chunks can repeat vertices along a shared edge.
                    vertices = [tuple(point) for point in corners.round(7)]
                    for start, end in zip(vertices, vertices[1:] + vertices[:1]):
                        if start == end:
                            continue
                        edge = tuple(sorted((start, end)))
                        other = edge_owners.setdefault(edge, index)
                        if other != index:
                            neighbors[index].append(other)
                            neighbors[other].append(index)

            visited = set()
            for seed in range(len(polygons)):
                if seed in visited:
                    continue
                component = [seed]
                visited.add(seed)
                for index in component:
                    for other in neighbors[index]:
                        if other not in visited:
                            visited.add(other)
                            component.append(other)
                triangles = np.concatenate([polygons[index][0] for index in component])
                areas = np.concatenate([polygons[index][1] for index in component])
                center = np.average(triangles.mean(axis=1), axis=0, weights=areas)
                contacts = closest_point(triangles, np.broadcast_to(center, (len(triangles), 3)))
                nearest = np.square(contacts - center).sum(axis=1).argmin()
                center_contact = contacts[nearest]
                yield specimen, tuple(map(float, center_contact))
                for point in elongated_patch_contacts(triangles, areas, center_contact, spacing, MAX_SUPPORT_SITES):
                    yield specimen, tuple(map(float, point))

    @staticmethod
    def _specimen_offset(part):
        offset = np.array((part.x(), -part.y(), 0)) - np.asarray(part.specimen.lower)
        model = part.specimen.source if part.specimen.is_model else None
        placement = getattr(model, "_support_placement", None)
        return offset if placement is None or placement.mesh is None else offset + placement.shift

    def _pick_projection(self, frame):
        bottom_only = self._bottom_filter_active()
        key = (self.width(), self.height(), self.azimuth, self.elevation, self.zoom,
               tuple(frame.up), tuple(self.target_offset), bottom_only, self.support_surface_offset,
               tuple((id(part), part.x(), part.y(), _placed_on_plate(part)) for part in self.plate.parts))
        if self._pick_projection_key == key:
            return self._pick_projection_cache
        edges = QPainterPath()
        for part, material in zip(self.plate.parts, self._pick_materials):
            if not _placed_on_plate(part):
                continue
            offset = self._specimen_offset(part)
            for chunk in material.parts():
                faces = self._pick_faces(chunk, material)
                if not len(faces):
                    continue
                xy, _ = frame.project(chunk.vertices + offset)
                triangles = xy[faces]
                side = triangles[:, 1:] - triangles[:, :1]
                area = side[:, 0, 0] * side[:, 1, 1] - side[:, 0, 1] * side[:, 1, 0]
                low, high = triangles.min(axis=1), triangles.max(axis=1)
                facing = np.abs(area) > 1e-12 if bottom_only else area < -1.0
                visible = (facing & (high[:, 0] >= 0) & (high[:, 1] >= 0)
                           & (low[:, 0] <= self.width()) & (low[:, 1] <= self.height()))
                outlines = triangles[visible]
                if bottom_only:
                    floor, ceiling = self._support_pick_bounds(material)
                    outlines = (
                        self._clip_support_outline(triangle, height, floor, ceiling)
                        for triangle, height in zip(outlines, chunk.vertices[faces[visible], 2])
                    )
                for triangle in outlines:
                    edges.addPolygon(self._polygon(triangle))
                    edges.closeSubpath()
        self._pick_projection_key = key
        self._pick_projection_cache = edges, self._project_pick_contacts(frame)
        return self._pick_projection_cache

    def _support_contacts(self):
        for index, (part, specimen, material) in enumerate(zip(
                self.plate.parts, self._pick_specimens, self._pick_materials)):
            if not _placed_on_plate(part):
                continue
            points = self._pick_contacts.get(specimen, ())
            if self._bottom_filter_active():
                floor, ceiling = self._support_pick_bounds(material)
                points = tuple(point for point in points if floor <= point[2] <= ceiling)
            if points:
                yield index, np.asarray(points) + self._specimen_offset(part), points

    def _project_pick_contacts(self, frame):
        return [(index, frame.project(world)[0], points)
                for index, world, points in self._support_contacts()]

    def _support_planes(self):
        for part, material in zip(self.plate.parts, self._pick_materials):
            if not _placed_on_plate(part):
                continue
            x, y, z = np.asarray(material.lower) + self._specimen_offset(part)
            width, depth = material.size[:2]
            margin = max(1, max(width, depth) * 0.06)
            x0, y0 = x - margin, y - margin
            x1, y1 = x + width + margin, y + depth + margin
            z += self.support_surface_offset
            yield ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))

    def _web_support_view(self):
        if self.elevation >= 0 or not (self.pick_support or self.support_look):
            return None
        bottom = self.support_look and self.lowest_surface_only
        bands = []
        if bottom:
            for part, material in zip(self.plate.parts, self._pick_materials):
                if _placed_on_plate(part):
                    z = self._specimen_offset(part)[2]
                    bands.append([limit + z for limit in self._support_pick_bounds(material)])
        return {
            "look": self.support_look, "bottom": bottom, "bands": bands,
            "planes": list(self._support_planes()) if bottom else [],
            "contacts": [point for _, world, _ in self._support_contacts() for point in world.tolist()]
            if self.pick_support else [],
            "pointer": None if not self.pick_support or self._pick_pointer is None else
            [self._pick_pointer.x(), self._pick_pointer.y()],
            "markerScale": self.devicePixelRatioF(), "color": C_BTN_BLUE,
        }

    @staticmethod
    def _near_pick_contact(pointer, selected):
        best = None
        best_distance = 6 ** 2
        for index, xy, points in selected:
            distances = np.square(xy - pointer).sum(axis=1)
            hit = int(distances.argmin())
            if distances[hit] <= best_distance:
                best_distance = distances[hit]
                best = (index, points[hit]), xy[hit]
        return best

    def _draw_pick_geometry(self, painter, frame):
        edges, selected = self._pick_projection(frame)
        if self._bottom_filter_active():
            self._draw_support_planes(painter, frame)
            color = QColor(C_BTN_BLUE)
            color.setAlpha(112)
            painter.setBrush(color)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(31, 55, 83, 150), 1))
        painter.drawPath(edges)
        painter.setPen(QPen(QColor("#FAFAFA"), 1.5))
        painter.setBrush(QColor("#C22683"))
        for _, xy, _ in selected:
            for point in xy:
                painter.drawEllipse(QPointF(*point), 5, 5)
        if self._pick_pointer is not None:
            pointer = np.array((self._pick_pointer.x(), self._pick_pointer.y()))
            near = self._near_pick_contact(pointer, selected)
            if near is not None:
                painter.setPen(QPen(QColor("#F2A900"), 2.5))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(*near[1]), 8, 8)

    def _draw_support_planes(self, painter, frame):
        fill = QColor(C_BTN_BLUE)
        fill.setAlpha(46)
        border = QColor(C_BTN_BLUE)
        border.setAlpha(175)
        painter.setBrush(fill)
        painter.setPen(QPen(border, 1, Qt.PenStyle.DashLine))
        for plane in self._support_planes():
            xy, _ = frame.project(plane)
            painter.drawPolygon(self._polygon(xy))

    def pick_specimen_point(self, position, specimens):
        """Return the point on the nearest visible surface or an existing contact marker."""
        if self.plate.bed is None:
            return None
        frame = self._frame(self._bounds())
        pointer = np.array((position.x(), position.y()))
        best_depth = -np.inf
        selected = None
        near = self._near_pick_contact(pointer, self._project_pick_contacts(frame))
        if near is not None:
            return near[0]
        for index, (part, specimen) in enumerate(zip(self.plate.parts, specimens)):
            if not _placed_on_plate(part):
                continue
            material = specimen.material_specimen()
            offset = self._specimen_offset(part)
            for chunk in material.parts():
                specimen_faces = self._pick_faces(chunk, material)
                if not len(specimen_faces):
                    continue
                xy, depth = frame.project(chunk.vertices + offset)
                triangles = xy[specimen_faces]
                mask = ((triangles.min(axis=1) <= pointer) & (triangles.max(axis=1) >= pointer)).all(axis=1)
                faces = specimen_faces[mask]
                left, middle, right = triangles[mask].transpose(1, 0, 2)
                u, v, p = middle - left, right - left, pointer - left
                area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
                with np.errstate(divide="ignore", invalid="ignore"):
                    a = (p[:, 0] * v[:, 1] - p[:, 1] * v[:, 0]) / area
                    b = (u[:, 0] * p[:, 1] - u[:, 1] * p[:, 0]) / area
                weights = np.column_stack((1 - a - b, a, b))
                inside = np.flatnonzero((np.abs(area) > 1e-12) & (weights >= -1e-7).all(axis=1))
                if self._bottom_filter_active():
                    heights = chunk.vertices[faces[inside], 2]
                    contact_z = (heights * weights[inside]).sum(axis=1)
                    floor, ceiling = self._support_pick_bounds(material)
                    inside = inside[(contact_z >= floor) & (contact_z <= ceiling)]
                if not len(inside):
                    continue
                hit_depths = (depth[faces[inside]] * weights[inside]).sum(axis=1)
                nearest = int(hit_depths.argmax())
                if hit_depths[nearest] > best_depth:
                    best_depth = hit_depths[nearest]
                    hit = inside[nearest]
                    point = weights[hit] @ chunk.vertices[faces[hit]]
                    selected = index, tuple(map(float, point))
        return selected

    def _part_at(self, frame, position):
        """Find the nearest placement bounds along the orthographic pointer ray."""
        x, y = position.x() - frame.center[0], position.y() - frame.center[1]
        origin = frame.focus + frame.screen_offset(x, y)
        nearest_depth = -np.inf
        nearest = None
        parallel = np.abs(frame.toward) < 1e-8
        for part in filter(_placed_on_plate, self.plate.parts):
            lower = np.array((part.x(), -part.y(), 0))
            upper = lower + part.specimen.size
            if np.any(parallel & ((origin < lower) | (origin > upper))):
                continue
            spans = (np.array((lower, upper))[:, ~parallel] - origin[~parallel]) / frame.toward[~parallel]
            entry = spans.min(axis=0).max()
            exit_depth = spans.max(axis=0).min()
            if entry <= exit_depth and exit_depth > nearest_depth:
                nearest_depth, nearest = exit_depth, part
        return nearest

    def _move_placement(self, position, *, dropping=False):
        press, frame, anchor, origins, group = self._part_drag
        if any(part not in self.plate.parts for part in origins):
            self._finish_drag()
            return
        offset = frame.plate_offset(position - press)
        delta = QPointF(offset[0], -offset[1])
        if (dropping and group is None and self.rect().contains(position.toPoint())
                and self.plate.drop_part_in_group(anchor, position, origins[anchor] + delta)):
            return
        self.plate.move_parts(origins, anchor, delta, group=group)
        self._update_drag_alignment(anchor=anchor, group=group)

    def _update_drag_alignment(self, *, anchor=None, group=None, outline=()):
        if not self.plate.alignment_toggle.isChecked():
            return
        if group is None:
            moving = anchor.rect().translated(anchor.pos())
            targets = [part.rect().translated(part.pos())
                       for part in self.plate.parts if part is not anchor and _placed_on_plate(part)]
        else:
            targets_by_group = self.plate.group_alignment_bounds()
            moving = targets_by_group.pop(group, None)
            if outline:
                moving = self.plate._polygon(outline).boundingRect()
            targets = targets_by_group.values()
        self.set_alignment_lines(
            alignment_guides(moving, targets, self.current_frame().scale) if moving is not None else (),
        )

    def set_alignment_lines(self, lines):
        if lines != self._alignment_lines:
            self._alignment_lines = lines
            self._update_area_overlay()

    def _project_alignment_lines(self, frame):
        if not self._alignment_lines:
            return []
        points, _ = frame.project([(x, -y, 0) for line in self._alignment_lines for x, y in line])
        return points.reshape(-1, 2, 2).tolist()

    def select_drawn_area(self, index):
        if index != self.selected_area:
            self._area_drag = None
            self._area_preview = ()
        self.selected_area = index
        self.update()

    @staticmethod
    def _project_outline(frame, vertices):
        points, _ = frame.project([(x, y, 0) for x, y in vertices])
        return QPolygonF([QPointF(x, y) for x, y in points])

    def _area_overlay_data(self, frame):
        handles = []
        measure_at = None
        closing = False
        if self.area_mode:
            vertices = self.area_rectangle or self.area_vertices
            if not vertices and self._area_anchor is not None:
                vertices = (self._area_anchor,)
            pointer = None if self.area_rectangle else self.area_pointer
            points = [*vertices, pointer] if pointer is not None else vertices
            if not points:
                return None
            closing = pointer is not None and len(vertices) > 1
            if len(points) > 1:
                measure_at = points[2] if self.area_rectangle else points[-1]
        else:
            points = self._area_preview or self.area_outlines.get(self.selected_area)
            if not points:
                return None
            if abs(frame.toward[2]) > 0.1:
                handles = _area_corners(points)
            if handles and self._area_preview and self._area_drag.corner is not None:
                measure_at = handles[self._area_drag.corner]

        def screen(vertices):
            return frame.project([(*point, 0) for point in vertices])[0].tolist()

        measurements = None
        if measure_at is not None:
            (x0, y0), _, (x1, y1), _ = _area_corners(points)
            if x0 != x1 or y0 != y1:
                measurements = [f"{x1 - x0:.2f} x {y1 - y0:.2f} mm", *screen([measure_at])[0]]
        return {
            "points": screen(points), "handles": screen(handles) if handles else [],
            "closed": bool(self.area_rectangle) or not self.area_mode,
            "closing": closing, "markers": bool(self.area_mode), "measurements": measurements,
            "alpha": 70 if self.area_mode else 45,
            "color": C_BTN_BLUE, "background": C_BG_SOFT, "border": C_BORDER, "textColor": C_TEXT_BLUE,
        }

    def _area_handle_at(self, frame, position):
        vertices = self.area_outlines.get(self.selected_area)
        if vertices:
            corners = self._project_outline(frame, _area_corners(vertices))
            for index, point in enumerate(corners):
                delta = position - point
                if max(abs(delta.x()), abs(delta.y())) <= _AREA_HANDLE_RADIUS + 2:
                    return index
        return None

    def _area_resize_cursor(self, frame, vertices, corner):
        corners = self._project_outline(frame, _area_corners(vertices))
        diagonal = corners[corner] - corners[(corner + 2) % 4]
        dx, dy = diagonal.x(), diagonal.y()
        if abs(dy) < abs(dx) * 0.4:
            return Qt.CursorShape.SizeHorCursor
        if abs(dx) < abs(dy) * 0.4:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.SizeBDiagCursor if dx * dy > 0 else Qt.CursorShape.SizeFDiagCursor

    def _drawn_area_at(self, frame, position):
        # Prefer the selected outline when drawn areas overlap.
        indices = [self.selected_area, *reversed(self.area_outlines)]
        stroke = QPainterPathStroker()
        stroke.setWidth(10)
        for index in indices:
            vertices = self.area_outlines.get(index)
            if vertices:
                outline = QPainterPath()
                outline.addPolygon(self._project_outline(frame, vertices))
                outline.closeSubpath()
                if outline.contains(position) or stroke.createStroke(outline).contains(position):
                    return index
        return -1

    def _group_move_active(self, modifiers):
        return self.plate.group_move_toggle.isChecked() or bool(modifiers & Qt.KeyboardModifier.ControlModifier)

    def _area_target(self, frame, position, part, group_mode):
        if abs(frame.toward[2]) <= 0.1:
            return -1, None
        if part is not None and group_mode:
            return -1, None
        corner = self._area_handle_at(frame, position)
        if corner is not None:
            return self.selected_area, corner
        if part is not None:
            return -1, None
        index = self._drawn_area_at(frame, position)
        if index < 0:
            group = self.plate._drop_group_at(position, outline_tolerance=4)
            index = -1 if group is None else group
        return index, None

    def _update_hover_cursor(self, position, modifiers):
        shape = Qt.CursorShape.ArrowCursor if self.camera_locked else Qt.CursorShape.OpenHandCursor
        if self.area_mode or self.pick_support:
            shape = Qt.CursorShape.CrossCursor
        elif (self.editable and self.plate.bed is not None and (self.plate.parcels or self.plate.frames)
              and self.rect().contains(position.toPoint())):
            frame = self.current_frame()
            if abs(frame.toward[2]) > 0.1:
                part = self._part_at(frame, position)
                group_mode = self._group_move_active(modifiers)
                index, corner = self._area_target(frame, position, part, group_mode)
                if corner is not None:
                    shape = self._area_resize_cursor(frame, self.area_outlines[index], corner)
                elif index >= 0 or (part is not None and group_mode and self.plate.group_for_part(part) is not None):
                    shape = Qt.CursorShape.SizeAllCursor
        if shape != self.cursor().shape():
            self.setCursor(shape)

    def _edit_area_at_pointer(self, position):
        drag = self._area_drag
        delta = position - drag.press
        if drag.applied_shift == (0, 0) and delta.manhattanLength() < QApplication.startDragDistance():
            return (), (0, 0)
        dx, dy, _ = drag.frame.plate_offset(delta)
        corners = _area_corners(drag.vertices)
        if drag.corner is None:
            x0, y0 = corners[0]
            x, y = self.plate.snapped_xy(float(x0 + dx), float(y0 + dy))
            dx, dy = x - x0, y - y0
            return tuple((x + dx, y + dy) for x, y in drag.vertices), (dx, dy)
        x, y = corners[drag.corner]
        ax, ay = corners[(drag.corner + 2) % 4]
        target_x, target_y = self.plate.snapped_xy(float(x + dx), float(y + dy))
        sx, sy = (target_x - ax) / (x - ax), (target_y - ay) / (y - ay)
        if sx <= 0 or sy <= 0:
            return (), (0, 0)
        return tuple((ax + (px - ax) * sx, ay + (py - ay) * sy) for px, py in drag.vertices), (0, 0)

    def _move_group_outline(self, position, *, dropping=False):
        drag = self._area_drag
        edited, shift = self._edit_area_at_pointer(position)
        if not edited:
            return
        drawn = drag.index in self.area_outlines
        if drawn and not self.plate._polygon(edited).subtracted(self.plate.printable_area).isEmpty():
            if dropping:
                dx, dy = drag.applied_shift
                self.plate.translate_group(drag.index, QPointF(-dx, dy))
                self.plate.app.status.setText("Keep the entire outline inside the printable area.")
            return
        old_x, old_y = drag.applied_shift
        dx, dy = shift
        self._area_drag = replace(drag, applied_shift=shift)
        self._area_preview = edited if drawn else ()
        self.plate.translate_group(drag.index, QPointF(dx - old_x, old_y - dy))
        self._update_drag_alignment(group=drag.index, outline=self._area_preview)

    def set_area_drawing(self, mode=""):
        changed = self.area_mode != mode
        self.area_mode = mode
        self.area_vertices.clear()
        self.area_rectangle = ()
        self.area_pointer = None
        self._area_press = None
        self._area_anchor = None
        self._finish_drag()
        self._area_overlay.setGeometry(self.rect())
        if mode:
            self.setFocus()
        self.update()
        if changed:
            self.area_mode_changed.emit(mode)

    def cancel_area_drawing(self):
        if self.area_mode:
            self.set_area_drawing()
            self.area_cancelled.emit()

    def _area_point(self, position):
        frame = self.current_frame()
        first = self.area_vertices[0] if self.area_vertices else None
        if first is not None and len(self.area_vertices) >= 3:
            screen, _ = frame.project([(*first, 0)])
            if (QPointF(*screen[0]) - position).manhattanLength() <= 10:
                return first
        point = self.bed_point_at(position, frame)
        if point is None:
            return None
        return self.plate.snapped_xy(point.x(), point.y())

    @staticmethod
    def bed_point_at(position, frame):
        if abs(frame.toward[2]) < 0.1:
            return None
        offset = frame.screen_offset(position.x() - frame.center[0], position.y() - frame.center[1])
        point = frame.focus + offset
        point -= frame.toward * (point[2] / frame.toward[2])
        return QPointF(float(point[0]), float(point[1]))

    def _add_area_corner(self, position):
        point = self._area_point(position)
        if point is None:
            return
        if self.area_vertices and point == self.area_vertices[0] and len(self.area_vertices) >= 3:
            self.area_requested.emit(self.area_mode, tuple(self.area_vertices))
        elif point not in self.area_vertices:
            self.area_vertices.append(point)
        self.update()

    def _area_drag_outline(self, last):
        first = self._area_anchor
        if first is None or last is None or self.area_vertices or first[0] == last[0] or first[1] == last[1]:
            return ()
        x0, y0 = first
        x1, y1 = last
        return (x0, y0), (x1, y0), (x1, y1), (x0, y1)

    def _update_drawing_preview(self, position):
        self.area_pointer = self._area_point(position)
        self.area_rectangle = self._area_drag_outline(self.area_pointer)
        self._update_area_overlay()

    def mousePressEvent(self, event):
        button = event.button()
        if self.plate.bed is None or button not in (
            Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton,
        ):
            super().mousePressEvent(event)
            return
        if self.area_mode and button == Qt.MouseButton.LeftButton:
            self._area_press = event.position()
            self._area_anchor = self._area_point(event.position())
            self._update_drawing_preview(event.position())
            event.accept()
            return
        self.panning = button != Qt.MouseButton.LeftButton or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self.pick_support and button == Qt.MouseButton.LeftButton:
            self._pick_press = event.position()
            event.accept()
            return
        if self.editable and button == Qt.MouseButton.LeftButton and not self.panning:
            position = event.position()
            frame = self.current_frame()
            part = self._part_at(frame, position)
            group_mode = self._group_move_active(event.modifiers())
            index, corner = self._area_target(frame, position, part, group_mode)
            if index >= 0:
                self.area_selected.emit(index)
                vertices = self.area_outlines.get(index)
                if vertices is None:
                    if index in self.plate._group_interiors:
                        bounds = self.plate.group_label_bounds()[index]
                        vertices = ((bounds.left(), -bounds.bottom()),)
                    else:
                        member = next(filter(_placed_on_plate, self.plate.group_parts(index)))
                        vertices = ((member.x(), -member.y()),)
                self._area_drag = _AreaDrag(index, vertices, corner, position, frame)
                shape = (Qt.CursorShape.SizeAllCursor if corner is None
                         else self._area_resize_cursor(frame, vertices, corner))
                self.setCursor(shape)
                event.accept()
                return
            group = self.plate.group_for_part(part) if part is not None and group_mode else None
            self._selection_press = position, part, group
            if part is not None and abs(frame.toward[2]) > 0.1:
                members = self.plate.group_parts(group) if group is not None else (part,)
                self._part_drag = position, frame, part, {item: item.pos() for item in members}, group
        self.drag_point = event.position()
        self.drag_button = button
        if self._part_drag is not None or (self.panning and not self.camera_locked):
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        elif not self.camera_locked:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def mouseMoveEvent(self, event):
        if self.area_mode and self.drag_point is None:
            self._update_drawing_preview(event.position())
            event.accept()
            return
        if self._area_drag is not None:
            if self._area_drag.corner is None:
                self._move_group_outline(event.position())
            else:
                self._area_preview, _ = self._edit_area_at_pointer(event.position())
                self.set_alignment_lines(())
            self._update_area_overlay()
            event.accept()
            return
        if self._pick_press is not None and self.plate.bed is not None:
            if (event.position() - self._pick_press).manhattanLength() >= _SUPPORT_DRAG_THRESHOLD:
                self.drag_point, self._pick_press = self._pick_press, None
                self.drag_button = Qt.MouseButton.LeftButton
                self._pick_pointer = None
                self.setCursor(Qt.CursorShape.SizeAllCursor if self.panning else Qt.CursorShape.ClosedHandCursor)
        if self.drag_point is None or self.plate.bed is None:
            if self.pick_support:
                self._pick_pointer = event.position()
                self.update()
            else:
                self._update_hover_cursor(event.position(), event.modifiers())
            super().mouseMoveEvent(event)
            return
        if self._selection_press is not None:
            press, part, group = self._selection_press
            if (event.position() - press).manhattanLength() < QApplication.startDragDistance():
                event.accept()
                return
            self._selection_press = None
            if self._part_drag is not None and part in self.plate.parts:
                self.plate.select_part(part, group=group)
        if self._part_drag is not None:
            self._move_placement(event.position())
            event.accept()
            return
        delta = event.position() - self.drag_point
        self.drag_point = event.position()
        if delta.isNull():
            event.accept()
            return
        if self.panning:
            self._pan(delta.x(), delta.y())
        else:
            sensitivity = 175 / max(300, min(self.width(), self.height()))
            self._rotate(delta.x() * sensitivity, delta.y() * sensitivity)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.area_mode and event.button() == Qt.MouseButton.LeftButton:
            self.area_pointer = self._area_point(event.position())
            rectangle = self._area_drag_outline(self.area_pointer)
            press, self._area_press = self._area_press, None
            self._area_anchor = None
            self.area_rectangle = ()
            if press is not None:
                if (event.position() - press).manhattanLength() < QApplication.startDragDistance():
                    self._add_area_corner(event.position())
                elif rectangle:
                    self.area_requested.emit(self.area_mode, rectangle)
            self._update_area_overlay()
            event.accept()
            return
        if self._area_drag is not None and event.button() == Qt.MouseButton.LeftButton:
            index = self._area_drag.index
            edited, shift = (), (0, 0)
            if self._area_drag.corner is None:
                self._move_group_outline(event.position(), dropping=True)
            else:
                edited, shift = self._edit_area_at_pointer(event.position())
            self._finish_drag()
            if edited and edited != self.area_outlines.get(index):
                self.area_edited.emit(index, edited, shift)
            self._update_hover_cursor(event.position(), event.modifiers())
            self._update_area_overlay()
            event.accept()
            return
        if self._pick_press is not None and event.button() == Qt.MouseButton.LeftButton:
            press, self._pick_press = self._pick_press, None
            if self.pick_support and (event.position() - press).manhattanLength() < _SUPPORT_DRAG_THRESHOLD:
                self.support_pick_requested.emit(event.position())
            event.accept()
            return
        if event.button() == self.drag_button:
            if self._selection_press is not None:
                _, part, group = self._selection_press
                if part in self.plate.parts:
                    self.plate.select_part(part, group=group)
                else:
                    self.plate.select_part(None)
                    if self.selected_area >= 0:
                        self.area_selected.emit(-1)
            elif self._part_drag is not None:
                self._move_placement(event.position(), dropping=True)
            if self.pick_support:
                self._pick_pointer = event.position() if self.rect().contains(event.position().toPoint()) else None
            self._finish_drag()
            self._update_hover_cursor(event.position(), event.modifiers())
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        if self.area_mode:
            self._update_drawing_preview(event.position())
        elif self._area_drag is None and self.drag_point is None:
            self._update_hover_cursor(event.position(), event.modifiers())
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._pick_pointer = None
        self.area_pointer = None
        self.set_alignment_lines(())
        self.update()
        super().leaveEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_web_preview()

    def hideEvent(self, event):
        self._pick_pointer = None
        self.set_area_drawing()
        if self._web is not None:
            self._web.set_enabled(False)
        super().hideEvent(event)

    def _finish_drag(self):
        self._selection_press = None
        self._part_drag = None
        self._pick_press = None
        self._area_drag = None
        self._area_preview = ()
        self.drag_point = None
        self.drag_button = None
        self.set_alignment_lines(())
        if self.pick_support or self.area_mode:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor if self.camera_locked else Qt.CursorShape.OpenHandCursor)

    def mouseDoubleClickEvent(self, event):
        if (self.pick_support or self.area_mode or self._area_drag is not None) and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._finish_drag()
            self.reset_camera()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        delta = event.pixelDelta().y() or event.angleDelta().y() / 3
        if self.plate.bed is None or not delta:
            super().wheelEvent(event)
            return
        self._zoom_at(1.14 ** (delta / 40), event.position())
        if self.area_mode:
            self._update_drawing_preview(event.position())
        elif self._area_drag is None and self.drag_point is None:
            self._update_hover_cursor(event.position(), event.modifiers())
        event.accept()

    def _pan(self, dx, dy):
        if self.camera_locked:
            return
        self.set_support_look(False)
        frame = self._frame(self._bounds())
        self.target_offset -= frame.screen_offset(dx, dy)
        self.update()

    def _zoom_at(self, factor, position):
        if self.camera_locked:
            return
        frame = self.current_frame()
        limit = _SUPPORT_ZOOM_LIMIT if self.pick_support else _NORMAL_ZOOM_LIMIT
        zoom = min(max(limit, self.zoom), max(0.35, self.zoom * factor))
        if zoom == self.zoom:
            return
        self.set_support_look(False)
        shift = 1 - self.zoom / zoom
        self.target_offset += frame.screen_offset(
            (position.x() - frame.center[0]) * shift, (position.y() - frame.center[1]) * shift,
        )
        self.zoom = zoom
        self.update()

    def keyPressEvent(self, event):
        rotations = {
            Qt.Key.Key_Left: (-8, 0), Qt.Key.Key_Right: (8, 0),
            Qt.Key.Key_Up: (0, 8), Qt.Key.Key_Down: (0, -8),
        }
        if self.plate.bed is None:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key == Qt.Key.Key_Escape and self._area_drag is not None:
            drag = self._area_drag
            dx, dy = drag.applied_shift
            self._finish_drag()
            self.plate.translate_group(drag.index, QPointF(-dx, dy))
            self.update()
            event.accept()
            return
        if self.area_mode:
            if key == Qt.Key.Key_Escape:
                self.cancel_area_drawing()
            elif key in (Qt.Key.Key_Enter, Qt.Key.Key_Return) and len(self.area_vertices) >= 3:
                self.area_requested.emit(self.area_mode, tuple(self.area_vertices))
            elif key == Qt.Key.Key_Backspace and self.area_vertices:
                self.area_vertices.pop()
                self._update_area_overlay()
            else:
                super().keyPressEvent(event)
                return
            event.accept()
            return
        if self.editable and not self.pick_support:
            if key == Qt.Key.Key_Delete:
                self.plate.remove_selected()
                event.accept()
                return
            if key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                self.plate.select_relative(1 if key == Qt.Key.Key_PageDown else -1)
                event.accept()
                return
            if key in rotations and event.modifiers() == Qt.KeyboardModifier.NoModifier:
                dx, dy = rotations[key]
                if self.plate.nudge_selection(dx // 8, -dy // 8):
                    event.accept()
                    return
        if key in rotations:
            dx, dy = rotations[key]
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self._pan(dx * 3, -dy * 3)
            else:
                self._rotate(dx, dy)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
            self._zoom_at(1 / 1.14 if key == Qt.Key.Key_Minus else 1.14, QPointF(self.rect().center()))
        elif key == Qt.Key.Key_Home:
            self.reset_camera()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        has_content = self.plate.bed is not None and min(self.width(), self.height()) >= 80
        paint_plate_placeholder(self, self._web, has_content and not self._area_overlay.isVisible())

    def _web_plate_ready(self):
        return self._web is not None and not self._web.failed and self._web.ready_revision is not None

    def _group_labels(self, frame):
        if not self.editable:
            return []
        regions = self.plate.group_label_bounds()
        if self._area_preview and self.selected_area in regions:
            regions[self.selected_area] = self.plate._polygon(self._area_preview).boundingRect()
        labels = []
        viewport = QRectF(self.rect())
        for group, bounds in regions.items():
            if bounds.isEmpty() or group not in self.plate.group_names:
                continue
            left, right = bounds.left(), bounds.right()
            front, back = -bounds.bottom(), -bounds.top()
            outline = self._project_outline(frame, ((left, front), (right, front), (right, back), (left, back)))
            screen = outline.boundingRect()
            anchor = QPointF(screen.center().x(), screen.top())
            if viewport.contains(anchor):
                labels.append([self.plate.group_names[group], anchor.x(), anchor.y()])
        return labels

    def _project_frame_numbers(self, frame, *, flat=False):
        if not self.editable or frame.toward[2] <= 0.1:
            return []
        return [
            [frame.project([(item.x() + x, -item.y() + y, 0 if flat else item.specimen.size[2])
                            for x, y in contour])[0].tolist() for contour in item.number_faces]
            for item in self.plate.frames if item.number_faces
        ]

    def update(self, *args):
        self._schedule_web_preview()
        self._update_area_overlay()
        super().update(*args)

    def _schedule_web_preview(self):
        # Creating or showing WebEngine can dispatch native window events.
        # Do that after Qt finishes painting the plate.
        if (self.plate.bed is not None or self._web is not None) and not self._web_timer.isActive():
            self._web_timer.start(0)

    def _update_area_overlay(self, frame=None):
        visible = self.isVisible() and self.plate.bed is not None
        show_outline = not self.pick_support and (self.area_mode or self.selected_area in self.area_outlines)
        show_guides = bool(self._alignment_lines) and not self.pick_support
        has_groups = self.editable and bool(self.plate.frames or self.plate.parcels)
        show_overlay = visible and (show_outline or show_guides or has_groups)
        native = bool(show_overlay) and not self._web_plate_ready()
        self._area_overlay.setVisible(native)
        if native:
            self._area_overlay.raise_()
            self._area_overlay.update()
        if self._web is not None:
            preview = None
            if show_overlay:
                frame = frame or self.current_frame()
                preview = self._area_overlay_data(frame) if show_outline else None
                if show_guides:
                    preview = {**(preview or {}), "guides": self._project_alignment_lines(frame),
                               "guideColor": C_TEXT_BLUE}
                if has_groups:
                    preview = {**(preview or {}), "groupLabels": self._group_labels(frame),
                               "frameNumbers": self._project_frame_numbers(frame), "numberColor": C_BG_PANEL,
                               "background": C_BG_SOFT, "border": C_BORDER, "textColor": C_TEXT_BLUE}
            self._web.set_area_overlay(preview)

    def resizeEvent(self, event):
        self._area_overlay.setGeometry(self.rect())
        if self._web is not None:
            self._web.view.setGeometry(self.rect())
        self._schedule_web_preview()
        self._update_area_overlay()
        super().resizeEvent(event)

    def _sync_web_preview(self):
        if not self.isVisible() or self.plate.bed is None or min(self.width(), self.height()) < 80:
            if self._web is not None:
                self._web.set_enabled(False)
            return False
        if not self._web_checked:
            self._web_checked = True
            try:
                if plate_scheme_registered():
                    from ui_components.plate_webgl_view import PlateWebView

                    self._web = PlateWebView(self)
            except (ImportError, OSError, RuntimeError):
                logging.getLogger(__name__).exception("Could not initialize the WebGL plate renderer")
        if self._web is None or self._web.failed:
            return False
        bounds = self._bounds()
        frame = self._frame(bounds)
        parts = (*self.plate.parts, *self.plate.frames)
        drawings = self._part_drawings(parts, exact=self.exact_mesh and (self.pick_support or self.preview_resolution == 100))
        x0, y0, x1, y1 = bounds
        height = max((part.specimen.size[2] for part in filter(_placed_on_plate, parts)), default=0)
        distance = 2 * (hypot(x1 - x0, y1 - y0, height) + np.linalg.norm(self.target_offset)) + 1
        rendered = self._web.sync(drawings, self.web_bed_geometry(bounds), {
            "focus": frame.focus.tolist(), "toward": frame.toward.tolist(), "up": frame.up.tolist(),
            "scale": frame.scale, "distance": float(distance), "support": self._web_support_view(),
        })
        self._update_area_overlay(frame)
        return rendered

    def web_bed_geometry(self, bounds):
        bed = self.plate.bed
        parcels = tuple((parcel.path(), parcel.pen().color().name()) for parcel in self.plate.parcels)
        snap_step = self.plate.active_snap_step if self.editable else None
        bed_key = bed, parcels, snap_step
        if self._web_bed_key != bed_key:
            from ui_components.plate_webgl_bed import plate_bed_geometry

            self._web_bed_revision += 1
            self._web_bed = plate_bed_geometry(bed, bounds, parcels, self._web_bed_revision, snap_step=snap_step)
            self._web_bed_key = bed_key
        return self._web_bed

    @staticmethod
    def _polygon(xy):
        return QPolygonF([QPointF(x, y) for x, y in xy])

    def _part_drawings(self, parts, *, exact=False):
        drawings = []
        for index, part in enumerate(parts, 1):
            if not _placed_on_plate(part):
                continue
            color = part.brush().color()
            if part.isSelected():
                color = color.lighter(120)
            specimen = part.specimen
            previews = None if exact else self.reduced_layers.get(specimen, (specimen.preview, specimen.support_preview))
            label = (getattr(part, "number", None) or index) if index <= len(self.plate.parts) else None
            drawings.append(PlatePartDrawing(specimen, (part.x(), -part.y(), 0), color.rgba(),
                                             self.support_color.rgba(), label, previews))
        return tuple(drawings)
