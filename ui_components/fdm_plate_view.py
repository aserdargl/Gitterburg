"""Shared build plate placement in a single orbit view."""

from collections import defaultdict
from math import ceil, floor

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene, QHBoxLayout, QLabel, QStackedWidget,
    QVBoxLayout, QWidget,
)

from constants import C_BTN_BEIGE, C_BTN_BLUE, C_BTN_RED
from localization import UI_LABELS
from services.fdm_plate import FdmPlacement
from services.plate_mesh_preview import build_reduced_plate_layers
from ui_components.build_plate_orbit import BuildPlateOrbit
from ui_components.command_bar_constants import COMMAND_BUTTON_HEIGHT, COMMAND_SWITCH
from ui_components.command_button import configure_command_button
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.form_controls import with_stepper_unit
from ui_components.numeric_stepper import NumericStepper
from ui_components.plate_camera_unlock_hint import PlateCameraUnlockHint
from ui_components.printing_objects_list import printing_object_drag_id


class PlatePart(QGraphicsRectItem):
    def __init__(self, specimen, color=C_BTN_BLUE, *, number=None):
        width, depth, _ = specimen.size
        super().__init__(QRectF(0, -depth, width, depth))
        self.specimen = specimen
        self.color = color
        self.number = number
        self.positioned = False
        self.setFlag(self.GraphicsItemFlag.ItemIsSelectable)


class BuildPlateView(QWidget):
    changed = Signal()
    orientation_changed = Signal(tuple, tuple)
    group_moved = Signal(int, QPointF)
    specimen_dropped_in_group = Signal(int, int, object)

    def __init__(self, builder, *, remove_parts=None, auto_arrange=None, resin=False):
        super().__init__()
        self.app = builder.app
        self.mode = "SLA" if resin else "FDM"
        self.bed = None
        self.parts = []
        self.frames = []
        self.group_names = {}
        self.parcels = []
        self._parcel_regions = {}
        self._parcel_members = []
        self._parcel_margin = 0
        self._parcel_join_gap = 0
        self._drawn_parcels = {}
        self._group_interiors = {}
        self._selected_group = None
        self.printable_area = QPainterPath()
        self.positions = ()
        self.used = False
        self.remove_parts = remove_parts
        self.empty_message = ("Import a model or add the current model to the build plate." if resin
                              else "Import a model to the build plate.")
        self.no_bed_message = ("Select an SLA profile to open its build plate." if resin
                               else "Select a printer model to open its build plate.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 7)
        actions = QHBoxLayout()
        if auto_arrange is not None:
            self._add_button(builder, actions, "Auto Arrange", auto_arrange)
        self.snap_toggle = builder._make_fdm_action_button("Snap", C_BTN_BEIGE)
        self.snap_toggle.setObjectName("PlateSnapButton")
        configure_command_button(self.snap_toggle, width=52, role=COMMAND_SWITCH)
        self.snap_toggle.setCheckable(True)
        self.snap_toggle.setToolTip("Snap part movement and drawn corners to the placement grid.")
        self.snap_step = NumericStepper(0.01, 100, 2, 0.1)
        self.snap_step.setValue(1)
        self.snap_step.setFixedWidth(64)
        self.snap_step.setAccessibleName("Placement grid spacing in millimeters")
        self.snap_step.setToolTip("Distance between placement grid lines.")
        self.snap_step.setEnabled(False)
        self.snap_toggle.toggled.connect(self.snap_step.setEnabled)
        self.snap_toggle.toggled.connect(self._save_snap_preferences)
        self.snap_step.valueChanged.connect(self._save_snap_preferences)
        actions.addWidget(self.snap_toggle)
        actions.addWidget(with_stepper_unit(self.snap_step, "mm"))
        self.group_move_toggle = builder._make_fdm_action_button("Move Group", C_BTN_BEIGE)
        configure_command_button(self.group_move_toggle, width=100, role=COMMAND_SWITCH)
        self.group_move_toggle.setCheckable(True)
        self.group_move_toggle.setToolTip("Click or drag a specimen to select or move its entire group. Ctrl does the same.")
        actions.addWidget(self.group_move_toggle)
        self.alignment_toggle = builder._make_fdm_action_button("Guides", C_BTN_BEIGE)
        self.alignment_toggle.setObjectName("PlateAlignmentGuidesButton")
        configure_command_button(self.alignment_toggle, width=69, role=COMMAND_SWITCH)
        self.alignment_toggle.setCheckable(True)
        self.alignment_toggle.setChecked(True)
        self.alignment_toggle.setAccessibleName("Plate alignment guides")
        self.alignment_toggle.setToolTip("Show guides when moving specimens or groups near aligned edges and centers.")
        actions.addWidget(self.alignment_toggle)
        actions.addStretch()
        self.remove_button = self._add_button(builder, actions, "Remove", self.remove_selected)
        layout.addLayout(actions)
        self._add_resolution_controls()

        self.scene = QGraphicsScene(self)
        self.orbit = BuildPlateOrbit(self, exact_mesh=True, editable=True)
        self.alignment_toggle.toggled.connect(self._save_alignment_preference)
        self.orbit.setMinimumSize(180, 180)
        self.orbit.orientation_changed.connect(self.orientation_changed)
        layout.addWidget(self.orbit, 1)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self._footer_message = QStackedWidget()
        self._footer_message.addWidget(self.summary)
        self.camera_unlock_hint = PlateCameraUnlockHint()
        self._footer_message.addWidget(self.camera_unlock_hint)
        self.camera_unlock_hint.animation.finished.connect(self._hide_camera_unlock_hint)
        self.orbit.camera_lock_button.toggled.connect(
            lambda locked: None if locked else self._hide_camera_unlock_hint()
        )
        footer = QHBoxLayout()
        footer.addWidget(self.orbit.camera_lock_button, 0, Qt.AlignmentFlag.AlignBottom)
        footer.addWidget(self._footer_message, 1)
        layout.addLayout(footer)

        self.scene.selectionChanged.connect(self._refresh)
        self._refresh()

    def _add_resolution_controls(self):
        self.resolution_controls = QWidget()
        row = QHBoxLayout(self.resolution_controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        label = QLabel("Res")
        self.resolution_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.resolution_slider.setRange(10, 100)
        self.resolution_slider.setValue(100)
        self.resolution_slider.setTracking(False)
        self.resolution_slider.setMinimumWidth(64)
        self.resolution_slider.setMaximumWidth(116)
        self.resolution_slider.setAccessibleName("3D preview resolution")
        self.resolution_field = NumericStepper(10, 100, 0, 1)
        self.resolution_field.setValue(100)
        self.resolution_field.setFixedSize(62, COMMAND_BUTTON_HEIGHT)
        self.resolution_field.setAccessibleName("3D preview resolution percentage")
        for widget in (self.resolution_slider, self.resolution_field):
            widget.setToolTip("100% displays the original mesh. Lower values reduce preview detail.")
        label.setBuddy(self.resolution_field)
        row.addWidget(label)
        row.addWidget(self.resolution_slider)
        row.addWidget(with_stepper_unit(self.resolution_field, "%"))
        self.resolution_slider.sliderMoved.connect(self._show_resolution_value)
        self.resolution_slider.valueChanged.connect(self._set_resolution)
        self.resolution_field.valueChanged.connect(self._set_resolution)
        self._resolution_timer = QTimer(self)
        self._resolution_timer.setSingleShot(True)
        self._resolution_timer.timeout.connect(self._prepare_resolution_meshes)
        self._building_resolution = False
        self._resolution_settings = None
        # Printing leaves the standard mesh controls hidden in this slot.
        self.app.mesh_command_slot.addWidget(
            self.resolution_controls, 0, 0,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        )
        self.destroyed.connect(self.resolution_controls.deleteLater)
        self.app.right_preview_stack.currentChanged.connect(self._sync_resolution_visibility)
        self._sync_resolution_visibility()

    def _sync_resolution_visibility(self, *_):
        self.resolution_controls.setVisible(self.app.right_preview_stack.currentWidget() is self)

    def bind_resolution_preference(self, settings):
        self._resolution_settings = settings
        self._set_resolution(settings.value("preview_resolution", 100, int))
        with QSignalBlocker(self.snap_step), QSignalBlocker(self.snap_toggle), QSignalBlocker(self.alignment_toggle):
            self.snap_step.setValue(settings.value("placement_snap_mm", 1.0, float))
            self.snap_toggle.setChecked(settings.value("placement_snap_enabled", False, bool))
            self.alignment_toggle.setChecked(settings.value("placement_alignment_guides", True, bool))
        self.snap_step.setEnabled(self.snap_toggle.isChecked())
        if not self.alignment_toggle.isChecked():
            self.orbit.set_alignment_lines(())
        self.orbit.update()

    def _save_alignment_preference(self, enabled):
        if self._resolution_settings is not None:
            self._resolution_settings.setValue("placement_alignment_guides", enabled)
        if not enabled:
            self.orbit.set_alignment_lines(())

    def _save_snap_preferences(self, *_):
        if self._resolution_settings is not None:
            self._resolution_settings.setValue("placement_snap_enabled", self.snap_toggle.isChecked())
            self._resolution_settings.setValue("placement_snap_mm", self.snap_step.value())
        self.orbit.update()

    def _show_resolution_value(self, percent):
        with QSignalBlocker(self.resolution_field):
            self.resolution_field.setValue(percent)

    def _set_resolution(self, value):
        percent = max(10, min(int(value), 100))
        with QSignalBlocker(self.resolution_slider), QSignalBlocker(self.resolution_field):
            self.resolution_slider.setValue(percent)
            self.resolution_field.setValue(percent)
        if self.orbit.preview_resolution == percent:
            return
        self.orbit.preview_resolution = percent
        self.orbit.reduced_layers.clear()
        self.orbit.update()
        if self._resolution_settings is not None:
            self._resolution_settings.setValue("preview_resolution", percent)
        if percent < 100:
            self._resolution_timer.start(100)

    def _prepare_resolution_meshes(self):
        percent = self.orbit.preview_resolution
        if percent == 100 or self._building_resolution:
            return
        present = dict.fromkeys(part.specimen for part in self.parts)
        for specimen in self.orbit.reduced_layers.keys() - present.keys():
            del self.orbit.reduced_layers[specimen]
        missing = tuple(specimen for specimen in present if specimen not in self.orbit.reduced_layers)
        if not missing:
            return

        def build():
            return {specimen: build_reduced_plate_layers(specimen, percent) for specimen in missing}

        def done(layers):
            self._building_resolution = False
            if self.orbit.preview_resolution == percent:
                self.orbit.reduced_layers.update(layers)
                self.orbit.update()
            self._resolution_timer.start(0)

        def failed(reason):
            self._building_resolution = False
            self.app.status.setText(f"3D preview resolution: {reason}")
            if self.orbit.preview_resolution != percent:
                self._resolution_timer.start(0)

        self._building_resolution = self.app._start_background_task(
            f"{self.mode.lower()}-preview-resolution", "Updating 3D preview resolution...", build, done, failed,
        )

    @staticmethod
    def _add_button(builder, layout, text, callback):
        button = builder._make_fdm_action_button(text, C_BTN_BEIGE)
        configure_command_button(button, width=100)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def enable_object_drops(self, add_object):
        self._add_object = add_object
        for target in (self, self.orbit):
            target.setAcceptDrops(True)
            target.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            identifier = printing_object_drag_id(event)
            if identifier:
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                if event.type() == QEvent.Type.Drop:
                    position = event.position()
                    if watched is self:
                        position = self.orbit.mapFrom(self, position)
                    group = self._drop_group_at(position) if self.orbit.rect().contains(position.toPoint()) else None
                    self._add_object(identifier, group)
                return True
        return super().eventFilter(watched, event)

    def _drop_group_at(self, position, *, excluded_group=None, outline_tolerance=0):
        if self.bed is None:
            return None
        frame = self.orbit.current_frame()
        point = self.orbit.bed_point_at(position, frame)
        if point is None:
            return None
        regions = {**self._parcel_regions, **self._group_interiors}
        stroke = None
        if outline_tolerance:
            stroke = QPainterPathStroker()
            stroke.setWidth(2 * outline_tolerance / frame.scale)
            for group, _, item, _ in self._parcel_members[:len(self.frames)]:
                outline = QPainterPath()
                outline.addRect(item.sceneBoundingRect())
                regions[group] = outline
        scene_point = QPointF(point.x(), -point.y())
        for group in (self._selected_group, *reversed(regions)):
            if group != excluded_group and group in regions:
                region = regions[group]
                if region.contains(scene_point) or (stroke is not None and stroke.createStroke(region).contains(scene_point)):
                    return group
        return None

    def drop_part_in_group(self, part, pointer, position):
        group = self._drop_group_at(pointer, excluded_group=self.group_for_part(part))
        if group is None:
            return False
        position = QPointF(*self.snapped_xy(position.x(), position.y()))
        if not self._inside_group(part, group, position):
            return False
        rect = part.rect().translated(position)
        blocked = self._other_frame_footprints(group)
        blocked.extend(other.rect().translated(other.pos()) for other in self.parts
                       if other is not part and other.positioned)
        coordinates = None
        if self._fits_region(rect, self.printable_area) and not any(rect.intersects(bounds) for bounds in blocked):
            coordinates = position.x(), -position.y()
        self.specimen_dropped_in_group.emit(self.parts.index(part), group, coordinates)
        return True

    def reset_camera(self):
        self.orbit.reset_camera()

    def set_camera(self, direction, up):
        self.orbit.set_camera(direction, up)

    def request_camera(self, direction, up):
        if self.orbit.camera_locked:
            labels = UI_LABELS.get(self.app.current_language, UI_LABELS["EN"])
            self._footer_message.setCurrentWidget(self.camera_unlock_hint)
            self.camera_unlock_hint.play(labels["plate_unlock_view"])
            return False
        self.set_camera(direction, up)
        return True

    def _hide_camera_unlock_hint(self):
        self.camera_unlock_hint.animation.stop()
        self._footer_message.setCurrentWidget(self.summary)

    def hideEvent(self, event):
        self._hide_camera_unlock_hint()
        super().hideEvent(event)

    def view_orientation(self):
        _, up, direction = self.orbit.camera_axes()
        return tuple(direction), tuple(up)

    @staticmethod
    def _polygon(points):
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(x, -y) for x, y in points]))
        path.closeSubpath()
        return path

    def set_bed(self, bed):
        if self.bed == bed:
            return
        self.orbit.set_area_drawing()
        self.bed = bed
        self.printable_area = QPainterPath()
        if bed is not None:
            outline = self._polygon(bed.outline)
            self.printable_area = outline
            for area in bed.excluded:
                self.printable_area = self.printable_area.subtracted(self._polygon(area))
        for part in self.parts:
            part.setVisible(bed is not None)
            if bed is not None and not part.positioned:
                self._place(part)
        self._refresh()

    def add_specimen(self, specimen):
        self.used = True
        part = PlatePart(specimen)
        part.setVisible(self.bed is not None)
        self.parts.append(part)
        self.scene.addItem(part)
        if self.bed is not None:
            self._place(part)
            self.scene.clearSelection()
            part.setSelected(True)
        self._refresh()

    def set_plan(self, bed, entries, *, frames=(), drawn_areas=None, frame_paths=None, group_interiors=None,
                 parcel_margin=0, spacing=None, keep_framing=False, group_names=None):
        """Replace the group plan once, keeping manual coordinates supplied by its owner."""
        previous_frame = self.orbit.current_frame() if keep_framing and bed is not None and bed == self.bed else None
        with QSignalBlocker(self.scene), QSignalBlocker(self):
            self.clear()
            self.set_bed(bed)
            self.group_names = group_names or {}
            self._parcel_margin = parcel_margin
            self._parcel_join_gap = (spacing or (3, 3))[0]
            self._drawn_parcels = drawn_areas or {}
            frame_paths = frame_paths or {}
            self._group_interiors = dict(group_interiors or {})
            for frame, wall, color in frames:
                width, depth, _ = frame.specimen.size
                outline = QRectF(0, -depth, width, depth)
                path = frame_paths.get(frame.group)
                if path is None:
                    inner = outline.adjusted(wall, wall, -wall, -wall)
                    path = QPainterPath()
                    path.addRect(outline)
                    path.addRect(inner)
                    interior = QPainterPath()
                    interior.addRect(inner.translated(frame.x, -frame.y))
                    self._group_interiors[frame.group] = interior
                else:
                    path = path.translated(-frame.x, frame.y)
                item = self.scene.addPath(path, QPen(Qt.PenStyle.NoPen), QBrush(QColor(color)))
                item.specimen = frame.specimen
                footprint = frame.frame_footprint
                item.number_faces = footprint.number_faces if footprint is not None else ()
                item.setPos(frame.x, -frame.y)
                item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                item.setToolTip(frame.specimen.name)
                self.frames.append(item)
                self._parcel_members.append((frame.group, color, item, outline))
            unplaced = []
            for specimen, position, preferred, color, group, number in entries:
                part = PlatePart(specimen, color, number=number)
                self.parts.append(part)
                self._parcel_members.append((group, color, part, part.rect()))
                self.scene.addItem(part)
                part.setVisible(bed is not None)
                if position is not None:
                    x, y = position
                    part.setPos(x, -y)
                    part.positioned = self._inside_group(part, group, part.pos())
                if not part.positioned:
                    unplaced.append((group, part, preferred))
            if bed is not None:
                for group, part, preferred in unplaced:
                    self._place(part, group, spacing, preferred=preferred)
                crowded_groups = dict.fromkeys(
                    group for group, part, _ in unplaced if not part.positioned and group in self._group_interiors
                )
                for group in crowded_groups:
                    self.arrange_group(group, *(spacing or (3, 3)))
        if previous_frame is not None:
            self.orbit.restore_framing(previous_frame)
        self._refresh()

    def _refresh_parcels(self):
        self._clear_parcels()
        if self.bed is None:
            return
        # Bound each shelf separately so a wrapped group cannot surround
        # another group's specimens on the same plate.
        rows = defaultdict(dict)
        placed = []
        framed_groups = {group for group, _, _, _ in self._parcel_members[:len(self.frames)]}
        for group, color, item, footprint in self._parcel_members[len(self.frames):]:
            if not item.positioned:
                continue
            bounds = footprint.translated(item.pos())
            placed.append((group, bounds))
            if group is not None and group not in framed_groups and group not in self._drawn_parcels:
                rows[group, color].setdefault(bounds.bottom(), []).append(bounds)
        margin = self._parcel_margin
        outlines = dict(self._drawn_parcels)
        for (group, color), shelves in rows.items():
            outline = QPainterPath()
            foreign = [bounds for owner, bounds in placed if owner != group]
            blocks = []
            for footprints in shelves.values():
                shelf = []
                for bounds in sorted(footprints, key=QRectF.left):
                    if shelf and bounds.left() - shelf[-1].right() <= self._parcel_join_gap + 1e-7:
                        joined = shelf[-1].united(bounds)
                        if not any(joined.intersects(other) for other in foreign):
                            shelf[-1] = joined
                            continue
                    shelf.append(bounds)
                blocks.extend(shelf)
            for bounds in blocks:
                section = QPainterPath()
                section.addRect(bounds.adjusted(-margin, -margin, margin, margin))
                outline = outline.united(section)
            # Connect adjacent rows only through unused space between this group's parts.
            for back in blocks:
                for front in blocks:
                    gap = front.top() - back.bottom()
                    left, right = max(back.left(), front.left()), min(back.right(), front.right())
                    if 0 < gap <= self._parcel_join_gap + 1e-7 and right > left:
                        bridge = QRectF(left, back.bottom(), right - left, gap)
                        if not any(bridge.intersects(other) for other in foreign):
                            section = QPainterPath()
                            section.addRect(bridge)
                            outline = outline.united(section)
            outlines[group] = color, outline
        for group, (color, outline) in outlines.items():
            outline = outline.intersected(self.printable_area)
            self._parcel_regions[group] = outline
            pen = QPen(QColor(color), 2)
            pen.setCosmetic(True)
            parcel = QGraphicsPathItem(outline)
            parcel.setPen(pen)
            parcel.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.scene.addItem(parcel)
            self.parcels.append(parcel)

    def _clear_parcels(self):
        self._parcel_regions.clear()
        for parcel in self.parcels:
            self.scene.removeItem(parcel)
        self.parcels.clear()

    def group_label_bounds(self):
        bounds = {group: region.boundingRect() for group, region in self._parcel_regions.items()}
        for group, _, frame, _ in self._parcel_members[:len(self.frames)]:
            bounds[group] = frame.sceneBoundingRect()
        return bounds

    def _inside_group(self, part, group, position):
        interior = self._group_interiors.get(group)
        return interior is None or self._fits_region(part.rect().translated(position), interior)

    @staticmethod
    def _fits_region(rect, region):
        if region.contains(rect):
            return True
        footprint = QPainterPath()
        footprint.addRect(rect)
        return footprint.subtracted(region).isEmpty()

    def _place(self, part, group=None, spacing=None, *, preferred=None):
        interior = self._group_interiors.get(group)
        region = interior if interior is not None else self.printable_area
        part_gap, group_gap = spacing or (3, 3)
        margin = part_gap if interior is None else 0
        groups = {item: index for index, _, item, _ in self._parcel_members}
        occupied = []
        neighbors = []
        for other in self.parts:
            if other is part or not other.positioned:
                continue
            same_group = groups.get(other) == group
            gap = part_gap if same_group else group_gap
            bounds = other.rect().translated(other.pos())
            occupied.append(bounds.adjusted(-gap, -gap, gap, gap))
            if interior is None and group is not None and same_group:
                neighbors.append(bounds)
        other_frames = self._other_frame_footprints(group)
        occupied.extend(other_frames)
        width, depth, _ = part.specimen.size
        candidates = []
        for bounds in reversed(neighbors):
            candidates.extend((
                QPointF(bounds.right() + part_gap, bounds.bottom()),
                QPointF(bounds.left(), bounds.top() - part_gap),
                QPointF(bounds.left() - part_gap - width, bounds.bottom()),
                QPointF(bounds.left(), bounds.bottom() + part_gap + depth),
            ))
        if preferred is not None:
            x, y = preferred
            candidates.append(QPointF(x, -y))
        for candidate in candidates:
            rect = part.rect().translated(candidate)
            if self._fits_region(rect, region) and not any(rect.intersects(other) for other in occupied):
                part.setPos(candidate)
                part.positioned = True
                return
        position = self._packing_position(part, region, occupied, margin, exact=interior is not None)
        if position is None and interior is None and group is not None:
            position = self._packing_position(part, region, occupied, 0, exact=True)
        if position is not None:
            part.setPos(position)
            part.positioned = True
        elif preferred is not None:
            part.setPos(QPointF(x, -y))

    def _other_frame_footprints(self, group):
        return [footprint.translated(frame.pos())
                for index, _, frame, footprint in self._parcel_members[:len(self.frames)]
                if index != group]

    @staticmethod
    def _packing_position(part, region, occupied, margin, *, exact):
        """Try the front row, then scan further back around occupied footprints."""
        bounds = region.boundingRect()
        width, depth, _ = part.specimen.size
        left, front = bounds.left() + margin, bounds.bottom() - margin
        vertices = region.toFillPolygon() if exact else ()
        xs = sorted({left, *(rect.right() for rect in occupied), *(point.x() for point in vertices),
                     *(point.x() - width for point in vertices)})
        ys = sorted({front, *(rect.top() for rect in occupied), *(point.y() for point in vertices),
                     *(point.y() + depth for point in vertices)}, reverse=True)
        right, back = bounds.right() - width, bounds.top() + depth
        step = 1 if exact else 5
        for x_values, y_values in (
            ([x for x in xs if left <= x <= right], [y for y in ys if back <= y <= front]),
            (range(ceil(left), floor(right) + 1, step), range(floor(front), ceil(back) - 1, -step)),
        ):
            for y in y_values:
                for x in x_values:
                    rect = part.rect().translated(x, y)
                    if any(rect.intersects(other) for other in occupied):
                        continue
                    if exact:
                        fits = BuildPlateView._fits_region(rect, region)
                    else:
                        fits = region.contains(rect)
                    if fits:
                        return QPointF(x, y)
        return None

    def arrange_group(self, group, part_gap, group_gap, *, center=False):
        """Apply a group layout only when every member fits."""
        members = self.group_parts(group)
        if self.bed is None or not members:
            return False
        interior = self._group_interiors.get(group)
        region = self.printable_area if interior is None else interior
        if interior is not None and not interior.subtracted(self.printable_area).isEmpty():
            region = interior.intersected(self.printable_area)
        margin = part_gap if interior is None else 0
        occupied = self._other_frame_footprints(group)
        member_set = set(members)
        occupied.extend(part.rect().translated(part.pos()).adjusted(-group_gap, -group_gap, group_gap, group_gap)
                        for part in self.parts if part not in member_set and part.positioned)
        if any(part.specimen.size[2] > self.bed.height for part in members):
            return False
        layout = self._pack_group_members(members, region, occupied, margin, part_gap)
        if layout is None:
            largest_first = tuple(sorted(members, key=lambda part: part.rect().width() * part.rect().height(), reverse=True))
            if largest_first == members:
                return False
            layout = self._pack_group_members(largest_first, region, occupied, margin, part_gap)
            if layout is None:
                return False
        if center and interior is not None:
            layout = self._center_group_layout(layout, region, occupied)
        for part, position in layout:
            part.setPos(position)
            part.positioned = True
        self._refresh()
        return True

    def _pack_group_members(self, members, region, blockers, margin, part_gap):
        occupied = list(blockers)
        layout = []
        for part in members:
            position = self._packing_position(part, region, occupied, margin, exact=True)
            if position is None:
                return None
            layout.append((part, position))
            occupied.append(part.rect().translated(position).adjusted(-part_gap, -part_gap, part_gap, part_gap))
        return layout

    @staticmethod
    def _center_group_layout(layout, region, occupied):
        bounds = QRectF()
        for part, position in layout:
            bounds = bounds.united(part.rect().translated(position))
        shift = region.boundingRect().center() - bounds.center()
        centered = []
        for part, position in layout:
            shifted = position + shift
            rect = part.rect().translated(shifted)
            if not BuildPlateView._fits_region(rect, region) or any(rect.intersects(blocker) for blocker in occupied):
                return layout
            centered.append((part, shifted))
        return centered

    def remove_selected(self):
        if self.remove_parts is not None:
            self.remove_parts([index for index, part in enumerate(self.parts) if part.isSelected()])
            return
        for part in self.scene.selectedItems():
            self.parts.remove(part)
            self.scene.removeItem(part)
        self._refresh()

    def select_relative(self, direction):
        placed = [part for part in self.parts if part.positioned]
        if not placed or self.bed is None:
            return
        selected = self.scene.selectedItems()
        start = placed.index(selected[0]) + direction if selected else (0 if direction > 0 else -1)
        self.select_part(placed[start % len(placed)])

    def group_for_part(self, part):
        return next((group for group, _, item, _ in self._parcel_members if item is part), None)

    def group_parts(self, group):
        return tuple(part for member_group, _, part, _ in self._parcel_members[len(self.frames):]
                     if member_group == group)

    def group_alignment_bounds(self):
        bounds = {}
        for group, _, item, footprint in self._parcel_members:
            if getattr(item, "positioned", True):
                key = item if group is None else group
                rect = footprint.translated(item.pos())
                bounds[key] = bounds[key].united(rect) if key in bounds else rect
        for group, (_, outline) in self._drawn_parcels.items():
            bounds[group] = outline.boundingRect()
        return bounds

    def select_part(self, part, *, group=None):
        self._selected_group = group
        members = self.group_parts(group) if group is not None else (() if part is None else (part,))
        with QSignalBlocker(self.scene):
            self.scene.clearSelection()
            for member in members:
                member.setSelected(True)
        self._refresh()

    @property
    def active_snap_step(self):
        return self.snap_step.value() if self.snap_toggle.isChecked() else None

    def snapped_xy(self, x, y):
        step = self.active_snap_step
        if step is not None:
            return round(x / step) * step, round(y / step) * step
        return x, y

    def move_parts(self, origins, anchor, delta, *, group=None):
        if self.snap_toggle.isChecked():
            target = origins[anchor] + delta
            delta = QPointF(*self.snapped_xy(target.x(), target.y())) - origins[anchor]
        self._translate_parts(origins, anchor, delta, group)

    def _translate_parts(self, origins, anchor, delta, group):
        shift = origins[anchor] + delta - anchor.pos()
        if shift.isNull():
            return
        if group is not None:
            self.translate_group(group, shift)
            return
        if any(not self._inside_group(part, self.group_for_part(part), origin + delta)
               for part, origin in origins.items()):
            self.app.status.setText("Keep the specimen inside its group boundary.")
            return
        for part, origin in origins.items():
            part.setPos(origin + delta)
            part.positioned = True
        self._refresh()

    def translate_group(self, group, shift):
        if shift.isNull():
            return
        for part in self.group_parts(group):
            part.setPos(part.pos() + shift)
        if group in self._group_interiors:
            self._group_interiors[group] = self._group_interiors[group].translated(shift)
        for member_group, _, frame, _ in self._parcel_members[:len(self.frames)]:
            if member_group == group:
                frame.setPos(frame.pos() + shift)
        if group in self._drawn_parcels:
            color, outline = self._drawn_parcels[group]
            self._drawn_parcels[group] = color, outline.translated(shift)
        self.group_moved.emit(group, shift)
        self._refresh()

    def nudge_selection(self, x, y):
        selected = self.scene.selectedItems()
        if not selected:
            return False
        delta = QPointF(x, y)
        anchor = next(part for part in self.parts if part.isSelected())
        step = self.active_snap_step
        if step is not None:
            direction = x or y
            coordinate = anchor.x() if x else anchor.y()
            next_line = floor(round(direction * coordinate / step, 10)) + 1
            delta *= next_line * step - direction * coordinate
        # Move only along the requested axis, even if the other axis is off the snap grid.
        self._translate_parts({part: part.pos() for part in selected}, anchor, delta, self._selected_group)
        return True

    def clear(self):
        self.used = False
        self.group_names.clear()
        self._selected_group = None
        self._clear_parcels()
        self._drawn_parcels.clear()
        self._group_interiors.clear()
        self._parcel_members.clear()
        for frame in self.frames:
            self.scene.removeItem(frame)
        self.frames.clear()
        for part in self.parts[:]:
            self.parts.remove(part)
            self.scene.removeItem(part)
        self._refresh()

    def _refresh(self):
        self._refresh_parcels()
        self.orbit.camera_lock_button.setEnabled(self.bed is not None or self.orbit.camera_locked)
        selected = self.scene.selectedItems()
        self.remove_button.setEnabled(bool(selected))
        self.positions = tuple(FdmPlacement(part.specimen, part.x(), -part.y()) for part in self.parts)
        if self.bed is None:
            self.problem = self.no_bed_message
        elif not self.parts and not self.frames:
            self.problem = self.empty_message
        else:
            unplaced = next((part for part in self.parts if not part.positioned), None)
            self.problem = ""
            if unplaced is not None:
                group = self.group_for_part(unplaced)
                location = "inside its group boundary" if group in self._group_interiors else "on the build plate"
                self.problem = f"No room for {unplaced.specimen.name} {location}."

        for part in self.parts:
            part.setVisible(self.bed is not None and part.positioned)
            rect = part.rect().translated(part.pos())
            valid = (self.bed is not None and part.positioned and self._fits_region(rect, self.printable_area)
                     and part.specimen.size[2] <= self.bed.height)
            if valid:
                valid = not any(rect.intersects(other.rect().translated(other.pos()))
                                for other in self.parts if other is not part and other.positioned)
            color = QColor(part.color if valid else C_BTN_RED)
            pen = QPen(color.darker(155) if part.isSelected() else color)
            pen.setWidth(2 if part.isSelected() else 1)
            pen.setCosmetic(True)
            part.setPen(pen)
            part.setBrush(QBrush(color))
            if not valid and self.bed is not None and not self.problem:
                self.problem = f"Move {part.specimen.name} inside the printable area and clear of other parts."
                if part.specimen.size[2] > self.bed.height:
                    self.problem = f"{part.specimen.name} exceeds the printer's build height."
        if self.problem:
            self.summary.setText(self.problem)
        elif selected:
            part = selected[0]
            self.summary.setText(f"{part.specimen.name}   |   X {part.x():.2f} mm   Y {-part.y():.2f} mm")
        else:
            self.summary.setText(f"{len(self.parts) + len(self.frames)} part(s) on the build plate")
        self.orbit.update()
        if self.orbit.exact_mesh and self.orbit.preview_resolution < 100:
            self._resolution_timer.start(100)
        self.changed.emit()
