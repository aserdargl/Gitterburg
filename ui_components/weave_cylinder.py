"""Parametric solid and face selection for the Weave workspace."""

import numpy as np
from core.weave_units import MIN_SIZE_MM, SIZE_DECIMALS
from PySide6.QtCore import QPointF, QRectF, Qt, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QPen
from PySide6.QtWidgets import QCheckBox, QLabel, QWidget, QVBoxLayout

from core.weave_surfaces import SHAPES
from .weave_shape_panel import WeaveForm
from .weave_pattern_controls import OVER_UNDER
from .weave_surface_brush import SurfaceBrush


class BodyPanel(WeaveForm):
    def __init__(self, editor, builder):
        self.editor = editor
        self.builder = builder
        self.group = builder._make_group("Body")
        self.layout = self.group.layout()
        self.captions = []
        self.shape = self.combo(SHAPES, "Shape", "Bi\u00e7im")
        self.shape.currentIndexChanged.connect(self.change_shape)
        self.diameter = self.number("Diameter (mm)", "\u00c7ap (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.width = self.number("Y (mm)", "Y (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.width.valueChanged.connect(lambda v: editor.fields[3].setValue(v))
        self.height = self.number("Height (mm)", "Y\u00fckseklik (mm)", MIN_SIZE_MM, 10000, SIZE_DECIMALS)
        self.dimensions = (self.diameter, self.width, self.height)
        self.waist = self.number("Waist (%)", "Bel (%)", 5, 100)
        self.exponent = self.number("Exponent", "\u00dcs", 0.2, 2)
        self.exponent.setSingleStep(0.05)
        self.waist.valueChanged.connect(lambda v: editor.pattern_controls.waist.setValue(v))
        self.exponent.valueChanged.connect(lambda v: editor.pattern_controls.exponent.setValue(v))
        self.hint = hint = QLabel()
        hint.setWordWrap(True)
        self.caption(
            hint,
            "Drag the coloured handles to resize. Rotate the view to expose an axis.",
            "Boyut i\u00e7in renkli noktalar\u0131 s\u00fcr\u00fckleyin. Ekseni g\u00f6rmek i\u00e7in g\u00f6r\u00fcn\u00fcm\u00fc d\u00f6nd\u00fcr\u00fcn.",
        )
        self.layout.addWidget(hint)
        self.brush = SurfaceBrush(self)
        profile, deform = self.buttons([
            ("Profile", "Profil", None),
            ("Deform", "Deformasyon", None),
        ])
        self.shortcuts = {"profile": profile, "modifiers": deform}
        (self.start,) = self.buttons([("Weave", "\u00d6rg\u00fc", self.convert)])
        self.target = QWidget()
        self.layout = QVBoxLayout(self.target)
        self.layout.setContentsMargins(0, 0, 0, 0)
        editor.grid.layout().addWidget(self.target)
        self.mode = self.combo(["", ""], "Target", "Hedef")
        self.faces = [QCheckBox() for _ in range(3)]
        for i, box in enumerate(self.faces):
            self.layout.addWidget(box)
            box.toggled.connect(lambda checked, index=i: self.change(index, checked))
        self.pick = QCheckBox()
        self.layout.addWidget(self.pick)
        self.pick.toggled.connect(self.redraw)
        self.mode.currentIndexChanged.connect(self.change_mode)
        self.diameter.valueChanged.connect(lambda v: editor.fields[2].setValue(v))
        self.height.valueChanged.connect(lambda v: editor.fields[4].setValue(v))
        self.drag = None
        self.handles = {}
        self._mesh = self._image_key = None
        self.patch_map = None

    def redraw(self):
        self.editor.view.fit_bounds()
        self.editor.view.update()

    def change_shape(self, index):
        e = self.editor
        if (
            SHAPES[index] == "Cylinder"
            and "Cylinder" not in e.cap_settings
            and "Cylinder" not in e.surface_spacing
        ):
            e.cap_settings["Cylinder"] = (OVER_UNDER, OVER_UNDER)
            e.surface_spacing["Cylinder"] = {
                "linked": False,
                "rows": [[False, int(e.fields[5].value()), 4, 0.0] for _ in range(2)],
            }
        e.fields[0].setCurrentIndex(index)

    def dimensions_text(self):
        return (
            " \u00d7 ".join(
                f"{field.value()*self.editor.unit_factor:.10g}" for field in self.dimensions if not field.parentWidget().isHidden()
            )
            + " " + self.editor.unit
        )

    def invalidate(self):
        self._mesh = None
        self.handles = {}

    @property
    def mesh(self):
        from core.weave_volume import body_mesh

        if self._mesh is None:
            self._mesh = body_mesh(**self.editor.solid.reference_body(), n=self.brush.resolution)
            self._image_key = None
        return self._mesh

    def convert(self):
        self.editor.workbench.choose("network")

    def change_mode(self, index):
        self.editor.volume = bool(index)
        self.pick.setChecked(not index)
        self.editor.rebuild()

    def change(self, index, checked):
        e = self.editor
        if not any(box.isChecked() for box in self.faces):
            with QSignalBlocker(self.faces[index]):
                self.faces[index].setChecked(True)
            return
        if index == 0:
            e.wall = checked
        else:
            modes = list(e.caps)
            modes[index - 1] = OVER_UNDER if checked else "Open"
            e.cap_settings["Cylinder"] = tuple(modes)
            e.suppressed.discard("surfaces")
        e.rebuild()

    def bind(self, tr):
        self.brush.sync()
        e = self.editor
        self.group.setTitle("G\u00f6vde geometrisi" if tr else "Body geometry")
        for label, en, turkish in self.captions:
            label.setText(turkish if tr else en)
        with QSignalBlocker(self.shape):
            for index in range(len(SHAPES)):
                self.shape.setItemText(index, e.fields[0].itemText(index))
            self.shape.setCurrentIndex(e.fields[0].currentIndex())
        for index, field in enumerate(self.dimensions, 2):
            label = e.labels[index].text()
            if index == 2 and e.shape == "Cube":
                label = "Kenar (mm)" if tr else "Edge (mm)"
            field.caption.setText(label)
            field.setAccessibleName(label)
            field.parentWidget().setVisible(not e.rows[index].isHidden())
            field.setEnabled(e.fields[index].isEnabled())
            with QSignalBlocker(field):
                field.setValue(e.fields[index].value())
        for field, name, shape in (
            (self.waist, "waist", "Hyperboloid"),
            (self.exponent, "exponent", "Superellipsoid"),
        ):
            field.parentWidget().setVisible(e.shape == shape)
            with QSignalBlocker(field):
                field.setValue(e.options[name])
        self.target.setVisible(e.shape == "Cylinder")
        if e.shape != "Cylinder":
            with QSignalBlocker(self.pick):
                self.pick.setChecked(False)
            return
        with QSignalBlocker(self.mode):
            self.mode.setItemText(0, "Y\u00fczeyler" if tr else "Faces")
            self.mode.setItemText(1, "T\u00fcm hacim" if tr else "Full volume")
            self.mode.setCurrentIndex(int(e.volume))
        names = (
            ("Yan y\u00fczey", "Alt y\u00fczey", "\u00dcst y\u00fczey") if tr else ("Wall", "Bottom", "Top")
        )
        for box, name, active in zip(self.faces, names, (e.wall, *(m != "Open" for m in e.caps))):
            with QSignalBlocker(box):
                box.setText(name)
                box.setChecked(active)
                box.setVisible(not e.volume)
        self.pick.setText("Modelden y\u00fczey se\u00e7" if tr else "Pick faces on solid")
        self.pick.setVisible(not e.volume)

    def showing(self):
        e = self.editor
        return e.workbench and (
            e.workbench.current == "body"
            or (
                e.shape == "Cylinder"
                and e.workbench.current == "network"
                and not e.volume
                and self.pick.isChecked()
            )
        )

    def draw_body(self, view, painter, tools=False):
        from services.weave_preview import solid_preview

        mesh = self.mesh
        axes = view.camera_axes()
        picking = self.editor.workbench.current == "network"
        wireframe = (self.editor.workbench.current == "body" and self.brush.enabled.isChecked()
                     and self.brush.show_mesh.isChecked())
        key = view.view_orientation(), picking, wireframe
        if self._image_key != key:
            self.patch_map = np.full((480, 480), -1, dtype=np.int8) if picking else None
            rgb = solid_preview(mesh, axes, size=480, patch_map=self.patch_map, wireframe=wireframe)
            if picking:
                for index, box in enumerate(self.faces):
                    if not box.isChecked():
                        mask = self.patch_map == index
                        rgb[mask] = rgb[mask].mean(axis=1, keepdims=True)
            self._image = QImage(rgb.data, 480, 480, rgb.strides[0], QImage.Format_RGB888).copy()
            self._image_key = key
            xy = mesh.vertices @ np.array([view.right, -view.up]).T
            self._mid = (xy.min(axis=0) + xy.max(axis=0)) / 2
            self._span = max(np.ptp(xy, axis=0).max(), 1e-9)
        side = min(view.width(), view.height()) * view.zoom
        if self.drag:
            side *= self._span / self.drag_span
        center = QPointF(view.width() / 2, view.height() / 2) + view.offset
        if self.brush.origin is not None:
            side = self.brush.scale * self._span / .92
            center += QPointF(*((self._mid - self.brush.mid) * self.brush.scale))
        if tools:
            # Match the raster's projected bounding box to the editable cage and axis.
            scale = .44 * side / view.radius
            side = scale * self._span / .92
            center += QPointF(*((self._mid - np.array([view.right, -view.up]) @ view.center) * scale))
        painter.setRenderHint(painter.RenderHint.SmoothPixmapTransform)
        self.image_rect = QRectF(center.x() - side / 2, center.y() - side / 2, side, side)
        painter.drawImage(self.image_rect, self._image)
        self.handles = {}
        if self.editor.workbench.current != "body" or tools or not self.editor.workbench.properties_panel.isVisible():
            return
        if self.brush.enabled.isChecked():
            self.brush.draw(painter)
            return
        scale = 0.92 * side / max(self._span, 1e-9)
        for i, field in enumerate(self.dimensions):
            if field.parentWidget().isHidden() or not field.isEnabled():
                continue
            direction = np.array([view.right[i], -view.up[i]])
            length = np.linalg.norm(direction)
            if length < 0.14:
                continue
            unit = direction / length
            dist = min(0.42 * side, max(40.0, mesh.extents[i] * scale * length / 2))
            handle = center + QPointF(*(unit * dist))
            color = QColor(("#c24a42", "#168453", "#1764ad")[i])
            painter.setPen(QPen(color, 2))
            painter.drawLine(center, handle)
            painter.setBrush(color)
            painter.setPen(QPen(Qt.white, 2))
            painter.drawEllipse(handle, 7, 7)
            label = f"{field.caption.text().split(' (')[0]}  {self.editor.length_text(field.value())}"
            width = painter.fontMetrics().horizontalAdvance(label) + 12
            x = min(view.width() - width - 4, max(4, handle.x() + 9))
            y = min(view.height() - 25, max(4, handle.y() - 25))
            rect = QRectF(x, y, width, 21)
            painter.setBrush(QColor(255, 255, 255, 238))
            painter.setPen(QPen(color, 1))
            painter.drawRoundedRect(rect, 4, 4)
            painter.drawText(rect, Qt.AlignCenter, label)
            self.handles[i] = (handle, unit * 2 / (scale * length))

    def press(self, pos, modifiers=Qt.NoModifier):
        if self.editor.workbench.current != "body" or not self.editor.workbench.properties_panel.isVisible():
            return
        if self.brush.enabled.isChecked():
            if modifiers & Qt.ControlModifier:
                self.brush.press(pos, bool(modifiers & Qt.ShiftModifier))
            return
        for i, (point, delta) in self.handles.items():
            if (point - pos).manhattanLength() <= 14:
                field = self.dimensions[i]
                self.drag_span = self._span
                self.drag = field, field.value(), delta
                return

    def release(self):
        if self.brush.origin is not None:
            self.brush.release()
        if self.drag:
            self.drag = None
            self.editor.view.update()

    def move(self, delta):
        field, original, vector = self.drag
        field.setValue(max(MIN_SIZE_MM, min(10000.0, round(original + float(vector @ [delta.x(), delta.y()]), SIZE_DECIMALS))))

    def click(self, pos):
        if self.editor.workbench.current != "network" or self.patch_map is None or self._mesh is None:
            return
        pixel = (pos - self.image_rect.topLeft()) * (480 / self.image_rect.width())
        if 0 <= pixel.x() < 480 and 0 <= pixel.y() < 480:
            index = self.patch_map[int(pixel.y()), int(pixel.x())]
            if index >= 0:
                self.faces[index].click()
