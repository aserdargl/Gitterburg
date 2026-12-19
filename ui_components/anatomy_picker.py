"""Direct bone and joint picking on synchronized orthographic atlas views."""
from math import cos, radians, sin
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget

from constants import C_BTN_BLUE
from services.anatomy_atlas import PARTS, ROOT, LAYERS
from services.anatomy_motion import INDEX, JOINTS, bones, center, skin_region
from services.anatomy_rig import SECONDARY
from .command_button import configure_command_button

MAJOR = {"Jaw", "Shoulder", "Elbow", "Wrist", "Hip", "Knee", "Ankle", "C7", "L5"}


def intersects_box(x, y, faces, half_width, half_height):
    """Triangle/rectangle separating-axis test, including edges crossing the box."""
    u, v = x[faces], y[faces]
    overlap = ((u.min(1) <= half_width) & (u.max(1) >= -half_width)
               & (v.min(1) <= half_height) & (v.max(1) >= -half_height))
    if not overlap.any():
        return False
    u, v = u[overlap], v[overlap]
    # Test each triangle edge normal against the rectangle centred on the origin.
    nx = np.roll(v, -1, axis=1) - v
    ny = u - np.roll(u, -1, axis=1)
    radius = abs(nx)*half_width + abs(ny)*half_height
    edge = nx*u + ny*v
    opposite = nx*np.roll(u, 1, axis=1) + ny*np.roll(v, 1, axis=1)
    separated = (np.minimum(edge, opposite) > radius) | (np.maximum(edge, opposite) < -radius)
    return bool((~separated.any(axis=1)).any())


@lru_cache(maxsize=14)
def exterior(angle, region):
    with np.load(ROOT / "picker.npz") as data:
        shade = data[f"skin{angle}-{region}"]
    image = QImage(shade.data, 800, 1760, QImage.Format_Indexed8).copy()
    image.setColorTable([0] + [QColor(min(255, i+42), int(i*.77), int(i*.62), 160).rgba()
                               for i in range(1, 256)])
    return image


def projection(angle):
    with np.load(ROOT / "picker.npz") as data:
        ids = data[f"id{angle}"]
        shade = data[f"shade{angle}"]
    # Shade a cool, high-contrast skeleton and keep the ID buffer at full resolution.
    rgba = np.empty((*ids.shape, 4), np.uint8)
    rgba[:, :, 0] = shade * .71
    rgba[:, :, 1] = shade * .79 + 10
    rgba[:, :, 2] = shade * .86 + 17
    rgba[:, :, 3] = (ids != 0) * 255
    image = QImage(rgba.data, 1600, 3520, QImage.Format_RGBA8888).copy()
    return ids, image, image.scaledToHeight(880, Qt.SmoothTransformation)


class BodyCanvas(QWidget):
    def __init__(self, picker):
        super().__init__()
        self.picker = picker
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.selected = self.start = None
        self.box = None
        self.angles = ()
        self.change_view(False)

    def change_view(self, oblique):
        self.angles = (55, -55) if oblique else (0, 180)
        self.images = [projection(a) for a in self.angles]
        self.fit()

    def fit(self):
        self.start = self.box = None
        self.zoom = 1.
        self.offset = QPointF()
        self.hover(None)
        self.update()

    def bounds(self, i):
        scale = min((self.height()-30)/3520, self.width()/3200) * self.zoom
        mid = QPointF(self.width()/2, (self.height()+24)/2) + self.offset
        return QRectF(mid.x()+(i-1)*1600*scale, mid.y()-1760*scale, 1600*scale, 3520*scale)

    def markers(self):
        if not self.picker.dots.isChecked():
            return
        for i, angle in enumerate(self.angles):
            rect = self.bounds(i)
            a = radians(angle)
            scale = rect.width()/1600
            for key in JOINTS:
                if key in SECONDARY:
                    continue
                major = key.split(".")[0] in MAJOR
                if not major and self.zoom < 1.5:
                    continue
                x, y, z = center(key)
                point = rect.topLeft() + QPointF(800+2*(x*cos(a)-y*sin(a)), 3500-2*z)*scale
                if self.rect().contains(point.toPoint()):
                    yield key, point, 5 if major else 3.5

    def hit(self, point):
        hits = [((point-p).manhattanLength(), key) for key, p, r in self.markers()
                if (point-p).manhattanLength() <= r+4]
        if hits:
            return min(hits)[1]
        for i, (ids, _, _) in enumerate(self.images):
            rect = self.bounds(i)
            if not rect.contains(point):
                continue
            pos = (point-rect.topLeft()) * (1600/rect.width())
            x, y = int(pos.x()), int(pos.y())
            r = max(1, int(3*1600/rect.width()))
            sy, sx = max(0, y-r), max(0, x-r)
            yy, xx = np.nonzero(ids[sy:y+r+1, sx:x+r+1])
            if len(xx):
                k = np.argmin((xx+sx-x)**2+(yy+sy-y)**2)
                return int(ids[yy[k]+sy, xx[k]+sx])-1
        return None

    def hover(self, item):
        if item == self.selected:
            return
        self.selected = item
        self.setCursor(Qt.PointingHandCursor if item is not None else Qt.OpenHandCursor)
        self.picker.describe(item)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), self.palette().base())
        regions = set()
        if self.picker.skin.isChecked() or self.picker.layers():
            for item in (*self.picker.chosen, self.selected):
                if item is not None:
                    bone = JOINTS[item].child if isinstance(item, str) else PARTS[item][1]
                    regions.add(skin_region(bone))
        for i, (ids, image, small) in enumerate(self.images):
            rect = self.bounds(i)
            for region in sorted(regions):
                p.drawImage(rect, exterior(self.angles[i], region))
            p.drawImage(rect, small if rect.height() <= 880 else image)
            if self.picker.chosen or isinstance(self.selected, int):
                colors = np.zeros(len(PARTS)+1, dtype=np.uint8)
                if isinstance(self.selected, int):
                    colors[self.selected+1] = 1
                for item in self.picker.chosen:
                    if isinstance(item, int):
                        colors[item+1] = 2
                mask = colors[ids]
                overlay = QImage(mask.data, 1600, 3520, QImage.Format_Indexed8)
                overlay.setColorTable([0, 0xDC1487DA, 0xF5E17B27])
                p.drawImage(rect, overlay)
            if self.zoom == 1:
                p.setPen(self.palette().text().color())
                p.drawText(QRectF(rect.left(), 0, rect.width(), 24), Qt.AlignCenter, self.picker.views[i])
        for key, pos, r in self.markers():
            p.setPen(QPen(QColor("white"), 1.3))
            if key in self.picker.chosen:
                r += 2
                p.setBrush(QColor("#E17B27"))
            else:
                p.setBrush(QColor("#1487DA" if self.selected == key else "#126CC2"))
            p.drawEllipse(pos, r, r)
        if self.box is not None:
            fill = QColor(C_BTN_BLUE)
            p.setPen(QPen(fill, 1.5, Qt.DashLine))
            fill.setAlpha(38)
            p.setBrush(fill)
            p.drawRect(self.box)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self.start = event.position()
            self.origin = self.offset
            self.box = QRectF(self.start, self.start) if event.modifiers() & Qt.ControlModifier else None

    def bones_in(self, area):
        """Include occluded bones in each view, using the current pan and zoom."""
        for i, angle in enumerate(self.angles):
            rect = self.bounds(i)
            if not rect.intersects(area) and not rect.contains(area.center()):
                continue
            scale = 1600/rect.width()
            xy = (area.center()-rect.topLeft()) * scale
            w, h = area.width()*scale/4, area.height()*scale/4
            x, z = (xy.x()-800)/2, (3500-xy.y())/2
            a = radians(angle)
            with np.load(ROOT/"atlas.npz") as archive:
                for name, points in bones().items():
                    dz = points[:, 2] - z
                    if dz.min() > h or dz.max() < -h:
                        continue
                    dx = points[:, 0]*cos(a)-points[:, 1]*sin(a)-x
                    if dx.min() > w or dx.max() < -w:
                        continue
                    index = INDEX[name]
                    if (((abs(dx) <= w) & (abs(dz) <= h)).any()
                            or intersects_box(dx, dz, archive[f"f{index}"], w, h)):
                        yield index

    def layers(self, point):
        return self.bones_in(QRectF(point, point))

    def select_area(self, area):
        area = area.intersected(QRectF(self.rect()))
        if area.isEmpty():
            return
        self.picker.chosen.update(dict.fromkeys(self.bones_in(area)))
        for key, pos, _ in self.markers():
            if area.contains(pos):
                self.picker.chosen[key] = None
        self.picker.update_selection()

    def contextMenuEvent(self, event):
        multi = bool(event.modifiers() & Qt.ControlModifier)
        menu = QMenu(self)
        for key, pos, radius in self.markers():
            if (pos-event.pos()).manhattanLength() < radius+6:
                joint = self.picker.panel.motion.joint
                menu.addAction(joint.itemText(joint.findData(key))).setData(key)
        for index in self.layers(QPointF(event.pos())):
            menu.addAction(PARTS[index][1]).setData(index)
        action = menu.exec(event.globalPos()) if menu.actions() else None
        if action:
            self.picker.choose(action.data(), multi)
        menu.deleteLater()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            if self.box is not None:
                self.box = QRectF(self.start, event.position()).normalized()
            else:
                self.offset = self.origin + event.position()-self.start
            self.update()
        else:
            self.hover(self.hit(event.position()))

    def mouseReleaseEvent(self, event):
        if self.start is None or event.button() != Qt.LeftButton:
            return
        start, multi = self.start, self.box is not None
        self.start = self.box = None
        click = (start-event.position()).manhattanLength() < 4
        if multi:
            self.update()
            if not click:
                self.select_area(QRectF(start, event.position()).normalized())
                return
        item = self.hit(event.position()) if click else None
        if item is not None:
            self.picker.choose(item, multi or bool(event.modifiers() & Qt.ControlModifier))

    def wheelEvent(self, event):
        if self.start is not None:
            return
        steps = event.angleDelta().y()/120 or event.pixelDelta().y()/120
        if not steps:
            return
        mid = QPointF(self.width()/2, (self.height()+24)/2)
        old = self.zoom
        self.zoom = min(32., max(1., old * 1.35**steps))
        if self.zoom == 1:
            self.fit()
        else:
            delta = event.position()-mid
            self.offset = delta - (delta-self.offset)*(self.zoom/old)
            self.hover(self.hit(event.position()))
            self.update()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.box is not None:
                self.start = self.box = None
                self.update()
            else:
                self.picker.leave()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.picker.chosen:
            self.picker.submit()
        else:
            super().keyPressEvent(event)


class BodyPicker(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.chosen = {}
        self.tr = panel.tr
        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.dots, self.oblique, self.reset, self.back = (QPushButton() for _ in range(4))
        for button in (self.dots, self.oblique, self.reset, self.back):
            configure_command_button(button, bottom=True)
            actions.addWidget(button)
        self.dots.setCheckable(True)
        self.dots.setChecked(True)
        self.oblique.setCheckable(True)
        self.status = QLabel()
        self.skin = QCheckBox()
        self.volume_boxes = {kind: QCheckBox() for kind in LAYERS}
        self.canvas = BodyCanvas(self)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self.status)
        tissues = QHBoxLayout()
        layout.addLayout(tissues)
        for box in (self.skin, *self.volume_boxes.values()):
            tissues.addWidget(box)
            box.toggled.connect(lambda: self.canvas.update())
        self.skin.toggled.connect(lambda on: on and self.volume_boxes["D"].setChecked(False))
        self.volume_boxes["D"].toggled.connect(lambda on: on and self.skin.setChecked(False))
        batch = QHBoxLayout()
        layout.addLayout(batch)
        batch.addStretch()
        self.count = QLabel()
        batch.addWidget(self.count)
        self.clear, self.add = QPushButton(), QPushButton()
        for button in (self.clear, self.add):
            configure_command_button(button, bottom=True)
            batch.addWidget(button)
        self.clear.clicked.connect(self.clear_selection)
        self.add.clicked.connect(self.submit)
        self.dots.toggled.connect(lambda: self.canvas.hover(None))
        self.oblique.toggled.connect(self.change_view)
        self.reset.clicked.connect(self.canvas.fit)
        self.back.clicked.connect(self.leave)

    def change_view(self, checked):
        self.canvas.change_view(checked)
        self.language(self.tr)

    def language(self, tr):
        self.tr = tr
        self.dots.setText("Eklemler" if tr else "Joints")
        self.oblique.setText("Yan a\u00e7\u0131" if tr else "Oblique")
        self.reset.setText("S\u0131\u011fd\u0131r" if tr else "Fit")
        self.back.setText("Geri" if tr else "Back")
        self.skin.setText("D\u0131\u015f y\u00fczey" if tr else "Outer surface")
        labels = ("Kas", "Ya\u011f", "Deri") if tr else ("Muscle", "Fat", "Skin")
        for box, label in zip(self.volume_boxes.values(), labels):
            box.setText(label)
            box.setToolTip("Ayr\u0131 hacim ekler. Deri ve ya\u011f kal\u0131nl\u0131klar\u0131 tahminidir." if tr else
                           "Adds a separate volume. Skin and fat thicknesses are estimates.")
        self.skin.setToolTip("Se\u00e7ilen b\u00f6lgenin d\u0131\u015f y\u00fczeyini de ekler." if tr else
                             "Also adds the outer surface of each selected body region.")
        self.clear.setText("Temizle" if tr else "Clear")
        self.add.setText("Se\u00e7ilenleri ekle" if tr else "Add selected")
        self.update_selection()
        if self.oblique.isChecked():
            self.views = ("+55\u00b0", "-55\u00b0")
        else:
            self.views = ("\u00d6n", "Arka") if tr else ("Front", "Back")
        self.canvas.setAccessibleName(self.panel.pick.text())
        self.describe(None)

    def describe(self, item):
        if isinstance(item, str):
            joint = self.panel.motion.joint
            text = joint.itemText(joint.findData(item))
        elif item is not None:
            name, _, side = PARTS[item][1].partition(".")
            text = name + (" | " + self.panel.side.itemText(1 if side == "l" else 2) if side else "")
        else:
            text = ("Ctrl + t\u0131k veya s\u00fcr\u00fckle ile se\u00e7. Tekerlekle yak\u0131nla\u015ft\u0131r. Sa\u011f t\u0131kla katman se\u00e7." if self.tr else
                    "Ctrl + click or drag to select. Scroll to zoom. Right-click for layers.")
        self.status.setText(text)

    def layers(self):
        return tuple(kind for kind, box in self.volume_boxes.items() if box.isChecked())

    def choose(self, item, multi):
        if multi or self.chosen:
            if item in self.chosen:
                del self.chosen[item]
            else:
                self.chosen[item] = None
            self.update_selection()
        elif self.skin.isChecked() or self.layers():
            if self.panel.take_selection([item], self.skin.isChecked(), self.layers()):
                self.leave()
        else:
            self.leave()
            self.panel.take_part(item)

    def update_selection(self):
        count = len(self.chosen)
        self.count.setText(f"{count} se\u00e7ili" if self.tr else f"{count} selected")
        self.count.setToolTip("\n".join(PARTS[k][1] if isinstance(k, int) else k for k in self.chosen))
        self.clear.setEnabled(bool(count))
        self.add.setEnabled(bool(count))
        self.canvas.update()

    def submit(self):
        if self.chosen and self.panel.take_selection(list(self.chosen), self.skin.isChecked(), self.layers()):
            self.leave()

    def clear_selection(self):
        self.chosen.clear()
        self.update_selection()

    def leave(self):
        stack = self.panel.app.right_preview_stack
        if stack.currentWidget() is self:
            self.canvas.start = self.canvas.box = None
            self.clear_selection()
            self.canvas.hover(None)
            stack.setCurrentWidget(self.panel.app.geometry_preview_panel)
