"""Inspector for grouping specimens and checking their build plate placement."""

from dataclasses import replace
from math import floor
from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QRectF, QSignalBlocker, QSize, QTimer, Signal, Qt
from PySide6.QtGui import QColor, QDrag, QKeySequence, QPainterPath, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPushButton,
    QStyle, QStyledItemDelegate, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from constants import C_BORDER, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from localization import UI_LABELS
from services.file_dialog_history import get_open_file_names
from services.plate_frame_number import FRAME_NUMBER_CORNERS, FrameNumber
from services.sla_plate import (
    SlaBed, SlaFrameSize, SlaPlacement, arrange_framed_sla_plate, capture_specimen,
    drawn_frame, plate_area_section, sla_bed, support_sla_specimen,
)
from ui_components.button_styles import menu_popup_style
from ui_components.command_bar_constants import (
    COMMAND_BUTTON_SMALL_WIDTH, COMMAND_DESTRUCTIVE, COMMAND_NEUTRAL, COMMAND_SWITCH,
)
from ui_components.command_button import configure_command_button
from ui_components.fdm_plate_view import BuildPlateView
from ui_components.form_controls import with_stepper_unit
from ui_components.icon_button_constants import IconName
from ui_components.icon_catalog import load_icon
from ui_components.inspector_control_heights import KEEP_CONTROL_HEIGHT
from ui_components.message_dialogs import show_warning_box
from ui_components.numeric_stepper import NumericStepper
from ui_components.printing_objects_list import printing_object_drag_id
from ui_components.printing_section_resize import PrintingSectionTree
from ui_components.scrolling_status_label import ScrollingStatusLabel
from ui_components.status_notification_model import StatusSeverity


_SPECIMEN_ROLE = Qt.ItemDataRole.UserRole
_POSITION_ROLE = int(_SPECIMEN_ROLE) + 1
_FRAME_ROLE = _POSITION_ROLE + 1
_AREA_ROLE = _FRAME_ROLE + 1
_FRAME_POSITION_ROLE = _AREA_ROLE + 1
_SPECIMEN_INSERTION_ROLE = _FRAME_POSITION_ROLE + 1
_FRAME_NUMBER_ROLE = _SPECIMEN_INSERTION_ROLE + 1
_PRINT_FRAME_NUMBER_ROLE = _FRAME_NUMBER_ROLE + 1
_GROUP_COLORS = (C_BTN_BLUE, C_BTN_GREEN, "#8B5ABC", "#9C5200", "#12747F", "#B33E59")
PLATE_ACTION_WIDTH = 104
_GROUP_ACTION_SIZE = 18


def _group_color(index):
    if index < len(_GROUP_COLORS):
        return _GROUP_COLORS[index]
    return QColor.fromHsv((index * 137) % 360, 185, 165).name()


class _PlateNameDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        numbered_name = index.data(Qt.ItemDataRole.AccessibleTextRole)
        if numbered_name:
            option.text = numbered_name

    def createEditor(self, parent, option, index):
        if index.column() != 0:
            return None
        editor = QLineEdit(parent)
        editor.setProperty(KEEP_CONTROL_HEIGHT, True)
        editor.setAccessibleName("Specimen name" if index.data(_SPECIMEN_ROLE) is not None else "Group name")
        editor.setFrame(False)
        editor.setFont(option.font)
        editor.setStyleSheet(
            "QLineEdit { background: palette(base); border: 0; border-radius: 0; padding: 0 2px; min-height: 0; }"
        )
        return editor

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class _PlateSpecimenTree(PrintingSectionTree):
    dragged_specimen = None

    def startDrag(self, _supported_actions):
        item = self.currentItem()
        if item is None or item.data(0, _SPECIMEN_ROLE) is None:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-gitterburg-plate-specimen", b"")
        drag.setMimeData(mime)
        self.dragged_specimen = item
        try:
            drag.exec(Qt.DropAction.MoveAction)
        finally:
            self.dragged_specimen = None
            drag.deleteLater()


class SlaPlateControls(QWidget):
    plan_changed = Signal()

    def build_steps(self, builder, page, spacing_layout, *, resin=True):
        self.app = builder.app
        self.resin = resin
        self.mode = "SLA" if resin else "FDM"
        self.bed = None
        self.printer_name = ""
        self.profile = None
        self.placements = None
        self.next_group = 1
        self._next_specimen_order = 1
        self._active_new_group = None
        self._plate_revision = 0
        self.page = page
        self._items = []
        self._last_positions = ()
        self._plan_error = ""
        self._frames = ()
        self._drawn_regions = {}
        self._support_settings = None
        self._supported_specimens = {}
        self._built_contacts = {}
        self._manual_contacts = {}
        self._failed_specimens = {}
        self._pending_supports = ()
        self._support_error = ""
        self._supports_building = False
        self._support_timer = QTimer(self)
        self._support_timer.setSingleShot(True)
        self._support_timer.timeout.connect(self._build_supports)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        tools = QHBoxLayout()
        tools.setSpacing(5)
        layout.addLayout(tools)
        self._add_button(builder, tools, "Add Group", self._new_group, PLATE_ACTION_WIDTH)
        self.frame_toggle = self._add_button(builder, tools, "Frame", self._toggle_frame, PLATE_ACTION_WIDTH, COMMAND_SWITCH)
        self.frame_toggle.setCheckable(True)
        self.frame_toggle.setToolTip("Toggle the selected group's printable frame.")
        self.draw_group_button = self._add_drawing_button(
            builder, tools, "group", IconName.DRAW_AREA, "Draw Group Area",
            "Draw an outline to group all specimens fully inside it.",
        )
        self.draw_frame_button = self._add_drawing_button(
            builder, tools, "frame", IconName.DRAW_FRAME, "Draw Printable Frame",
            "Draw a frame wall that is included in the print.",
        )
        tools.addStretch()
        yield

        self.tree = _PlateSpecimenTree()
        self.tree.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.tree.viewport().installEventFilter(self)
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(("Group / Specimen", ""))
        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed,
        )
        self.tree.setItemDelegate(_PlateNameDelegate(self.tree))
        header = self.tree.header()
        header.setStyleSheet(f"QHeaderView::section {{ border-bottom: 1px solid {C_BORDER}; }}")
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(0)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(1, _GROUP_ACTION_SIZE + 2)
        self.tree.setAccessibleName(f"Ordered {self.mode} plate groups and specimens")
        self.tree.setToolTip("Double-click a name to edit it. Select a group to add specimens to it.")
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._show_specimen_menu)
        self.tree.setAlternatingRowColors(True)
        layout.addWidget(self.tree)
        actions = QHBoxLayout()
        actions.setSpacing(5)
        self.up = self._add_button(builder, actions, "Up", lambda: self._move(-1), PLATE_ACTION_WIDTH)
        self.down = self._add_button(builder, actions, "Down", lambda: self._move(1), PLATE_ACTION_WIDTH)
        self.remove = self._add_button(builder, actions, "Remove", self._remove, PLATE_ACTION_WIDTH, COMMAND_DESTRUCTIVE)
        actions.addStretch()
        layout.addLayout(actions)
        yield

        gaps = QHBoxLayout()
        gaps.setSpacing(5)
        self.specimen_gap = self._add_gap(gaps, "Part Gap", 3.0)
        gaps.addSpacing(10)
        self.group_gap = self._add_gap(gaps, "Group Gap", 6.0)
        gaps.addStretch()
        spacing_layout.addLayout(gaps)
        self.specimen_gap.setToolTip("Spacing within each group and along the plate edges.")
        self.group_gap.setToolTip("Spacing between groups. Wrapped rows use the larger gap.")
        yield
        self.frame_fields = {}
        self._area_field_rows = {}
        fields = QVBoxLayout()
        fields.setSpacing(4)
        for row in ((("x", "X"), ("y", "Y")), (("width", "Width"), ("depth", "Depth")),
                    (("wall", "Wall"), ("height", "Height"))):
            row_widget = QWidget()
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            row_widget.setLayout(line)
            self._area_field_rows[row[0][0]] = row_widget
            for key, label in row:
                field = NumericStepper(-2000 if key in {"x", "y"} else 0.1, 2000, 2, 0.1)
                field.setFixedWidth(76)
                field.setAccessibleName(f"Plate area {label.lower()} (mm)")
                if key in {"x", "y"}:
                    field.setToolTip(f"Minimum {label} coordinate of the outline. Moves the whole group.")
                caption = QLabel(label)
                caption.setMinimumWidth(42)
                caption.setBuddy(field)
                line.addWidget(caption)
                line.addWidget(with_stepper_unit(field, "mm"))
                field.valueChanged.connect(lambda _, key=key: self._change_area_field(key))
                self.frame_fields[key] = field
            line.addStretch()
            fields.addWidget(row_widget)
            yield
        self.frame_editor = QWidget()
        fields.setContentsMargins(0, 0, 0, 0)
        fields.addWidget(self._build_frame_number_controls(builder))
        self.frame_editor.setLayout(fields)
        layout.addWidget(self.frame_editor)
        yield

        self.view = BuildPlateView(
            builder, remove_parts=self._remove_parts,
            auto_arrange=self._auto_arrange, resin=resin,
        )
        self.view.enable_object_drops(self._drop_on_plate)
        self.app.right_preview_stack.addWidget(self.view)
        yield
        self.view.changed.connect(self._positions_changed)
        self.view.group_moved.connect(self._group_moved)
        self.view.specimen_dropped_in_group.connect(self._drop_specimen_in_group)
        self.view.orbit.support_pick_requested.connect(self._pick_support_point)
        self.view.orbit.area_requested.connect(self._commit_area)
        self.view.orbit.area_cancelled.connect(lambda: self.app.status.setText("Drawing canceled."))
        self.view.orbit.area_mode_changed.connect(self._sync_drawing_buttons)
        self._cancel_drawing_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self.view)
        self._cancel_drawing_shortcut.setEnabled(False)
        self._cancel_drawing_shortcut.activated.connect(self.view.orbit.cancel_area_drawing)
        self.view.orbit.area_selected.connect(self._select_plate_area)
        self.view.orbit.area_edited.connect(self._edit_plate_area)
        if resin:
            page.installEventFilter(self)
        self.summary = ScrollingStatusLabel("Select a profile to preview the plate.")
        summary_policy = self.summary.sizePolicy()
        summary_policy.setRetainSizeWhenHidden(True)
        self.summary.setSizePolicy(summary_policy)
        layout.addWidget(self.summary)

        self.tree.currentItemChanged.connect(self._sync_actions)
        self.tree.itemChanged.connect(self._refresh)
        self._fit_inspector(self.app.height())
        self.app.installEventFilter(self)
        self._sync_actions()

    def eventFilter(self, watched, event):
        event_type = event.type()
        if event_type in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop) and watched is self.tree.viewport():
            if event.source() is self.tree:
                specimen = self.tree.dragged_specimen
                target = self._item_group(self.tree.itemAt(event.position().toPoint()))
                if specimen is not None and isValid(specimen) and (
                    event_type == QEvent.Type.DragEnter or (target is not None and target is not specimen.parent())
                ):
                    event.setDropAction(Qt.DropAction.MoveAction)
                    event.accept()
                    if event_type == QEvent.Type.Drop:
                        self._move_specimen_to_group(specimen, target)
                else:
                    event.ignore()
                return True
            identifier = printing_object_drag_id(event)
            if identifier:
                item = self.tree.itemAt(event.position().toPoint())
                if item is None and event_type != QEvent.Type.DragEnter:
                    event.ignore()
                else:
                    event.setDropAction(Qt.DropAction.CopyAction)
                    event.accept()
                    if event_type == QEvent.Type.Drop:
                        self._add_library_object(identifier, self._item_group(item))
                return True
        if watched is self.app and event_type == QEvent.Type.Resize:
            self._fit_inspector(event.size().height())
        if watched is self.page and event_type in (QEvent.Type.Show, QEvent.Type.Hide):
            if event_type == QEvent.Type.Show:
                self.view.reset_camera()
            QTimer.singleShot(0, self, self._sync_view)
        return super().eventFilter(watched, event)

    def _fit_inspector(self, height):
        extra = min(30, max(0, height - self.app.minimumHeight()) // 3)
        self.tree.set_preferred_height(88 + extra)

    def _sync_view(self):
        if self.page.isVisible() and self.app.current_mode == "SLA":
            self.show_plate()
        elif self.app.right_preview_stack.currentWidget() is self.view:
            self.show_model()

    def show_plate(self, *, reset_camera=True):
        if self.resin:
            if self.app.current_mode == self.mode:
                self.app.right_preview_stack.setCurrentWidget(self.view)
        elif self.app.current_mode == self.mode:
            self.app.orca_slicer_controls.show_plate(reset_camera=reset_camera)

    def show_model(self):
        self.app.right_preview_stack.setCurrentWidget(self.app.geometry_preview_panel)

    def _add_gap(self, layout, name, default):
        field = NumericStepper(0.5, 100.0, 1, 0.5)
        field.setFixedWidth(76)
        field.setValue(default)
        field.setAccessibleName(f"{name} (mm)")
        label = QLabel(name)
        label.setBuddy(field)
        layout.addWidget(label)
        layout.addWidget(with_stepper_unit(field, "mm"))
        field.valueChanged.connect(self._refresh)
        return field

    @staticmethod
    def _add_button(builder, layout, label, callback, width, role=COMMAND_NEUTRAL):
        button = builder._make_action_button(label, C_BTN_RED if role == COMMAND_DESTRUCTIVE else C_BTN_BEIGE)
        configure_command_button(button, width=width, role=role)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _add_drawing_button(self, builder, layout, mode, icon, name, tooltip):
        button = builder._make_action_button("", C_BTN_BEIGE)
        button.setAccessibleName(name)
        button.setToolTip(tooltip)
        button.setIcon(load_icon(icon))
        button.setIconSize(QSize(16, 16))
        button.setCheckable(True)
        button.setProperty("commandFixedSlot", True)
        configure_command_button(button, width=COMMAND_BUTTON_SMALL_WIDTH, role=COMMAND_SWITCH)
        button.clicked.connect(lambda: self._toggle_drawing(mode))
        layout.addWidget(button)
        return button

    def set_profile(self, profile):
        self.profile = profile
        self._refresh()

    def set_bed(self, name, bed):
        if (name, bed) != (self.printer_name, self.bed):
            self.printer_name, self.bed = name, bed
            self._refresh()

    def clear(self):
        self._plate_revision += 1
        self.view.orbit.set_area_drawing()
        with QSignalBlocker(self.tree):
            self.tree.clear()
        self.next_group = 1
        self._next_specimen_order = 1
        self._sync_actions()
        self._refresh()

    def add_specimen(self, specimen):
        self._append(self._group(), [specimen])

    def spacing_defaults(self, settings):
        values = {}
        for key, field in self.spacing_fields().items():
            with QSignalBlocker(field):
                field.setValue(settings.value(key, field.value(), float))
            values[key] = field.value()
        return values

    def spacing_fields(self):
        return {"part_gap": self.specimen_gap, "group_gap": self.group_gap}

    def has_specimens(self):
        for index in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(index)
            if (group.data(0, _SPECIMEN_ROLE) is not None or group.childCount()
                    or (group.data(0, _AREA_ROLE) and group.data(0, _FRAME_ROLE) is not None)):
                return True
        return False

    def _insert_group(self):
        item = QTreeWidgetItem([f"Group {self.next_group}"])
        item.setData(0, _FRAME_NUMBER_ROLE, FrameNumber(self.next_group))
        self.next_group += 1
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
        self.tree.addTopLevelItem(item)
        self._add_group_action(item)
        self.tree.setCurrentItem(item)
        return item

    def _new_group(self):
        item = self._insert_group()
        self._active_new_group = item
        self._refresh()
        return item

    def _add_group_action(self, group):
        if self.tree.itemWidget(group, 1) is not None:
            return
        button = QPushButton()
        button.setObjectName("PlateArrangeGroupButton")
        button.setProperty("commandFixedSlot", True)
        button.setProperty(KEEP_CONTROL_HEIGHT, True)
        button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogListView))
        button.setIconSize(QSize(14, 14))
        configure_command_button(button, width=_GROUP_ACTION_SIZE, height=_GROUP_ACTION_SIZE)
        button.clicked.connect(lambda: self._arrange_group(group))
        self.tree.setItemWidget(group, 1, button)

    def _arrange_group(self, group):
        index = self.tree.indexOfTopLevelItem(group)
        if index < 0:
            return
        if self.view.arrange_group(index, self.specimen_gap.value(), self.group_gap.value(), center=True):
            with QSignalBlocker(self.tree):
                for (member_group, item), position in zip(self._items, self.view.positions):
                    if member_group == index:
                        item.setData(0, _POSITION_ROLE, (position.x, position.y))
            self.app.status.setText(f"Arranged specimens in {group.text(0)}.")
        else:
            name = group.text(0)
            if self.app.current_language == "TR":
                title = "Grubu Düzenle"
                message = f"{name} grubundaki tüm numuneleri yerleştirmek için yeterli alan yok."
                detail = "Numuneler mevcut konumlarında kaldı."
            else:
                title = "Arrange Group"
                message = f"Not enough room to arrange all specimens in {name}."
                detail = "The specimens stayed in their current positions."
            self.app.publish_status_notification(message, StatusSeverity.WARNING)
            show_warning_box(self.app, title, message, informative_text=detail)

    def _sync_drawing_buttons(self, mode):
        self.draw_group_button.setChecked(mode == "group")
        self.draw_frame_button.setChecked(mode == "frame")
        self._cancel_drawing_shortcut.setEnabled(bool(mode))

    def _toggle_drawing(self, mode):
        orbit = self.view.orbit
        if orbit.area_mode == mode:
            orbit.cancel_area_drawing()
        else:
            self._start_drawing(mode)
        self._sync_drawing_buttons(orbit.area_mode)

    def _start_drawing(self, mode):
        if self.view.bed is None:
            return
        if self.view.orbit.pick_support:
            self.app.status.setText("Finish support picking before drawing an area.")
            return
        self.show_plate(reset_camera=False)
        if abs(self.view.orbit.camera_axes()[2][2]) < 0.1:
            self.app.status.setText("Tilt the view toward the build plate to draw an area.")
            return
        self.view.orbit.set_area_drawing(mode)
        self.app.status.setText(
            "Drag a rectangle, or click corners and close with the first corner or Enter. Backspace undoes a corner. Esc cancels."
        )

    def _commit_area(self, mode, vertices):
        try:
            outline = self._validated_outline(vertices)
            size = None
            if mode == "frame":
                size = SlaFrameSize()
                frame, _ = drawn_frame(f"Group {self.next_group}", self.tree.topLevelItemCount(),
                                       vertices, size.wall, size.height)
                width, depth, _ = frame.specimen.size
                size = replace(size, width=width, depth=depth)
            members = []
            for (_, item), placement in zip(self._items, self.view.positions):
                width, depth, _ = placement.specimen.size
                footprint = QPainterPath()
                footprint.addRect(QRectF(placement.x, -placement.y - depth, width, depth))
                if footprint.subtracted(outline).isEmpty():
                    members.append(item)
            if mode == "group" and not members:
                raise ValueError("Draw around the full footprint of at least one specimen.")
        except ValueError as error:
            self.app.status.setText(str(error))
            return

        self.view.orbit.set_area_drawing()
        with QSignalBlocker(self.tree):
            for (_, item), placement in zip(self._items, self.view.positions):
                item.setData(0, _POSITION_ROLE, (placement.x, placement.y))
            group = self._insert_group()
            group.setData(0, _AREA_ROLE, vertices)
            group.setData(0, _FRAME_ROLE, size)
            for item in members:
                parent, index = self._siblings(item)
                parent.takeChild(index)
                group.addChild(item)
            group.setExpanded(True)
        self._refresh(keep_framing=True)
        message = f"Added {group.text(0)} with {len(members)} specimen(s)."
        self.app.status.setText(self._plan_error or self._frame_problem() or message)

    def _validated_outline(self, vertices):
        plate_area_section(vertices)
        outline = self.view._polygon(vertices)
        if not outline.subtracted(self.view.printable_area).isEmpty():
            raise ValueError("Keep the entire outline inside the printable area.")
        return outline

    def _group(self):
        return self._item_group(self.tree.currentItem())

    @staticmethod
    def _item_group(item):
        if item is None:
            return None
        return item.parent() if item.data(0, _SPECIMEN_ROLE) is not None else item

    def _show_specimen_menu(self, position):
        item = self.tree.itemAt(position)
        if item is None or item.data(0, _SPECIMEN_ROLE) is None:
            return
        self.tree.setCurrentItem(item)
        menu = QMenu(self.tree)
        menu.setStyleSheet(menu_popup_style())
        menu.aboutToHide.connect(menu.deleteLater)
        title = "Gruba ekle" if self.app.current_language == "TR" else "Add to Group"
        group_menu = QMenu(title, menu)
        current_group = item.parent()
        for row in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(row)
            if group is not current_group and group.data(0, _SPECIMEN_ROLE) is None:
                label = group.text(0).replace("&", "&&")
                action = group_menu.addAction(label)
                action.triggered.connect(lambda checked, group=group: self._move_specimen_to_group(item, group))
        if group_menu.actions():
            menu.addMenu(group_menu)
        else:
            menu.addAction(title).setEnabled(False)
        menu.popup(self.tree.viewport().mapToGlobal(position))

    def _drop_specimen_in_group(self, index, group, position):
        item = self._items[index][1]
        self._move_specimen_to_group(item, self.tree.topLevelItem(group), position=position)
        part = next(part for (_, row), part in zip(self._items, self.view.parts) if row is item)
        self.view.select_part(part)

    def _move_specimen_to_group(self, item, group, *, position=None):
        if not all(isValid(row) and row.treeWidget() is self.tree for row in (item, group)):
            return
        existing_positions = self._positioned_specimens()
        existing_positions.pop(item, None)
        with QSignalBlocker(self.tree):
            parent, index = self._siblings(item)
            parent.takeChild(index)
            item.setData(0, _POSITION_ROLE, position)
            group.addChild(item)
            group.setExpanded(True)
            self.tree.setCurrentItem(item)
        self._refresh(keep_framing=True, existing_positions=existing_positions)
        placement_problem = self.view.problem if self.view.bed is not None else ""
        self.app.status.setText(self._plan_error or placement_problem or self._frame_problem() or
                                f"Moved {item.text(0)} to {group.text(0)}.")

    def _add_files(self):
        from services.import_geometry import load_imported_geometry

        filenames = get_open_file_names(
            self.app, "Add Specimens to SLA Plate", "", "Mesh files (*.stl *.obj *.ply)",
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not filenames:
            return

        def load(cancel):
            from services.task_cancellation import raise_if_task_cancelled

            specimens = []
            for filename in filenames:
                raise_if_task_cancelled(cancel)
                try:
                    geometry = load_imported_geometry(filename)
                    specimens.append(capture_specimen(Path(filename).stem, None, geometry.mesh, cancel))
                except (ValueError, OSError) as error:
                    raise ValueError(f"{Path(filename).name}: {error}") from error
            return specimens

        self._load_specimens(load)

    def add_current_model(self):
        model, mesh = self.app.current_model, self.app.current_mesh
        if getattr(self.app, "current_model_is_visual_preview", False) or (model is None and mesh is None):
            self.app.status.setText(f"Generate a full model or open a mesh before adding it to the {self.mode} plate.")
            return
        imported = getattr(self.app, "imported_geometry", None)
        name = getattr(model, "title", None)
        if model is None and getattr(imported, "mesh", None) is mesh:
            name = Path(imported.name).stem
        self._load_specimens(lambda cancel: [capture_specimen(name or "Current Model", model, mesh, cancel)])

    def _drop_on_plate(self, identifier, group_index):
        # A new group has no outline to hit until it receives its first specimen.
        group = self.tree.topLevelItem(group_index) if group_index is not None else self._active_new_group
        self._add_library_object(identifier, group)

    def add_library_object(self, identifier):
        self._add_library_object(identifier, self._group())

    def _add_library_object(self, identifier, group):
        revision = self._plate_revision
        self.app.prepare_library_plate_specimen(
            identifier, lambda specimen: self._append(group, [specimen], revision=revision),
        )

    def _load_specimens(self, load):
        group = self._group()
        revision = self._plate_revision
        self.app._start_background_task(
            f"{self.mode.lower()}-plate-add", f"Adding specimens to the {self.mode} plate...", load,
            lambda specimens: self._append(group, specimens, revision=revision),
            lambda reason: self.app._report_error(self.mode + " specimen error: {reason}", f"{self.mode} Plate", "Could not add specimens.", reason),
            (self,), cancellable=True,
        )

    def _append(self, group, specimens, *, revision=None):
        if revision is not None and revision != self._plate_revision:
            return
        root = self.tree.invisibleRootItem()
        if not specimens or (group is not None and not any(
            root.child(index) is group for index in range(root.childCount())
        )):
            return
        existing_positions = self._positioned_specimens()
        parent = group if group is not None else root
        for specimen in specimens:
            item = QTreeWidgetItem([specimen.name])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            item.setData(0, _SPECIMEN_ROLE, specimen)
            item.setData(0, _SPECIMEN_INSERTION_ROLE, self._next_specimen_order)
            self._next_specimen_order += 1
            parent.addChild(item)
        if group is not None:
            group.setExpanded(True)
        self.tree.setCurrentItem(item)
        self._refresh(existing_positions=existing_positions)
        self.show_plate()
        placement_problem = self.view.problem if self.view.bed is not None else ""
        destination = group.text(0) if group is not None else "the build plate"
        self.app.status.setText(self._plan_error or placement_problem or self._frame_problem() or
                                f"Added {len(specimens)} specimen(s) to {destination}.")

    def _siblings(self, item):
        parent = item.parent() or self.tree.invisibleRootItem()
        return parent, parent.indexOfChild(item)

    def _positioned_specimens(self):
        return {item: (part.x(), -part.y())
                for (_, item), part in zip(self._items, self.view.parts) if part.positioned}

    def _sync_actions(self, *_):
        item = self.tree.currentItem()
        parent, index = self._siblings(item) if item is not None else (self.tree.invisibleRootItem(), -1)
        self.up.setEnabled(index > 0)
        self.down.setEnabled(0 <= index < parent.childCount() - 1)
        self.remove.setEnabled(index >= 0)
        group = self._item_group(item)
        if group is not self._active_new_group:
            self._active_new_group = None
        size = group.data(0, _FRAME_ROLE) if group is not None else None
        self.frame_toggle.setEnabled(group is not None)
        self.frame_toggle.setChecked(size is not None)
        self.draw_group_button.setEnabled(self.view.bed is not None)
        self.draw_frame_button.setEnabled(self.view.bed is not None)
        for row in range(self.tree.topLevelItemCount()):
            header = self.tree.topLevelItem(row)
            button = self.tree.itemWidget(header, 1)
            if button is not None:
                label = f"Arrange specimens in {header.text(0)}"
                button.setAccessibleName(label)
                button.setToolTip(label)
                button.setEnabled(self.view.bed is not None and header.childCount() > 0)
        vertices = group.data(0, _AREA_ROLE) if group is not None else None
        self.view.orbit.select_drawn_area(self.tree.indexOfTopLevelItem(group) if vertices else -1)
        self.frame_editor.setVisible(bool(vertices) or size is not None)
        self._area_field_rows["x"].setVisible(bool(vertices))
        self._area_field_rows["wall"].setVisible(size is not None)
        self._sync_frame_number_controls(group if size is not None else None)
        if vertices:
            self._sync_area_fields(vertices)
        if size is not None:
            frame = next((frame for frame in self._frames
                          if frame.group == self.tree.indexOfTopLevelItem(group)), None)
            if size.auto_fit and frame is not None:
                width, depth = (frame.frame_footprint.base_size if frame.frame_footprint is not None
                                else frame.specimen.size[:2])
                size = replace(size, width=width, depth=depth)
            for key in ("wall", "height") if vertices else ("width", "depth", "wall", "height"):
                field = self.frame_fields[key]
                with QSignalBlocker(field):
                    field.setValue(getattr(size, key))

    def _build_frame_number_controls(self, builder):
        self.frame_number_panel = QWidget()
        layout = QVBoxLayout(self.frame_number_panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.print_frame_number = QCheckBox()
        self.print_frame_number.toggled.connect(self._change_frame_number)
        layout.addWidget(self.print_frame_number)
        row = QHBoxLayout()
        self._frame_corner_label = QLabel()
        self._frame_corner_label.setMinimumWidth(124)
        self.frame_number_corner = builder._make_combo([])
        self.frame_number_corner.setFixedWidth(144)
        for corner in FRAME_NUMBER_CORNERS:
            self.frame_number_corner.addItem("", corner)
        self._frame_corner_label.setBuddy(self.frame_number_corner)
        row.addWidget(self._frame_corner_label)
        row.addWidget(self.frame_number_corner)
        row.addStretch()
        layout.addLayout(row)
        self.frame_number_corner.currentIndexChanged.connect(self._change_frame_number)
        self.frame_number_fields = {}
        self._frame_number_labels = {}
        for key, low, high in (("size", 2, 30), ("stroke", 0.15, 10), ("relief", 0.1, 10)):
            row = QHBoxLayout()
            label = QLabel()
            label.setMinimumWidth(124)
            field = NumericStepper(low, high, 2, 0.05)
            field.setFixedWidth(76)
            label.setBuddy(field)
            field.valueChanged.connect(self._change_frame_number)
            row.addWidget(label)
            row.addWidget(with_stepper_unit(field, "mm"))
            row.addStretch()
            layout.addLayout(row)
            self.frame_number_fields[key] = field
            self._frame_number_labels[key] = label
        self.set_frame_number_language(UI_LABELS[self.app.current_language])
        return self.frame_number_panel

    def set_frame_number_language(self, labels):
        self.print_frame_number.setText(labels["plate_print_frame_number"])
        title = labels["plate_frame_number_corner"]
        self._frame_corner_label.setText(title)
        self.frame_number_corner.setAccessibleName(title)
        for index, corner in enumerate(FRAME_NUMBER_CORNERS):
            self.frame_number_corner.setItemText(index, labels[f"plate_frame_corner_{corner}"])
        for key, label in self._frame_number_labels.items():
            title = labels[f"plate_frame_number_{key}"]
            label.setText(title)
            self.frame_number_fields[key].setAccessibleName(f"{title} (mm)")

    def _sync_frame_number_controls(self, group):
        self.frame_number_panel.setVisible(group is not None)
        if group is None:
            return
        number = group.data(0, _FRAME_NUMBER_ROLE)
        enabled = bool(group.data(0, _PRINT_FRAME_NUMBER_ROLE))
        with QSignalBlocker(self.print_frame_number):
            self.print_frame_number.setChecked(enabled)
        with QSignalBlocker(self.frame_number_corner):
            self.frame_number_corner.setCurrentIndex(self.frame_number_corner.findData(number.corner))
        self.frame_number_corner.setEnabled(enabled)
        for key, field in self.frame_number_fields.items():
            with QSignalBlocker(field):
                if key == "stroke":
                    field.setMaximum(floor(number.size * 100 / 3) / 100)
                field.setValue(getattr(number, key))
            field.setEnabled(enabled)

    def _change_frame_number(self, *_):
        group = self._group()
        if group is None or group.data(0, _FRAME_ROLE) is None:
            return
        values = {key: field.value() for key, field in self.frame_number_fields.items()}
        values["corner"] = self.frame_number_corner.currentData()
        values["stroke"] = min(values["stroke"], floor(values["size"] * 100 / 3) / 100)
        with QSignalBlocker(self.tree):
            number = group.data(0, _FRAME_NUMBER_ROLE)
            group.setData(0, _FRAME_NUMBER_ROLE, replace(number, **values))
            group.setData(0, _PRINT_FRAME_NUMBER_ROLE, self.print_frame_number.isChecked())
        self._refresh(keep_framing=True)

    def _sync_area_fields(self, vertices):
        bounds = self.view._polygon(vertices).boundingRect()
        for key, value in (("x", bounds.left()), ("y", -bounds.bottom()),
                           ("width", bounds.width()), ("depth", bounds.height())):
            field = self.frame_fields[key]
            with QSignalBlocker(field):
                field.setValue(value)

    def _toggle_frame(self, enabled):
        group = self._group()
        if group is None:
            return
        vertices = group.data(0, _AREA_ROLE)
        size = None
        if enabled:
            if vertices:
                xs, ys = zip(*vertices)
                size = SlaFrameSize(width=max(xs) - min(xs), depth=max(ys) - min(ys))
            else:
                size = SlaFrameSize(auto_fit=True)
        self._set_frame_size(size)

    def _change_area_field(self, key):
        group = self._group()
        if group is None:
            return
        size = group.data(0, _FRAME_ROLE)
        vertices = group.data(0, _AREA_ROLE)
        if vertices and key in {"x", "y", "width", "depth"}:
            self._edit_drawn_area(group, vertices, key, self.frame_fields[key].value())
            return
        values = {key: self.frame_fields[key].value() for key in ("width", "depth", "wall", "height")}
        self._set_frame_size(SlaFrameSize(**values, auto_fit=size.auto_fit and key in {"wall", "height"}))

    def _edit_drawn_area(self, group, vertices, key, value):
        bounds = self.view._polygon(vertices).boundingRect()
        x0, y0 = bounds.left(), -bounds.bottom()
        dx = value - x0 if key == "x" else 0
        dy = value - y0 if key == "y" else 0
        sx = value / bounds.width() if key == "width" else 1
        sy = value / bounds.height() if key == "depth" else 1
        edited = tuple((x0 + (x - x0) * sx + dx, y0 + (y - y0) * sy + dy) for x, y in vertices)
        self._edit_plate_area(self.tree.indexOfTopLevelItem(group), edited, (dx, dy))

    def _select_plate_area(self, index):
        self.tree.setCurrentItem(self.tree.topLevelItem(index) if index >= 0 else None)

    def _edit_plate_area(self, index, edited, shift):
        group = self.tree.topLevelItem(index)
        if group is None or not group.data(0, _AREA_ROLE):
            return
        size = group.data(0, _FRAME_ROLE)
        dx, dy = shift
        try:
            self._validated_outline(edited)
            if size is not None:
                frame, _ = drawn_frame(group.text(0), index, edited, size.wall, size.height)
                width, depth, _ = frame.specimen.size
                size = replace(size, width=width, depth=depth)
        except ValueError as error:
            self._sync_area_fields(group.data(0, _AREA_ROLE))
            self.app.status.setText(str(error))
            return
        with QSignalBlocker(self.tree):
            group.setData(0, _AREA_ROLE, edited)
            group.setData(0, _FRAME_ROLE, size)
            if dx or dy:
                for (member_group, item), position in zip(self._items, self.view.positions):
                    if member_group == index:
                        item.setData(0, _POSITION_ROLE, (position.x + dx, position.y + dy))
        self._refresh(keep_framing=True)
        self.app.status.setText(self._plan_error or self._frame_problem() or f"Updated {group.text(0)}.")

    def _set_frame_size(self, size):
        group = self._group()
        with QSignalBlocker(self.tree):
            group.setData(0, _FRAME_ROLE, size)
            if not group.data(0, _AREA_ROLE):
                group.setData(0, _FRAME_POSITION_ROLE, None)
                for index in range(group.childCount()):
                    group.child(index).setData(0, _POSITION_ROLE, None)
        self._refresh(keep_framing=bool(group.data(0, _AREA_ROLE)))

    def _move(self, offset):
        item = self.tree.currentItem()
        if item is None:
            return
        parent, index = self._siblings(item)
        if 0 <= index + offset < parent.childCount():
            expanded = item.isExpanded()
            parent.insertChild(index + offset, parent.takeChild(index))
            if self._item_group(item) is item:
                self._add_group_action(item)
            item.setExpanded(expanded)
            self.tree.setCurrentItem(item)
            self._sync_actions()
            self._refresh()

    def _remove(self):
        item = self.tree.currentItem()
        if item is not None:
            parent, index = self._siblings(item)
            parent.takeChild(index)
            self._sync_actions()
            self._refresh()

    def _remove_parts(self, indices):
        if not indices:
            return
        for index in reversed(indices):
            item = self._items[index][1]
            parent, row = self._siblings(item)
            parent.takeChild(row)
        self._sync_actions()
        self._refresh()

    def _auto_arrange(self):
        with QSignalBlocker(self.tree):
            for index in range(self.tree.topLevelItemCount()):
                group = self.tree.topLevelItem(index)
                if group.data(0, _SPECIMEN_ROLE) is not None:
                    group.setData(0, _POSITION_ROLE, None)
                    continue
                if not group.data(0, _AREA_ROLE):
                    group.setData(0, _FRAME_POSITION_ROLE, None)
                    for member in range(group.childCount()):
                        group.child(member).setData(0, _POSITION_ROLE, None)
        self._refresh()

    def set_support_look(self, enabled):
        orbit = self.view.orbit
        if enabled == orbit.support_look:
            return
        if enabled:
            orbit.set_area_drawing()
            self.show_plate(reset_camera=False)
            self.view.set_camera((0, 0, -1), (0, 1, 0))
            orbit.setFocus()
        orbit.set_support_look(enabled)

    def set_support_picking(self, enabled):
        orbit = self.view.orbit
        if enabled:
            orbit.set_area_drawing()
        orbit.pick_support = enabled
        orbit.update()
        orbit.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.OpenHandCursor)
        if enabled:
            self.show_plate(reset_camera=False)
            if not self.resin and orbit.elevation >= 0:
                self.view.set_camera((0, 0, -1), (0, 1, 0))
            orbit.setFocus()
            self.app.status.setText("Click the surface from below to add a support. Click a support marker to remove it.")

    def _pick_support_point(self, position):
        if self._support_settings is None or self.view.orbit.elevation >= 0:
            self.app.status.setText("View the plate from below to pick a support point.")
            return
        specimens = [item.data(0, _SPECIMEN_ROLE) for _, item in self._items]
        match = self.view.orbit.pick_specimen_point(position, specimens)
        if match is None:
            message = ("Use Look to see the support band, adjust its height, or turn off Lowest Surface Only."
                       if self.view.orbit.lowest_surface_only else "Click a specimen surface to select a support point.")
            self.app.status.setText(message)
            return
        index, point = match
        specimen = specimens[index]
        contacts = self._manual_contacts.get(specimen, ())
        removing = point in contacts
        self._manual_contacts[specimen] = (
            tuple(contact for contact in contacts if contact != point) if removing else (*contacts, point)
        )
        self._apply_support_contacts(specimens, (specimen,))
        action = "Removed" if removing else "Selected"
        self.app.status.setText(f"{action} a support point on {specimen.name}.")

    def add_supports_to_surface_islands(self):
        orbit = self.view.orbit
        if self._support_settings is None or not orbit.lowest_surface_only:
            return
        changed = set()
        added = 0
        contacts_by_specimen = {}
        for specimen, point in orbit.support_island_contacts(self._support_settings.spacing):
            if specimen not in contacts_by_specimen:
                contacts_by_specimen[specimen] = dict.fromkeys(self._manual_contacts.get(specimen, ()))
            contacts = contacts_by_specimen[specimen]
            if point not in contacts:
                contacts[point] = None
                changed.add(specimen)
                added += 1
        if changed:
            for specimen in changed:
                self._manual_contacts[specimen] = tuple(contacts_by_specimen[specimen])
            specimens = [item.data(0, _SPECIMEN_ROLE) for _, item in self._items]
            self._apply_support_contacts(specimens, changed)
        message = (f"Selected {added} support point(s) on the lowest surfaces." if added
                   else "No new support points at this height.")
        self.app.status.setText(message)

    def _apply_support_contacts(self, specimens, changed):
        for specimen in changed:
            self._failed_specimens.pop(specimen, None)
        self._support_error = ""
        self.view.orbit.set_pick_geometry(specimens, self._manual_contacts)
        self._queue_support_updates(specimens)
        self._update_placements()

    def set_support_settings(self, settings):
        if self._support_settings != settings:
            self._support_settings = settings
            self._supported_specimens.clear()
            self._built_contacts.clear()
            self._failed_specimens.clear()
            self._support_error = ""
            self._refresh()

    def _build_supports(self):
        settings = self._support_settings
        if settings is None or not self._pending_supports or self._supports_building:
            return
        pending = self._pending_supports
        contacts = {specimen: self._manual_contacts.get(specimen, ()) for specimen in pending}

        def build():
            results, errors = {}, {}
            for specimen, points in contacts.items():
                try:
                    results[specimen] = support_sla_specimen(specimen, settings, contact_points=points)
                except ValueError as error:
                    errors[specimen] = f"{specimen.name}: {error}"
            return results, errors

        def done(outcome):
            self._supports_building = False
            if self._support_settings == settings:
                results, errors = outcome
                for specimen, points in contacts.items():
                    if points != self._manual_contacts.get(specimen, ()):
                        continue
                    if specimen in results:
                        self._supported_specimens[specimen] = results[specimen]
                        self._built_contacts[specimen] = points
                    else:
                        self._failed_specimens[specimen] = errors[specimen]
            self._refresh(keep_framing=True)
            if self._support_settings == settings and not self._pending_supports and not self._failed_specimens:
                self.app.status.setText(f"Supports added to {len(self._supported_specimens)} {self.mode} specimens.")

        def failed(reason):
            self._supports_building = False
            if self._support_settings != settings or self._pending_supports != pending:
                self._refresh()
                return
            self._support_error = str(reason)
            self._update_placements()
            self.app.status.setText(self._support_error)

        self._supports_building = self.app._start_background_task(
            f"{self.mode.lower()}-plate-supports", "Building specimen supports...", build, done, failed,
            (self,),
        )

    def _queue_support_updates(self, specimens):
        pending = ()
        if self._support_settings is not None:
            pending = tuple(
                specimen for specimen in dict.fromkeys(specimens)
                if specimen not in self._failed_specimens
                and self._built_contacts.get(specimen) != self._manual_contacts.get(specimen, ())
            )
        if pending != self._pending_supports:
            self._support_error = ""
        self._pending_supports = pending
        if pending and not self._support_error and not self._supports_building:
            self._support_timer.start(250)

    def _refresh(self, *_, keep_framing=False, existing_positions=None):
        groups = {}
        colors = {None: C_BTN_BLUE}
        existing_positions = existing_positions or {}
        drawn_areas = {}
        originals = {}
        specimens = []
        self._items = []
        for index in range(self.tree.topLevelItemCount()):
            row = self.tree.topLevelItem(index)
            if row.data(0, _SPECIMEN_ROLE) is not None:
                group = None
                items = (row,)
                members = groups.setdefault(None, ("", [], None))[1]
            else:
                group = index
                colors[group] = _group_color(len(colors) - 1)
                with QSignalBlocker(self.tree):
                    row.setForeground(0, QColor(colors[group]))
                items = (row.child(member) for member in range(row.childCount()))
                members = []
                size = row.data(0, _FRAME_ROLE)
                if size is not None and row.data(0, _PRINT_FRAME_NUMBER_ROLE):
                    size = replace(size, number=row.data(0, _FRAME_NUMBER_ROLE))
                groups[group] = row.text(0), members, size
                vertices = row.data(0, _AREA_ROLE)
                if vertices:
                    drawn_areas[group] = vertices
            for item in items:
                specimen = item.data(0, _SPECIMEN_ROLE)
                originals[specimen] = None
                if self._support_settings is not None:
                    specimen = self._supported_specimens.get(specimen, specimen)
                name = item.text(0).strip() or specimen.name
                specimen = replace(specimen, name=name) if name != specimen.name else specimen
                members.append(specimen)
                specimens.append(specimen)
                self._items.append((group, item))
        for cache in (self._supported_specimens, self._built_contacts, self._manual_contacts, self._failed_specimens):
            for obsolete in cache.keys() - originals.keys():
                del cache[obsolete]
        self._queue_support_updates(originals)
        bed = self.bed
        automatic = {}
        frame_offsets = {}
        self._frames = ()
        self._drawn_regions = {}
        self._plan_error = ""
        group_ids = tuple(groups)
        packed_groups = [(name, [], None) if group in drawn_areas else (name, members, size)
                         for group, (name, members, size) in groups.items()]
        framed = any(size is not None and members for _, members, size in packed_groups)
        if self.profile is not None or (bed is not None and framed):
            try:
                if self.profile is not None:
                    bed = sla_bed(self.profile.bed_shape, self.profile.max_print_height)
                    packing_bed = bed
                else:
                    xs, ys = zip(*bed.outline)
                    packing_bed = SlaBed(min(xs), min(ys), max(xs), max(ys), bed.height)
                automatic_parts, packed_frames = arrange_framed_sla_plate(
                    packing_bed, packed_groups, self.specimen_gap.value(), self.group_gap.value(),
                    allow_unpacked_fixed_frames=True,
                )
                for part in automatic_parts:
                    automatic.setdefault(group_ids[part.group], []).append(part)
                automatic = {group: iter(parts) for group, parts in automatic.items()}
                frames = []
                for packed_frame in packed_frames:
                    frame = replace(packed_frame, group=group_ids[packed_frame.group])
                    position = self.tree.topLevelItem(frame.group).data(0, _FRAME_POSITION_ROLE)
                    if position is not None:
                        x, y = position
                        if frame.frame_footprint is not None:
                            dx, dy = frame.frame_footprint.base_offset
                            x, y = x - dx, y - dy
                        frame_offsets[frame.group] = x - frame.x, y - frame.y
                        frame = replace(frame, x=x, y=y)
                    frames.append(frame)
                self._frames = tuple(frames)
            except ValueError as error:
                if bed is None or framed:
                    self._plan_error = str(error)
        parcels, frame_paths, group_interiors = {}, {}, {}
        if bed is not None:
            for index, vertices in drawn_areas.items():
                name, _, size = groups[index]
                outline = self.view._polygon(vertices)
                group_interiors[index] = outline
                if size is None:
                    parcels[index] = (colors[index], outline)
                    continue
                try:
                    numbering = (size.number, bed.outline, bed.excluded) if size.number is not None else ()
                    frame, holes = drawn_frame(name, index, vertices, size.wall, size.height, *numbering)
                except ValueError as error:
                    self._plan_error = self._plan_error or str(error)
                    parcels[index] = (colors[index], outline)
                    continue
                interior = QPainterPath()
                for hole in holes:
                    interior.addPath(self.view._polygon(hole))
                self._drawn_regions[index] = outline, interior
                group_interiors[index] = interior
                frame_paths[index] = outline.subtracted(interior)
                self._frames += (frame,)
            for frame in self._frames:
                footprint = frame.frame_footprint
                if footprint is None:
                    continue
                outer, inner = (self._frame_polygon_path(polygons).translated(frame.x, -frame.y)
                                for polygons in (footprint.outer, footprint.interior))
                self._drawn_regions[frame.group] = outer, inner
                group_interiors[frame.group] = inner
                frame_paths[frame.group] = outer.subtracted(inner)
        insertion_order = sorted((item for _, item in self._items), key=lambda item: item.data(0, _SPECIMEN_INSERTION_ROLE))
        numbers = {item: number for number, item in enumerate(insertion_order, 1)}
        with QSignalBlocker(self.tree):
            for item, number in numbers.items():
                item.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"{number}. {item.text(0)}")
        entries = []
        for (group, item), specimen in zip(self._items, specimens):
            position = item.data(0, _POSITION_ROLE)
            if position is None:
                position = existing_positions.get(item)
            part = next(automatic[group], None) if group in automatic else None
            preferred = None
            if part is not None:
                dx, dy = frame_offsets.get(group, (0, 0))
                preferred = part.x + dx, part.y + dy
            entries.append((specimen, position, preferred, colors[group], group, numbers[item]))
        with QSignalBlocker(self.view):
            frames = [(frame, groups[frame.group][2].wall, colors[frame.group])
                      for frame in self._frames]
            margin = min(self.specimen_gap.value(), self.group_gap.value()) * 0.4
            self.view.set_plan(
                bed, entries,
                frames=frames, drawn_areas=parcels, frame_paths=frame_paths,
                group_interiors=group_interiors,
                parcel_margin=margin, spacing=(self.specimen_gap.value(), self.group_gap.value()),
                keep_framing=keep_framing, group_names={index: group[0] for index, group in groups.items()
                                                        if index is not None},
            )
        self._last_positions = self.view.positions
        self.view.orbit.area_outlines = drawn_areas if bed is not None else {}
        self.view.orbit.set_pick_geometry(
            (item.data(0, _SPECIMEN_ROLE) for _, item in self._items), self._manual_contacts,
        )
        self._update_placements()
        self._sync_actions()
        self.plan_changed.emit()

    def _frame_polygon_path(self, polygons):
        path = QPainterPath()
        for polygon in polygons:
            path.addPath(self.view._polygon(polygon))
        return path

    def _group_moved(self, index, shift):
        group = self.tree.topLevelItem(index)
        dx, dy = shift.x(), -shift.y()
        vertices = group.data(0, _AREA_ROLE)
        with QSignalBlocker(self.tree):
            if vertices:
                vertices = tuple((x + dx, y + dy) for x, y in vertices)
                group.setData(0, _AREA_ROLE, vertices)
                self.view.orbit.area_outlines[index] = vertices
            frames = []
            for frame in self._frames:
                if frame.group == index:
                    frame = replace(frame, x=frame.x + dx, y=frame.y + dy)
                    if not vertices:
                        ox, oy = frame.frame_footprint.base_offset if frame.frame_footprint is not None else (0, 0)
                        group.setData(0, _FRAME_POSITION_ROLE, (frame.x + ox, frame.y + oy))
                frames.append(frame)
            self._frames = tuple(frames)
        if index in self._drawn_regions:
            outer, inner = self._drawn_regions[index]
            self._drawn_regions[index] = outer.translated(shift), inner.translated(shift)
        if vertices and self._group() is group:
            self._sync_area_fields(vertices)

    def _positions_changed(self):
        moved = False
        with QSignalBlocker(self.tree):
            for (_, item), old, new in zip(self._items, self._last_positions, self.view.positions):
                if (old.x, old.y) != (new.x, new.y):
                    item.setData(0, _POSITION_ROLE, (new.x, new.y))
                    moved = True
        if moved and not any(self.tree.topLevelItem(index).data(0, _FRAME_ROLE) is not None
                             for index in range(self.tree.topLevelItemCount())):
            self._plan_error = ""
        self._last_positions = self.view.positions
        self._update_placements()
        if moved:
            self.plan_changed.emit()

    def _update_placements(self):
        self.placements = None
        support_problem = ""
        if self._pending_supports:
            support_problem = self._support_error or "Building supports for each specimen..."
        if self._failed_specimens and not support_problem:
            support_problem = next(iter(self._failed_specimens.values())) + " Select a support point to retry."
        problem = support_problem or self._plan_error or self.view.problem or self._frame_problem()
        if self.view.bed is not None and (not self.has_specimens() or not problem):
            self.placements = tuple(
                SlaPlacement(group, part.specimen, part.x, part.y)
                for (group, _), part in zip(self._items, self.view.positions)
            )
        message = problem or f"{len(self._items)} specimens ready to slice."
        self.summary.setText(message)
        self.summary.setVisible(bool(problem) and problem != self.view.problem)
        commands = getattr(self.app, "workspace_commands", None)
        if commands is not None:
            commands.sync()

    @property
    def slice_placements(self):
        return self.placements + self._frames if self.placements is not None else None

    def _frame_problem(self):
        if self.view.bed is None:
            return ""
        regions = []
        for frame in self._frames:
            size = self.tree.topLevelItem(frame.group).data(0, _FRAME_ROLE)
            width, depth, _ = frame.specimen.size
            footprint = QRectF(frame.x, -frame.y - depth, width, depth)
            if frame.group in self._drawn_regions:
                outer, inner = self._drawn_regions[frame.group]
            else:
                outer, inner = QPainterPath(), QPainterPath()
                outer.addRect(footprint)
                inner.addRect(footprint.adjusted(size.wall, size.wall, -size.wall, -size.wall))
            if frame.specimen.size[2] > self.view.bed.height or not outer.subtracted(self.view.printable_area).isEmpty():
                return f"{frame.specimen.name} does not fit inside the printable area."
            wall = outer.subtracted(inner)
            for other, other_wall in regions:
                if not wall.intersected(other_wall).isEmpty():
                    return f"{frame.specimen.name} overlaps {other.specimen.name}."
            regions.append((frame, wall))
            for (group, _), part in zip(self._items, self.view.positions):
                width, depth, _ = part.specimen.size
                part_path = QPainterPath()
                part_path.addRect(QRectF(part.x, -part.y - depth, width, depth))
                if group == frame.group:
                    if not part_path.subtracted(inner).isEmpty():
                        return f"Move {part.specimen.name} inside its group frame."
                elif not part_path.intersected(outer).isEmpty():
                    return f"Move {part.specimen.name} clear of {frame.specimen.name}."
        return ""
